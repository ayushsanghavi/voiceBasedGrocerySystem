"""
Inventory Management Module for Speech-to-Speech AI Grocery Ordering System

This module provides comprehensive inventory management functionality with real-time
stock tracking, automated restocking alerts, and inventory validation to prevent
over-selling and ensure accurate order fulfillment.

Key Features:
- Real-time inventory tracking and validation
- Automated low stock alerts and notifications
- Inventory audit trails and transaction logging
- Stock reconciliation and adjustment capabilities
- Integration with order processing for stock reservation

Author: AI Assistant
Created: 2025-03-13
Version: 1.0.0
"""

import logging
import threading
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, asdict
from enum import Enum
import json

from speech_to_speech_ai.database import db_manager, Product, InventoryTransaction
from speech_to_speech_ai.config import config


class InventoryStatus(Enum):
    """Inventory status enumeration."""
    IN_STOCK = "in_stock"
    LOW_STOCK = "low_stock"
    OUT_OF_STOCK = "out_of_stock"
    DISCONTINUED = "discontinued"


class InventoryAction(Enum):
    """Inventory action types for audit trail."""
    RESTOCK = "restock"
    SALE = "sale"
    ADJUSTMENT = "adjustment"
    RETURN = "return"
    WRITE_OFF = "write_off"
    TRANSFER_IN = "transfer_in"
    TRANSFER_OUT = "transfer_out"


@dataclass
class InventoryAlert:
    """Inventory alert for low stock or other issues.
    
    Attributes:
        product_id: ID of the product
        product_name: Name of the product
        current_stock: Current stock level
        threshold: Alert threshold
        alert_type: Type of alert
        message: Alert message
        created_at: When the alert was created
    """
    product_id: int
    product_name: str
    current_stock: int
    threshold: int
    alert_type: str
    message: str
    created_at: datetime


@dataclass
class InventoryReport:
    """Inventory report for management and analysis.
    
    Attributes:
        total_products: Total number of products
        in_stock_count: Products with adequate stock
        low_stock_count: Products with low stock
        out_of_stock_count: Products with no stock
        total_value: Total inventory value
        low_stock_products: List of low stock products
        recent_transactions: Recent inventory transactions
    """
    total_products: int
    in_stock_count: int
    low_stock_count: int
    out_of_stock_count: int
    total_value: float
    low_stock_products: List[Product]
    recent_transactions: List[InventoryTransaction]


