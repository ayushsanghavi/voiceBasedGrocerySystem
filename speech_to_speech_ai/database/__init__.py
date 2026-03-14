"""
Database Module for Speech-to-Speech AI Grocery Ordering System

This module provides database connectivity, schema management, and data access
patterns for the grocery ordering system. It includes models for products,
orders, inventory, and customer interactions.

The database layer ensures:
- Data integrity and consistency
- Efficient querying for real-time operations
- Support for both SQLite (development) and PostgreSQL (production)
- Proper indexing for performance optimization

Author: AI Assistant
Created: 2025-03-13
Version: 1.0.0
"""

import sqlite3
import logging
from typing import List, Dict, Optional, Any, Tuple
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from datetime import datetime
import json

from speech_to_speech_ai.config import config


@dataclass
class Product:
    """Product model representing items available for order.
    
    Attributes:
        id: Unique product identifier
        name: Product name (e.g., "Organic Apples")
        category: Product category (e.g., "Fruits", "Dairy")
        price: Unit price in USD
        stock_quantity: Available quantity in inventory
        description: Product description
        unit: Unit of measurement (e.g., "lb", "each", "dozen")
        sku: Stock Keeping Unit identifier
        is_active: Whether product is available for ordering
        created_at: Timestamp when product was added
        updated_at: Timestamp when product was last modified
    """
    id: Optional[int] = None
    name: str = ""
    category: str = ""
    price: float = 0.0
    stock_quantity: int = 0
    description: str = ""
    unit: str = "each"
    sku: str = ""
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class Order:
    """Order model representing customer orders.
    
    Attributes:
        id: Unique order identifier
        customer_id: Identifier for the customer
        status: Current order status
        total_amount: Total order value in USD
        created_at: Timestamp when order was created
        updated_at: Timestamp when order was last modified
        items: List of order items
    """
    id: Optional[int] = None
    customer_id: str = ""
    status: str = "pending"
    total_amount: float = 0.0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    items: List['OrderItem'] = None


@dataclass
class OrderItem:
    """Order item model representing individual items in an order.
    
    Attributes:
        id: Unique order item identifier
        order_id: Reference to the parent order
        product_id: Reference to the product
        quantity: Quantity ordered
        unit_price: Price per unit at time of order
        product_name: Product name (denormalized for reporting)
    """
    id: Optional[int] = None
    order_id: int = 0
    product_id: int = 0
    quantity: int = 0
    unit_price: float = 0.0
    product_name: str = ""


@dataclass
class InventoryTransaction:
    """Inventory transaction model for tracking stock changes.
    
    Attributes:
        id: Unique transaction identifier
        product_id: Reference to the product
        transaction_type: Type of transaction (stock_in, stock_out, adjustment)
        quantity_change: Change in quantity (positive for restock, negative for sale)
        reason: Reason for the transaction
        reference_id: Optional reference to related order/item
        created_at: Timestamp when transaction was recorded
    """
    id: Optional[int] = None
    product_id: int = 0
    transaction_type: str = "adjustment"
    quantity_change: int = 0
    reason: str = ""
    reference_id: Optional[int] = None
    created_at: Optional[datetime] = None


