"""
Simple Working MVP for Speech-to-Speech AI Grocery Ordering System

This is a text-based version that demonstrates the core functionality
without requiring speech processing setup. Perfect for testing the
guardrails and order processing logic.

Usage:
    python simple_mvp.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from speech_to_speech_ai.database import db_manager
from speech_to_speech_ai.inventory import inventory_manager
from speech_to_speech_ai.guardrails import guardrails_engine
from speech_to_speech_ai.order_processing import cart_manager, order_processor


class SimpleGrocerySystem:
    """Simple text-based grocery ordering system."""
    
    def __init__(self):
        """Initialize the simple system."""
        self.customer_id = "test_customer_001"
        self.cart_id = None
        print("🛒 Simple Grocery Ordering System - MVP")
        print("=" * 50)
        print("Available commands:")
        print("  order <product> <quantity> - Add item to cart")
        print("  cart - Show cart contents")
        print("  checkout - Complete order")
        print("  products - List available products")
        print("  quit - Exit system")
        print("=" * 50)
    
    def run(self):
        """Run the simple ordering system."""
        while True:
            try:
                command = input("\n> ").strip().lower()
                
                if command == "quit":
                    print("Thank you for shopping!")
                    break
                elif command == "products":
                    self.show_products()
                elif command == "cart":
                    self.show_cart()
                elif command == "checkout":
                    self.checkout()
                elif command.startswith("order "):
                    self.process_order_command(command)
                else:
                    print("Unknown command. Try: order, cart, checkout, products, quit")
                    
            except KeyboardInterrupt:
                print("\n\nThank you for shopping!")
                break
            except Exception as e:
                print(f"Error: {e}")
    
    def show_products(self):
        """Show available products."""
        print("\n📦 Available Products:")
        print("-" * 30)
        
        categories = ["Fruits", "Dairy", "Bakery", "Meat", "Pantry", "Vegetables"]
        
        for category in categories:
            products = db_manager.get_products_by_category(category)
            if products:
                print(f"\n{category}:")
                for product in products:
                    status = "✅ In Stock" if product.stock_quantity > 0 else "❌ Out of Stock"
                    print(f"  {product.name}: ${product.price:.2f} ({product.stock_quantity} available) - {status}")
    
    def process_order_command(self, command):
        """Process an order command."""
        parts = command.split()
        if len(parts) < 3:
            print("Usage: order <product> <quantity>")
            return
        
        # Extract product name and quantity
        product_name = " ".join(parts[1:-1])
        try:
            quantity = int(parts[-1])
        except ValueError:
            print("Quantity must be a number")
            return
        
        # Find product
        product = db_manager.get_product_by_name(product_name)
        if not product:
            print(f"❌ Product '{product_name}' not found")
            return
        
        # Create cart if needed
        if not self.cart_id:
            self.cart_id = cart_manager.create_cart(self.customer_id)
            print(f"🛒 Created new cart: {self.cart_id}")
        
        # Add to cart
        success, message = cart_manager.add_item_to_cart(self.cart_id, product.id, quantity)
        
        if success:
            print(f"✅ Added {quantity}x {product.name} to cart")
        else:
            print(f"❌ {message}")
    
    def show_cart(self):
        """Show current cart contents."""
        if not self.cart_id:
            print("🛒 Your cart is empty")
            return
        
        summary = cart_manager.get_cart_summary(self.cart_id)
        if not summary:
            print("🛒 Cart not found")
            return
        
        print(f"\n🛒 Cart Contents (Cart ID: {self.cart_id}):")
        print("-" * 40)
        
        if summary['item_count'] == 0:
            print("Empty cart")
            return
        
        for item in summary['items']:
            print(f"  {item['quantity']}x {item['product_name']} @ ${item['unit_price']:.2f} = ${item['total_price']:.2f}")
        
        print("-" * 40)
        print(f"  Subtotal: ${summary['subtotal']:.2f}")
        print(f"  Tax (8%): ${summary['tax_amount']:.2f}")
        print(f"  Total:    ${summary['total_amount']:.2f}")
    
    def checkout(self):
        """Complete the order."""
        if not self.cart_id:
            print("🛒 Your cart is empty")
            return
        
        summary = cart_manager.get_cart_summary(self.cart_id)
        if not summary or summary['item_count'] == 0:
            print("🛒 Your cart is empty")
            return
        
        print(f"\n📋 Order Summary:")
        print("-" * 40)
        
        for item in summary['items']:
            print(f"  {item['quantity']}x {item['product_name']} @ ${item['unit_price']:.2f} = ${item['total_price']:.2f}")
        
        print("-" * 40)
        print(f"  Total: ${summary['total_amount']:.2f}")
        
        # Validate with guardrails
        print("\n🔍 Validating order with guardrails...")
        cart_data = {
            'items': [
                {
                    'product_id': item['product_id'],
                    'quantity': item['quantity'],
                    'unit_price': item['unit_price']
                }
                for item in summary['items']
            ],
            'total_amount': summary['total_amount']
        }
        
        validation_report = guardrails_engine.validate_order_confirmation(cart_data)
        
        if not validation_report.passed:
            print(f"❌ Order validation failed: {', '.join(validation_report.failed_rules)}")
            return
        
        print("✅ Order validation passed!")
        
        # Confirm order
        confirm = input("\nConfirm order? (yes/no): ").strip().lower()
        if confirm == "yes":
            order_id, message = cart_manager.checkout_cart(self.cart_id, self.customer_id)
            if order_id:
                print(f"🎉 Order {order_id} confirmed successfully!")
                print("Thank you for your business!")
                self.cart_id = None  # Reset cart
            else:
                print(f"❌ Order failed: {message}")
        else:
            print("Order cancelled")


def main():
    """Main entry point."""
    try:
        system = SimpleGrocerySystem()
        system.run()
    except Exception as e:
        print(f"System error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()