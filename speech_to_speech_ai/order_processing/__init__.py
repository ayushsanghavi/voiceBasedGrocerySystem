"""
Order Processing Module for Speech-to-Speech AI Grocery Ordering System

This module provides comprehensive order processing functionality including
cart management, order placement, inventory validation, and order tracking.
It ensures accurate order fulfillment with real-time inventory updates.

Key Features:
- Shopping cart management with real-time updates
- Order placement with inventory validation
- Order status tracking and management
- Real-time inventory synchronization
- Order confirmation and verification workflows
- Integration with guardrails for accuracy

Author: AI Assistant
Created: 2025-03-13
Version: 1.0.0
"""

import logging
import uuid
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum

from speech_to_speech_ai.database import db_manager, Order, OrderItem, Product
from speech_to_speech_ai.inventory import inventory_manager, inventory_validator
from speech_to_speech_ai.guardrails import guardrails_engine
from speech_to_speech_ai.config import config


class CartStatus(Enum):
    """Shopping cart status enumeration."""
    ACTIVE = "active"
    CHECKOUT = "checkout"
    EXPIRED = "expired"
    COMPLETED = "completed"


class OrderStatus(Enum):
    """Order status enumeration."""
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class CartItem:
    """Item in shopping cart.
    
    Attributes:
        product_id: Product identifier
        product_name: Product name
        quantity: Quantity in cart
        unit_price: Price per unit
        total_price: Total price for this item
    """
    product_id: int
    product_name: str
    quantity: int
    unit_price: float
    total_price: float


@dataclass
class ShoppingCart:
    """Shopping cart for order management.
    
    Attributes:
        cart_id: Unique cart identifier
        customer_id: Customer identifier
        items: List of cart items
        subtotal: Subtotal before taxes/fees
        tax_amount: Tax amount
        total_amount: Final total amount
        status: Current cart status
        created_at: When cart was created
        updated_at: When cart was last updated
    """
    cart_id: str
    customer_id: str
    items: List[CartItem]
    subtotal: float
    tax_amount: float
    total_amount: float
    status: CartStatus
    created_at: datetime
    updated_at: datetime