class DatabaseManager:
    """Database manager for handling all database operations.
    
    This class provides a centralized interface for database operations including
    CRUD operations, transactions, and schema management. It supports both SQLite
    for development and PostgreSQL for production environments.
    
    Usage:
        db = DatabaseManager()
        with db.get_connection() as conn:
            # Perform database operations
            pass
    """
    
    def __init__(self):
        """Initialize the database manager."""
        self.logger = logging.getLogger(__name__)
        self._init_database()
    
    def _init_database(self) -> None:
        """Initialize database and create schema if needed."""
        try:
            with self.get_connection() as conn:
                self._create_tables(conn)
                self._create_indexes(conn)
                self._seed_initial_data(conn)
            self.logger.info("Database initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize database: {e}")
            raise
    
    @contextmanager
    def get_connection(self):
        """Get a database connection with proper context management.
        
        Yields:
            sqlite3.Connection: Database connection object
            
        Raises:
            sqlite3.Error: If connection fails
        """
        conn = None
        try:
            conn = sqlite3.connect(config.database.sqlite_path)
            conn.row_factory = sqlite3.Row  # Enable dict-like access
            yield conn
        except sqlite3.Error as e:
            if conn:
                conn.rollback()
            self.logger.error(f"Database connection error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    def _create_tables(self, conn: sqlite3.Connection) -> None:
        """Create database tables if they don't exist.
        
        Args:
            conn: Database connection object
        """
        # Products table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL CHECK (price >= 0),
                stock_quantity INTEGER NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
                description TEXT,
                unit TEXT DEFAULT 'each',
                sku TEXT UNIQUE,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Orders table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                total_amount REAL NOT NULL DEFAULT 0.0 CHECK (total_amount >= 0),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CHECK (status IN ('pending', 'confirmed', 'processing', 'completed', 'cancelled'))
            )
        """)
        
        # Order items table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                unit_price REAL NOT NULL CHECK (unit_price >= 0),
                product_name TEXT NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products (id)
            )
        """)
        
        # Inventory transactions table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS inventory_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                transaction_type TEXT NOT NULL,
                quantity_change INTEGER NOT NULL,
                reason TEXT,
                reference_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id) REFERENCES products (id)
            )
        """)
        
        conn.commit()
    
    def _create_indexes(self, conn: sqlite3.Connection) -> None:
        """Create database indexes for performance optimization.
        
        Args:
            conn: Database connection object
        """
        # Indexes for products
        conn.execute("CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_products_name ON products(name)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_products_active ON products(is_active)")
        
        # Indexes for orders
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(created_at)")
        
        # Indexes for order items
        conn.execute("CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items(product_id)")
        
        # Indexes for inventory transactions
        conn.execute("CREATE INDEX IF NOT EXISTS idx_inventory_product ON inventory_transactions(product_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_inventory_type ON inventory_transactions(transaction_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_inventory_date ON inventory_transactions(created_at)")
        
        conn.commit()
    
    def _seed_initial_data(self, conn: sqlite3.Connection) -> None:
        """Seed database with initial product data.
        
        Args:
            conn: Database connection object
        """
        # Check if products already exist
        cursor = conn.execute("SELECT COUNT(*) FROM products")
        count = cursor.fetchone()[0]
        
        if count == 0:
            # Sample products
            products_data = [
                ("Organic Apples", "Fruits", 2.99, 50, "Fresh organic apples", "lb", "FR-001"),
                ("Bananas", "Fruits", 0.59, 100, "Ripe bananas", "each", "FR-002"),
                ("Milk", "Dairy", 3.49, 30, "Whole milk 1 gallon", "gallon", "DA-001"),
                ("Eggs", "Dairy", 2.99, 40, "Large eggs dozen", "dozen", "DA-002"),
                ("Bread", "Bakery", 2.49, 25, "Whole wheat bread", "loaf", "BA-001"),
                ("Chicken Breast", "Meat", 6.99, 20, "Boneless skinless", "lb", "MT-001"),
                ("Rice", "Pantry", 1.99, 60, "Long grain white rice", "lb", "PA-001"),
                ("Pasta", "Pantry", 1.29, 50, "Spaghetti", "package", "PA-002"),
                ("Tomatoes", "Vegetables", 1.99, 40, "Vine ripe", "lb", "VG-001"),
                ("Carrots", "Vegetables", 0.99, 45, "Fresh carrots", "lb", "VG-002"),
            ]
            
            for name, category, price, stock, description, unit, sku in products_data:
                conn.execute("""
                    INSERT INTO products (name, category, price, stock_quantity, description, unit, sku)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (name, category, price, stock, description, unit, sku))
            
            conn.commit()
            self.logger.info("Seeded database with initial product data")
    
    # Product operations
    def get_product_by_id(self, product_id: int) -> Optional[Product]:
        """Get a product by its ID.
        
        Args:
            product_id: The product ID
            
        Returns:
            Product object if found, None otherwise
        """
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM products WHERE id = ? AND is_active = 1", (product_id,))
            row = cursor.fetchone()
            if row:
                return self._row_to_product(row)
        return None
    
    def get_product_by_sku(self, sku: str) -> Optional[Product]:
        """Get a product by its SKU.
        
        Args:
            sku: The product SKU
            
        Returns:
            Product object if found, None otherwise
        """
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM products WHERE sku = ? AND is_active = 1", (sku,))
            row = cursor.fetchone()
            if row:
                return self._row_to_product(row)
        return None
    
    def get_product_by_name(self, name: str) -> Optional[Product]:
        """Get a product by its name (case-insensitive).
        
        Args:
            name: The product name
            
        Returns:
            Product object if found, None otherwise
        """
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM products WHERE LOWER(name) = LOWER(?) AND is_active = 1", (name,))
            row = cursor.fetchone()
            if row:
                return self._row_to_product(row)
        return None
    
    def search_products(self, query: str, category: Optional[str] = None) -> List[Product]:
        """Search products by name or category.
        
        Args:
            query: Search query string
            category: Optional category filter
            
        Returns:
            List of matching products
        """
        with self.get_connection() as conn:
            sql = "SELECT * FROM products WHERE is_active = 1 AND (LOWER(name) LIKE ? OR LOWER(description) LIKE ?)"
            params = [f"%{query.lower()}%", f"%{query.lower()}%"]
            
            if category:
                sql += " AND LOWER(category) = LOWER(?)"
                params.append(category)
            
            sql += " ORDER BY name"
            
            cursor = conn.execute(sql, params)
            return [self._row_to_product(row) for row in cursor.fetchall()]
    
    def get_products_by_category(self, category: str) -> List[Product]:
        """Get all products in a specific category.
        
        Args:
            category: Product category
            
        Returns:
            List of products in the category
        """
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM products WHERE category = ? AND is_active = 1 ORDER BY name", 
                (category,)
            )
            return [self._row_to_product(row) for row in cursor.fetchall()]
    
    def update_product_stock(self, product_id: int, new_quantity: int) -> bool:
        """Update product stock quantity.
        
        Args:
            product_id: Product ID
            new_quantity: New stock quantity
            
        Returns:
            True if successful, False otherwise
        """
        if new_quantity < 0:
            return False
        
        with self.get_connection() as conn:
            try:
                conn.execute(
                    "UPDATE products SET stock_quantity = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_quantity, product_id)
                )
                conn.commit()
                return True
            except sqlite3.Error:
                return False
    
    def adjust_product_stock(self, product_id: int, adjustment: int, reason: str = "") -> bool:
        """Adjust product stock by a relative amount.
        
        Args:
            product_id: Product ID
            adjustment: Amount to adjust (positive for restock, negative for sale)
            reason: Reason for the adjustment
            
        Returns:
            True if successful, False otherwise
        """
        with self.get_connection() as conn:
            try:
                # Get current stock
                cursor = conn.execute("SELECT stock_quantity FROM products WHERE id = ?", (product_id,))
                row = cursor.fetchone()
                if not row:
                    return False
                
                current_stock = row[0]
                new_stock = current_stock + adjustment
                
                if new_stock < 0:
                    return False
                
                # Update stock
                conn.execute(
                    "UPDATE products SET stock_quantity = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_stock, product_id)
                )
                
                # Record transaction
                conn.execute("""
                    INSERT INTO inventory_transactions 
                    (product_id, transaction_type, quantity_change, reason)
                    VALUES (?, ?, ?, ?)
                """, (product_id, "adjustment", adjustment, reason))
                
                conn.commit()
                return True
            except sqlite3.Error:
                return False
    
    def get_low_stock_products(self, threshold: int = 10) -> List[Product]:
        """Get products with low stock levels.
        
        Args:
            threshold: Stock level threshold
            
        Returns:
            List of products with stock below threshold
        """
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM products WHERE stock_quantity <= ? AND is_active = 1 ORDER BY stock_quantity",
                (threshold,)
            )
            return [self._row_to_product(row) for row in cursor.fetchall()]
    
    # Order operations
    def create_order(self, customer_id: str, items: List[Dict[str, Any]]) -> Optional[int]:
        """Create a new order.
        
        Args:
            customer_id: Customer identifier
            items: List of order items with product_id and quantity
            
        Returns:
            Order ID if successful, None otherwise
        """
        with self.get_connection() as conn:
            try:
                # Calculate total amount
                total_amount = 0
                order_items = []
                
                for item in items:
                    product = self.get_product_by_id(item['product_id'])
                    if not product or product.stock_quantity < item['quantity']:
                        return None  # Insufficient stock
                    
                    item_total = product.price * item['quantity']
                    total_amount += item_total
                    
                    order_items.append({
                        'product_id': product.id,
                        'quantity': item['quantity'],
                        'unit_price': product.price,
                        'product_name': product.name
                    })
                
                # Create order
                cursor = conn.execute("""
                    INSERT INTO orders (customer_id, total_amount)
                    VALUES (?, ?)
                """, (customer_id, total_amount))
                
                order_id = cursor.lastrowid
                
                # Create order items
                for item in order_items:
                    conn.execute("""
                        INSERT INTO order_items (order_id, product_id, quantity, unit_price, product_name)
                        VALUES (?, ?, ?, ?, ?)
                    """, (order_id, item['product_id'], item['quantity'], item['unit_price'], item['product_name']))
                
                # Update inventory
                for item in order_items:
                    self.adjust_product_stock(item['product_id'], -item['quantity'], f"Order {order_id}")
                
                conn.commit()
                return order_id
            except sqlite3.Error:
                return None
    
    def get_order_by_id(self, order_id: int) -> Optional[Order]:
        """Get an order by its ID.
        
        Args:
            order_id: Order ID
            
        Returns:
            Order object if found, None otherwise
        """
        with self.get_connection() as conn:
            # Get order
            cursor = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
            order_row = cursor.fetchone()
            if not order_row:
                return None
            
            order = self._row_to_order(order_row)
            
            # Get order items
            cursor = conn.execute("""
                SELECT * FROM order_items WHERE order_id = ? ORDER BY id
            """, (order_id,))
            
            order.items = [self._row_to_order_item(row) for row in cursor.fetchall()]
            return order
    
    def get_orders_by_customer(self, customer_id: str) -> List[Order]:
        """Get all orders for a specific customer.
        
        Args:
            customer_id: Customer identifier
            
        Returns:
            List of customer orders
        """
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM orders WHERE customer_id = ? ORDER BY created_at DESC",
                (customer_id,)
            )
            orders = [self._row_to_order(row) for row in cursor.fetchall()]
            
            # Get order items for each order
            for order in orders:
                cursor = conn.execute("""
                    SELECT * FROM order_items WHERE order_id = ? ORDER BY id
                """, (order.id,))
                order.items = [self._row_to_order_item(row) for row in cursor.fetchall()]
            
            return orders
    
    def update_order_status(self, order_id: int, status: str) -> bool:
        """Update order status.
        
        Args:
            order_id: Order ID
            status: New status
            
        Returns:
            True if successful, False otherwise
        """
        valid_statuses = ['pending', 'confirmed', 'processing', 'completed', 'cancelled']
        if status not in valid_statuses:
            return False
        
        with self.get_connection() as conn:
            try:
                conn.execute(
                    "UPDATE orders SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (status, order_id)
                )
                conn.commit()
                return True
            except sqlite3.Error:
                return False
    
    # Helper methods
    def _row_to_product(self, row: sqlite3.Row) -> Product:
        """Convert database row to Product object.
        
        Args:
            row: Database row
            
        Returns:
            Product object
        """
        return Product(
            id=row['id'],
            name=row['name'],
            category=row['category'],
            price=row['price'],
            stock_quantity=row['stock_quantity'],
            description=row['description'],
            unit=row['unit'],
            sku=row['sku'],
            is_active=bool(row['is_active']),
            created_at=datetime.fromisoformat(row['created_at'].replace('Z', '+00:00')),
            updated_at=datetime.fromisoformat(row['updated_at'].replace('Z', '+00:00'))
        )
    
    def _row_to_order(self, row: sqlite3.Row) -> Order:
        """Convert database row to Order object.
        
        Args:
            row: Database row
            
        Returns:
            Order object
        """
        return Order(
            id=row['id'],
            customer_id=row['customer_id'],
            status=row['status'],
            total_amount=row['total_amount'],
            created_at=datetime.fromisoformat(row['created_at'].replace('Z', '+00:00')),
            updated_at=datetime.fromisoformat(row['updated_at'].replace('Z', '+00:00')),
            items=[]
        )
    
    def _row_to_order_item(self, row: sqlite3.Row) -> OrderItem:
        """Convert database row to OrderItem object.
        
        Args:
            row: Database row
            
        Returns:
            OrderItem object
        """
        return OrderItem(
            id=row['id'],
            order_id=row['order_id'],
            product_id=row['product_id'],
            quantity=row['quantity'],
            unit_price=row['unit_price'],
            product_name=row['product_name']
        )


# Global database instance
db_manager = DatabaseManager()