class InventoryManager:
    """Central inventory management system with real-time tracking.
    
    This class provides comprehensive inventory management including:
    - Real-time stock level monitoring
    - Automated low stock alerts
    - Inventory transaction logging
    - Stock validation for orders
    - Inventory reporting and analytics
    
    Usage:
        inventory = InventoryManager()
        inventory.check_availability(product_id, quantity)
        inventory.record_sale(product_id, quantity, order_id)
    """
    
    def __init__(self):
        """Initialize the inventory manager."""
        self.logger = logging.getLogger(__name__)
        self._lock = threading.RLock()  # Reentrant lock for thread safety
        self._low_stock_threshold = config.guardrails.max_order_items // 5  # Default threshold
        
        # Cache for frequently accessed data
        self._product_cache = {}
        self._last_cache_update = datetime.min
    
    def check_availability(self, product_id: int, quantity: int) -> Tuple[bool, str]:
        """Check if a product is available in the requested quantity.
        
        Args:
            product_id: Product ID to check
            quantity: Quantity requested
            
        Returns:
            Tuple of (is_available, status_message)
        """
        with self._lock:
            try:
                product = db_manager.get_product_by_id(product_id)
                if not product:
                    return False, "Product not found"
                
                if not product.is_active:
                    return False, "Product is discontinued"
                
                if product.stock_quantity < quantity:
                    return False, f"Insufficient stock. Available: {product.stock_quantity}, Requested: {quantity}"
                
                return True, "Available"
            except Exception as e:
                self.logger.error(f"Error checking availability for product {product_id}: {e}")
                return False, "Error checking availability"
    
    def reserve_stock(self, product_id: int, quantity: int, reservation_id: str) -> bool:
        """Reserve stock for an order (prevents double-selling).
        
        Args:
            product_id: Product ID
            quantity: Quantity to reserve
            reservation_id: Unique reservation identifier
            
        Returns:
            True if reservation successful, False otherwise
        """
        with self._lock:
            try:
                # Check availability first
                available, message = self.check_availability(product_id, quantity)
                if not available:
                    return False
                
                # Adjust stock (this will also record the transaction)
                success = db_manager.adjust_product_stock(
                    product_id, 
                    -quantity, 
                    f"Reservation for {reservation_id}"
                )
                
                if success:
                    self.logger.info(f"Reserved {quantity} units of product {product_id} for {reservation_id}")
                
                return success
            except Exception as e:
                self.logger.error(f"Error reserving stock for product {product_id}: {e}")
                return False
    
    def release_reservation(self, product_id: int, quantity: int, reservation_id: str) -> bool:
        """Release a stock reservation.
        
        Args:
            product_id: Product ID
            quantity: Quantity to release
            reservation_id: Reservation identifier to release
            
        Returns:
            True if release successful, False otherwise
        """
        with self._lock:
            try:
                success = db_manager.adjust_product_stock(
                    product_id, 
                    quantity, 
                    f"Release reservation for {reservation_id}"
                )
                
                if success:
                    self.logger.info(f"Released {quantity} units of product {product_id} from {reservation_id}")
                
                return success
            except Exception as e:
                self.logger.error(f"Error releasing reservation for product {product_id}: {e}")
                return False
    
    def record_sale(self, product_id: int, quantity: int, order_id: int, unit_price: float) -> bool:
        """Record a sale and update inventory.
        
        Args:
            product_id: Product ID
            quantity: Quantity sold
            order_id: Order ID
            unit_price: Unit price at time of sale
            
        Returns:
            True if successful, False otherwise
        """
        with self._lock:
            try:
                # Check availability
                available, message = self.check_availability(product_id, quantity)
                if not available:
                    return False
                
                # Adjust stock
                success = db_manager.adjust_product_stock(
                    product_id, 
                    -quantity, 
                    f"Sale for order {order_id}"
                )
                
                if success:
                    self.logger.info(f"Recorded sale of {quantity} units of product {product_id} for order {order_id}")
                
                return success
            except Exception as e:
                self.logger.error(f"Error recording sale for product {product_id}: {e}")
                return False
    
    def record_restock(self, product_id: int, quantity: int, supplier: str = "", cost_per_unit: float = 0.0) -> bool:
        """Record a restocking event.
        
        Args:
            product_id: Product ID
            quantity: Quantity received
            supplier: Supplier name
            cost_per_unit: Cost per unit (for accounting)
            
        Returns:
            True if successful, False otherwise
        """
        with self._lock:
            try:
                success = db_manager.adjust_product_stock(
                    product_id, 
                    quantity, 
                    f"Restock from {supplier} at ${cost_per_unit:.2f}/unit"
                )
                
                if success:
                    self.logger.info(f"Recorded restock of {quantity} units of product {product_id} from {supplier}")
                
                return success
            except Exception as e:
                self.logger.error(f"Error recording restock for product {product_id}: {e}")
                return False
    
    def get_inventory_status(self, product_id: int) -> InventoryStatus:
        """Get the current inventory status for a product.
        
        Args:
            product_id: Product ID
            
        Returns:
            InventoryStatus enum value
        """
        with self._lock:
            try:
                product = db_manager.get_product_by_id(product_id)
                if not product:
                    return InventoryStatus.DISCONTINUED
                
                if not product.is_active:
                    return InventoryStatus.DISCONTINUED
                
                if product.stock_quantity == 0:
                    return InventoryStatus.OUT_OF_STOCK
                elif product.stock_quantity <= self._low_stock_threshold:
                    return InventoryStatus.LOW_STOCK
                else:
                    return InventoryStatus.IN_STOCK
            except Exception as e:
                self.logger.error(f"Error getting inventory status for product {product_id}: {e}")
                return InventoryStatus.DISCONTINUED
    
    def get_low_stock_alerts(self) -> List[InventoryAlert]:
        """Get all low stock alerts.
        
        Returns:
            List of inventory alerts
        """
        with self._lock:
            try:
                low_stock_products = db_manager.get_low_stock_products(self._low_stock_threshold)
                alerts = []
                
                for product in low_stock_products:
                    alert = InventoryAlert(
                        product_id=product.id,
                        product_name=product.name,
                        current_stock=product.stock_quantity,
                        threshold=self._low_stock_threshold,
                        alert_type="low_stock",
                        message=f"Low stock alert: {product.name} has only {product.stock_quantity} units remaining",
                        created_at=datetime.now()
                    )
                    alerts.append(alert)
                
                return alerts
            except Exception as e:
                self.logger.error(f"Error getting low stock alerts: {e}")
                return []
    
    def get_inventory_report(self) -> InventoryReport:
        """Generate a comprehensive inventory report.
        
        Returns:
            InventoryReport object with current status
        """
        with self._lock:
            try:
                # Get all products
                all_products = self._get_all_products()
                
                # Categorize products by status
                in_stock_count = 0
                low_stock_count = 0
                out_of_stock_count = 0
                total_value = 0.0
                
                low_stock_products = []
                
                for product in all_products:
                    if not product.is_active:
                        continue
                    
                    total_value += product.price * product.stock_quantity
                    
                    status = self.get_inventory_status(product.id)
                    if status == InventoryStatus.IN_STOCK:
                        in_stock_count += 1
                    elif status == InventoryStatus.LOW_STOCK:
                        low_stock_count += 1
                        low_stock_products.append(product)
                    elif status == InventoryStatus.OUT_OF_STOCK:
                        out_of_stock_count += 1
                
                # Get recent transactions
                recent_transactions = self._get_recent_transactions(hours=24)
                
                return InventoryReport(
                    total_products=len(all_products),
                    in_stock_count=in_stock_count,
                    low_stock_count=low_stock_count,
                    out_of_stock_count=out_of_stock_count,
                    total_value=total_value,
                    low_stock_products=low_stock_products,
                    recent_transactions=recent_transactions
                )
            except Exception as e:
                self.logger.error(f"Error generating inventory report: {e}")
                return InventoryReport(0, 0, 0, 0, 0.0, [], [])
    
    def reconcile_inventory(self, product_id: int, actual_quantity: int, reason: str = "") -> bool:
        """Reconcile inventory count with physical count.
        
        Args:
            product_id: Product ID
            actual_quantity: Actual physical count
            reason: Reason for reconciliation
            
        Returns:
            True if successful, False otherwise
        """
        with self._lock:
            try:
                product = db_manager.get_product_by_id(product_id)
                if not product:
                    return False
                
                difference = actual_quantity - product.stock_quantity
                
                if difference == 0:
                    self.logger.info(f"No reconciliation needed for product {product_id}, counts match")
                    return True
                
                success = db_manager.adjust_product_stock(
                    product_id, 
                    difference, 
                    f"Reconciliation: {reason}. Difference: {difference}"
                )
                
                if success:
                    self.logger.info(f"Reconciled inventory for product {product_id}: {product.stock_quantity} -> {actual_quantity}")
                
                return success
            except Exception as e:
                self.logger.error(f"Error reconciling inventory for product {product_id}: {e}")
                return False
    
    def get_product_history(self, product_id: int, days: int = 30) -> List[InventoryTransaction]:
        """Get inventory transaction history for a product.
        
        Args:
            product_id: Product ID
            days: Number of days to look back
            
        Returns:
            List of inventory transactions
        """
        with self._lock:
            try:
                cutoff_date = datetime.now() - timedelta(days=days)
                
                with db_manager.get_connection() as conn:
                    cursor = conn.execute("""
                        SELECT * FROM inventory_transactions 
                        WHERE product_id = ? AND created_at >= ?
                        ORDER BY created_at DESC
                    """, (product_id, cutoff_date.isoformat()))
                    
                    transactions = []
                    for row in cursor.fetchall():
                        transaction = InventoryTransaction(
                            id=row['id'],
                            product_id=row['product_id'],
                            transaction_type=row['transaction_type'],
                            quantity_change=row['quantity_change'],
                            reason=row['reason'],
                            reference_id=row['reference_id'],
                            created_at=datetime.fromisoformat(row['created_at'].replace('Z', '+00:00'))
                        )
                        transactions.append(transaction)
                
                return transactions
            except Exception as e:
                self.logger.error(f"Error getting product history for product {product_id}: {e}")
                return []
    
    def set_low_stock_threshold(self, threshold: int) -> None:
        """Set the low stock threshold for alerts.
        
        Args:
            threshold: New threshold value
        """
        with self._lock:
            if threshold >= 0:
                self._low_stock_threshold = threshold
                self.logger.info(f"Updated low stock threshold to {threshold}")
    
    def get_low_stock_threshold(self) -> int:
        """Get the current low stock threshold.
        
        Returns:
            Current threshold value
        """
        with self._lock:
            return self._low_stock_threshold
    
    def _get_all_products(self) -> List[Product]:
        """Get all products from database with caching.
        
        Returns:
            List of all products
        """
        current_time = datetime.now()
        
        # Refresh cache if older than 5 minutes
        if (current_time - self._last_cache_update).total_seconds() > 300:
            with db_manager.get_connection() as conn:
                cursor = conn.execute("SELECT * FROM products WHERE is_active = 1 ORDER BY name")
                self._product_cache = {row['id']: db_manager._row_to_product(row) for row in cursor.fetchall()}
                self._last_cache_update = current_time
        
        return list(self._product_cache.values())
    
    def _get_recent_transactions(self, hours: int = 24) -> List[InventoryTransaction]:
        """Get recent inventory transactions.
        
        Args:
            hours: Number of hours to look back
            
        Returns:
            List of recent transactions
        """
        try:
            cutoff_date = datetime.now() - timedelta(hours=hours)
            
            with db_manager.get_connection() as conn:
                cursor = conn.execute("""
                    SELECT * FROM inventory_transactions 
                    WHERE created_at >= ?
                    ORDER BY created_at DESC
                    LIMIT 100
                """, (cutoff_date.isoformat(),))
                
                transactions = []
                for row in cursor.fetchall():
                    transaction = InventoryTransaction(
                        id=row['id'],
                        product_id=row['product_id'],
                        transaction_type=row['transaction_type'],
                        quantity_change=row['quantity_change'],
                        reason=row['reason'],
                        reference_id=row['reference_id'],
                        created_at=datetime.fromisoformat(row['created_at'].replace('Z', '+00:00'))
                    )
                    transactions.append(transaction)
            
            return transactions
        except Exception as e:
            self.logger.error(f"Error getting recent transactions: {e}")
            return []