class CartManager:
    """Shopping cart management system.
    
    This class handles all cart operations including:
    - Adding/removing items from cart
    - Cart validation and updates
    - Cart expiration management
    - Cart checkout and conversion to orders
    """
    
    def __init__(self):
        """Initialize the cart manager."""
        self.logger = logging.getLogger(__name__)
        self.carts: Dict[str, ShoppingCart] = {}
        self.cart_timeout = 1800  # 30 minutes
        
        self.logger.info("Cart manager initialized")
    
    def create_cart(self, customer_id: str) -> str:
        """Create a new shopping cart for a customer.
        
        Args:
            customer_id: Customer identifier
            
        Returns:
            Cart ID
        """
        cart_id = str(uuid.uuid4())
        cart = ShoppingCart(
            cart_id=cart_id,
            customer_id=customer_id,
            items=[],
            subtotal=0.0,
            tax_amount=0.0,
            total_amount=0.0,
            status=CartStatus.ACTIVE,
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        
        self.carts[cart_id] = cart
        self.logger.info(f"Created cart {cart_id} for customer {customer_id}")
        
        return cart_id
    
    def get_cart(self, cart_id: str) -> Optional[ShoppingCart]:
        """Get cart by ID.
        
        Args:
            cart_id: Cart identifier
            
        Returns:
            ShoppingCart object if found, None otherwise
        """
        cart = self.carts.get(cart_id)
        if cart and self._is_cart_expired(cart):
            cart.status = CartStatus.EXPIRED
            self.logger.info(f"Cart {cart_id} has expired")
        
        return cart if cart and cart.status != CartStatus.EXPIRED else None
    
    def add_item_to_cart(self, cart_id: str, product_id: int, quantity: int) -> Tuple[bool, str]:
        """Add item to shopping cart.
        
        Args:
            cart_id: Cart identifier
            product_id: Product identifier
            quantity: Quantity to add
            
        Returns:
            Tuple of (success, message)
        """
        cart = self.get_cart(cart_id)
        if not cart:
            return False, "Cart not found or expired"
        
        # Get product information
        product = db_manager.get_product_by_id(product_id)
        if not product:
            return False, "Product not found"
        
        if not product.is_active:
            return False, "Product is discontinued"
        
        # Check inventory availability
        if product.stock_quantity < quantity:
            return False, f"Insufficient stock. Available: {product.stock_quantity}"
        
        # Check if item already exists in cart
        existing_item = next((item for item in cart.items if item.product_id == product_id), None)
        
        if existing_item:
            # Update existing item
            new_quantity = existing_item.quantity + quantity
            if new_quantity > config.guardrails.max_item_quantity:
                return False, f"Cannot exceed maximum quantity of {config.guardrails.max_item_quantity}"
            
            # Check if new total quantity is available in inventory
            if product.stock_quantity < new_quantity:
                return False, f"Insufficient stock for updated quantity. Available: {product.stock_quantity}"
            
            existing_item.quantity = new_quantity
            existing_item.total_price = existing_item.unit_price * new_quantity
        else:
            # Add new item
            if quantity > config.guardrails.max_item_quantity:
                return False, f"Cannot exceed maximum quantity of {config.guardrails.max_item_quantity}"
            
            cart_item = CartItem(
                product_id=product_id,
                product_name=product.name,
                quantity=quantity,
                unit_price=product.price,
                total_price=product.price * quantity
            )
            cart.items.append(cart_item)
        
        # Update cart totals
        self._update_cart_totals(cart)
        cart.updated_at = datetime.now()
        
        self.logger.info(f"Added {quantity}x {product.name} to cart {cart_id}")
        return True, "Item added to cart"
    
    def remove_item_from_cart(self, cart_id: str, product_id: int, quantity: Optional[int] = None) -> Tuple[bool, str]:
        """Remove item from shopping cart.
        
        Args:
            cart_id: Cart identifier
            product_id: Product identifier
            quantity: Quantity to remove (None to remove all)
            
        Returns:
            Tuple of (success, message)
        """
        cart = self.get_cart(cart_id)
        if not cart:
            return False, "Cart not found or expired"
        
        item = next((item for item in cart.items if item.product_id == product_id), None)
        if not item:
            return False, "Item not found in cart"
        
        if quantity is None or quantity >= item.quantity:
            # Remove entire item
            cart.items.remove(item)
        else:
            # Remove partial quantity
            item.quantity -= quantity
            item.total_price = item.unit_price * item.quantity
        
        # Update cart totals
        self._update_cart_totals(cart)
        cart.updated_at = datetime.now()
        
        self.logger.info(f"Removed item from cart {cart_id}")
        return True, "Item removed from cart"
    
    def update_cart_item(self, cart_id: str, product_id: int, quantity: int) -> Tuple[bool, str]:
        """Update quantity of item in cart.
        
        Args:
            cart_id: Cart identifier
            product_id: Product identifier
            quantity: New quantity
            
        Returns:
            Tuple of (success, message)
        """
        cart = self.get_cart(cart_id)
        if not cart:
            return False, "Cart not found or expired"
        
        # Get product information
        product = db_manager.get_product_by_id(product_id)
        if not product:
            return False, "Product not found"
        
        item = next((item for item in cart.items if item.product_id == product_id), None)
        if not item:
            return False, "Item not found in cart"
        
        if quantity <= 0:
            return self.remove_item_from_cart(cart_id, product_id)
        
        if quantity > config.guardrails.max_item_quantity:
            return False, f"Cannot exceed maximum quantity of {config.guardrails.max_item_quantity}"
        
        # Check inventory availability
        if product.stock_quantity < quantity:
            return False, f"Insufficient stock. Available: {product.stock_quantity}"
        
        # Update item
        item.quantity = quantity
        item.total_price = item.unit_price * quantity
        
        # Update cart totals
        self._update_cart_totals(cart)
        cart.updated_at = datetime.now()
        
        self.logger.info(f"Updated {product.name} quantity to {quantity} in cart {cart_id}")
        return True, "Cart item updated"
    
    def get_cart_summary(self, cart_id: str) -> Optional[Dict[str, Any]]:
        """Get cart summary for display.
        
        Args:
            cart_id: Cart identifier
            
        Returns:
            Cart summary dictionary
        """
        cart = self.get_cart(cart_id)
        if not cart:
            return None
        
        return {
            'cart_id': cart.cart_id,
            'customer_id': cart.customer_id,
            'item_count': len(cart.items),
            'items': [
                {
                    'product_id': item.product_id,
                    'product_name': item.product_name,
                    'quantity': item.quantity,
                    'unit_price': item.unit_price,
                    'total_price': item.total_price
                }
                for item in cart.items
            ],
            'subtotal': cart.subtotal,
            'tax_amount': cart.tax_amount,
            'total_amount': cart.total_amount,
            'status': cart.status.value,
            'updated_at': cart.updated_at.isoformat()
        }
    
    def checkout_cart(self, cart_id: str, customer_id: str) -> Tuple[Optional[int], str]:
        """Convert cart to order and process checkout.
        
        Args:
            cart_id: Cart identifier
            customer_id: Customer identifier
            
        Returns:
            Tuple of (order_id, message)
        """
        cart = self.get_cart(cart_id)
        if not cart:
            return None, "Cart not found or expired"
        
        if customer_id != cart.customer_id:
            return None, "Customer ID mismatch"
        
        if len(cart.items) == 0:
            return None, "Cart is empty"
        
        # Validate cart with guardrails
        cart_data = self._cart_to_order_data(cart)
        validation_report = guardrails_engine.validate_order_confirmation(cart_data)
        
        if not validation_report.passed:
            return None, f"Cart validation failed: {', '.join(validation_report.failed_rules)}"
        
        # Convert cart items to order items
        order_items = []
        for item in cart.items:
            order_items.append({
                'product_id': item.product_id,
                'quantity': item.quantity,
                'unit_price': item.unit_price
            })
        
        # Create order
        order_id = db_manager.create_order(customer_id, order_items)
        if not order_id:
            return None, "Failed to create order"
        
        # Update cart status
        cart.status = CartStatus.COMPLETED
        
        self.logger.info(f"Cart {cart_id} checked out as order {order_id}")
        return order_id, f"Order {order_id} created successfully"
    
    def clear_cart(self, cart_id: str) -> bool:
        """Clear all items from cart.
        
        Args:
            cart_id: Cart identifier
            
        Returns:
            True if successful
        """
        cart = self.get_cart(cart_id)
        if not cart:
            return False
        
        cart.items = []
        self._update_cart_totals(cart)
        cart.updated_at = datetime.now()
        
        self.logger.info(f"Cleared cart {cart_id}")
        return True
    
    def _update_cart_totals(self, cart: ShoppingCart) -> None:
        """Update cart totals (subtotal, tax, total).
        
        Args:
            cart: Cart to update
        """
        cart.subtotal = sum(item.total_price for item in cart.items)
        cart.tax_amount = 0.0
        cart.total_amount = cart.subtotal
    
    def _is_cart_expired(self, cart: ShoppingCart) -> bool:
        """Check if cart has expired.
        
        Args:
            cart: Cart to check
            
        Returns:
            True if expired
        """
        time_diff = datetime.now() - cart.updated_at
        return time_diff.total_seconds() > self.cart_timeout
    
    def _cart_to_order_data(self, cart: ShoppingCart) -> Dict[str, Any]:
        """Convert cart to order data format for validation.
        
        Args:
            cart: Cart to convert
            
        Returns:
            Order data dictionary
        """
        return {
            'items': [
                {
                    'product_id': item.product_id,
                    'quantity': item.quantity,
                    'unit_price': item.unit_price
                }
                for item in cart.items
            ],
            'total_amount': cart.total_amount
        }


class OrderProcessor:
    """Order processing system for handling complete order lifecycle.
    
    This class manages:
    - Order creation and validation
    - Order status updates
    - Order fulfillment and tracking
    - Order cancellation and refunds
    - Integration with inventory management
    """
    
    def __init__(self):
        """Initialize the order processor."""
        self.logger = logging.getLogger(__name__)
        self.cart_manager = CartManager()
    
    def create_order_from_speech(self, customer_id: str, order_data: Dict[str, Any]) -> Tuple[Optional[int], str]:
        """Create order from speech-recognized data.
        
        Args:
            customer_id: Customer identifier
            order_data: Order data from speech recognition
            
        Returns:
            Tuple of (order_id, message)
        """
        # Validate order data with guardrails
        validation_report = guardrails_engine.validate_order_intent(order_data)
        
        if not validation_report.passed:
            error_msg = f"Order validation failed: {', '.join(validation_report.failed_rules)}"
            self.logger.warning(f"Order creation failed for {customer_id}: {error_msg}")
            return None, error_msg
        
        # Convert speech data to order items
        order_items = []
        for product_data in order_data.get('products', []):
            product_name = product_data.get('name', '')
            quantity = product_data.get('quantity', 0)
            
            product = db_manager.get_product_by_name(product_name)
            if product:
                order_items.append({
                    'product_id': product.id,
                    'quantity': quantity,
                    'unit_price': product.price
                })
        
        if not order_items:
            return None, "No valid items in order"
        
        # Create order
        order_id = db_manager.create_order(customer_id, order_items)
        if not order_id:
            return None, "Failed to create order - inventory check failed"
        
        self.logger.info(f"Created order {order_id} for customer {customer_id}")
        return order_id, f"Order {order_id} created successfully"
    
    def get_order_status(self, order_id: int) -> Optional[Dict[str, Any]]:
        """Get order status and details.
        
        Args:
            order_id: Order identifier
            
        Returns:
            Order details dictionary
        """
        order = db_manager.get_order_by_id(order_id)
        if not order:
            return None
        
        return {
            'order_id': order.id,
            'customer_id': order.customer_id,
            'status': order.status,
            'total_amount': order.total_amount,
            'created_at': order.created_at.isoformat(),
            'updated_at': order.updated_at.isoformat(),
            'items': [
                {
                    'product_id': item.product_id,
                    'product_name': item.product_name,
                    'quantity': item.quantity,
                    'unit_price': item.unit_price,
                    'total_price': item.quantity * item.unit_price
                }
                for item in order.items
            ]
        }
    
    def update_order_status(self, order_id: int, status: OrderStatus) -> bool:
        """Update order status.
        
        Args:
            order_id: Order identifier
            status: New status
            
        Returns:
            True if successful
        """
        success = db_manager.update_order_status(order_id, status.value)
        if success:
            self.logger.info(f"Updated order {order_id} status to {status.value}")
        return success
    
    def cancel_order(self, order_id: int, reason: str = "") -> bool:
        """Cancel an order and restock inventory.
        
        Args:
            order_id: Order identifier
            reason: Reason for cancellation
            
        Returns:
            True if successful
        """
        order = db_manager.get_order_by_id(order_id)
        if not order:
            return False
        
        if order.status in ['completed', 'cancelled']:
            return False
        
        # Restock inventory
        for item in order.items:
            inventory_manager.record_restock(item.product_id, item.quantity, "Order cancellation")
        
        # Update order status
        success = self.update_order_status(order_id, OrderStatus.CANCELLED)
        if success:
            self.logger.info(f"Cancelled order {order_id}: {reason}")
        
        return success
    
    def get_customer_orders(self, customer_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get order history for a customer.
        
        Args:
            customer_id: Customer identifier
            limit: Maximum number of orders to return
            
        Returns:
            List of order summaries
        """
        orders = db_manager.get_orders_by_customer(customer_id)
        return [
            {
                'order_id': order.id,
                'status': order.status,
                'total_amount': order.total_amount,
                'created_at': order.created_at.isoformat(),
                'item_count': len(order.items)
            }
            for order in orders[:limit]
        ]


# Global order processing instances
cart_manager = CartManager()
order_processor = OrderProcessor()