class InventoryValidator:
    """Validation engine for inventory operations with guardrails.
    
    This class provides validation rules and checks to prevent inventory
    errors and ensure data integrity.
    """
    
    def __init__(self):
        """Initialize the inventory validator."""
        self.logger = logging.getLogger(__name__)
    
    def validate_order_items(self, items: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
        """Validate order items for inventory availability.
        
        Args:
            items: List of order items with product_id and quantity
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        for item in items:
            product_id = item.get('product_id')
            quantity = item.get('quantity', 0)
            
            if not product_id:
                errors.append("Missing product_id in order item")
                continue
            
            if quantity <= 0:
                errors.append(f"Invalid quantity {quantity} for product {product_id}")
                continue
            
            # Check product exists and is active
            product = db_manager.get_product_by_id(product_id)
            if not product:
                errors.append(f"Product {product_id} not found")
                continue
            
            if not product.is_active:
                errors.append(f"Product {product_id} is discontinued")
                continue
            
            # Check stock availability
            if product.stock_quantity < quantity:
                errors.append(f"Insufficient stock for {product.name}: available {product.stock_quantity}, requested {quantity}")
        
        return len(errors) == 0, errors
    
    def validate_restock(self, product_id: int, quantity: int, cost_per_unit: float) -> Tuple[bool, List[str]]:
        """Validate restocking operation.
        
        Args:
            product_id: Product ID
            quantity: Quantity to restock
            cost_per_unit: Cost per unit
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        if quantity <= 0:
            errors.append("Restock quantity must be positive")
        
        if cost_per_unit < 0:
            errors.append("Cost per unit cannot be negative")
        
        # Check product exists
        product = db_manager.get_product_by_id(product_id)
        if not product:
            errors.append(f"Product {product_id} not found")
        elif not product.is_active:
            errors.append(f"Cannot restock discontinued product {product_id}")
        
        return len(errors) == 0, errors
    
    def validate_adjustment(self, product_id: int, adjustment: int, reason: str) -> Tuple[bool, List[str]]:
        """Validate inventory adjustment.
        
        Args:
            product_id: Product ID
            adjustment: Adjustment amount
            reason: Reason for adjustment
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        if adjustment == 0:
            errors.append("Adjustment amount cannot be zero")
        
        if not reason or len(reason.strip()) == 0:
            errors.append("Reason for adjustment is required")
        
        # Check product exists
        product = db_manager.get_product_by_id(product_id)
        if not product:
            errors.append(f"Product {product_id} not found")
        elif not product.is_active:
            errors.append(f"Cannot adjust inventory for discontinued product {product_id}")
        
        # Check if adjustment would make stock negative
        if adjustment < 0 and abs(adjustment) > product.stock_quantity:
            errors.append(f"Adjustment would make stock negative: current {product.stock_quantity}, adjustment {adjustment}")
        
        return len(errors) == 0, errors


# Global inventory instances
inventory_manager = InventoryManager()
inventory_validator = InventoryValidator()