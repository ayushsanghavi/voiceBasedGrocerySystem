"""
Test script for the Speech-to-Speech AI Grocery Ordering System MVP

This script tests the core functionality of the system without requiring
actual speech input. It validates the guardrails, order processing, and
inventory management components.

Usage:
    python test_mvp.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from speech_to_speech_ai.database import db_manager
from speech_to_speech_ai.inventory import inventory_manager, inventory_validator
from speech_to_speech_ai.guardrails import guardrails_engine
from speech_to_speech_ai.order_processing import cart_manager, order_processor
from speech_to_speech_ai.main import GroceryOrderingSystem


def test_database_setup():
    """Test database initialization and sample data."""
    print("=== Testing Database Setup ===")
    
    # Test product retrieval
    products = db_manager.get_products_by_category("Fruits")
    print(f"Found {len(products)} fruit products")
    
    for product in products:
        print(f"  - {product.name}: ${product.price:.2f} (Stock: {product.stock_quantity})")
    
    return len(products) > 0


def test_inventory_management():
    """Test inventory operations and validation."""
    print("\n=== Testing Inventory Management ===")
    
    # Test stock checking
    product = db_manager.get_product_by_name("Organic Apples")
    if product:
        available, message = inventory_manager.check_availability(product.id, 5)
        print(f"Stock check for 5 apples: {message}")
        
        # Test low stock alerts
        alerts = inventory_manager.get_low_stock_alerts()
        print(f"Low stock alerts: {len(alerts)}")
        
        return available
    return False


def test_guardrails():
    """Test guardrails validation."""
    print("\n=== Testing Guardrails ===")
    
    # Test valid order
    valid_order = {
        'products': [
            {'name': 'Organic Apples', 'quantity': 2, 'price': 2.99},
            {'name': 'Bananas', 'quantity': 3, 'price': 0.59}
        ],
        'order_total': 7.75  # 2*2.99 + 3*0.59
    }
    
    report = guardrails_engine.validate_order_intent(valid_order)
    print(f"Valid order validation: {'PASS' if report.passed else 'FAIL'}")
    print(f"Confidence score: {report.confidence_score:.2f}")
    
    # Test invalid order (product not found)
    invalid_order = {
        'products': [
            {'name': 'Nonexistent Product', 'quantity': 1, 'price': 1.00}
        ]
    }
    
    report = guardrails_engine.validate_order_intent(invalid_order)
    print(f"Invalid order validation: {'PASS' if report.passed else 'FAIL'}")
    print(f"Failed rules: {report.failed_rules}")
    
    return report.passed == False  # Should fail


def test_cart_management():
    """Test shopping cart operations."""
    print("\n=== Testing Cart Management ===")
    
    # Create cart
    cart_id = cart_manager.create_cart("test_customer")
    print(f"Created cart: {cart_id}")
    
    # Add item
    product = db_manager.get_product_by_name("Milk")
    if product:
        success, message = cart_manager.add_item_to_cart(cart_id, product.id, 2)
        print(f"Add milk to cart: {message}")
        
        # Get cart summary
        summary = cart_manager.get_cart_summary(cart_id)
        if summary:
            print(f"Cart items: {summary['item_count']}")
            print(f"Cart total: ${summary['total_amount']:.2f}")
        
        return success
    return False


def test_order_processing():
    """Test order creation and processing."""
    print("\n=== Testing Order Processing ===")
    
    # Create test order data
    order_data = {
        'products': [
            {'name': 'Bread', 'quantity': 1},
            {'name': 'Eggs', 'quantity': 1}
        ]
    }
    
    # Process order
    order_id, message = order_processor.create_order_from_speech("test_customer", order_data)
    print(f"Order creation: {message}")
    
    if order_id:
        # Check order status
        order_details = order_processor.get_order_status(order_id)
        if order_details:
            print(f"Order {order_id} status: {order_details['status']}")
            print(f"Order total: ${order_details['total_amount']:.2f}")
    
    return order_id is not None


def test_mvp_system():
    """Test the main system components."""
    print("\n=== Testing MVP System ===")
    
    try:
        # Initialize system (without starting it)
        system = GroceryOrderingSystem()
        print("System initialized successfully")
        
        # Test order parsing
        test_orders = [
            "I want 3 apples and 2 bananas",
            "Give me 1 milk and 1 bread",
            "I need 5 eggs"
        ]
        
        for order_text in test_orders:
            order_data = system.parse_order_text(order_text)
            print(f"Parsed '{order_text}': {len(order_data.get('products', []))} products")
        
        return True
    except Exception as e:
        print(f"System test failed: {e}")
        return False


def run_all_tests():
    """Run all tests and report results."""
    print("🧪 Running Speech-to-Speech Grocery Ordering System MVP Tests\n")
    
    tests = [
        ("Database Setup", test_database_setup),
        ("Inventory Management", test_inventory_management),
        ("Guardrails", test_guardrails),
        ("Cart Management", test_cart_management),
        ("Order Processing", test_order_processing),
        ("MVP System", test_mvp_system)
    ]
    
    results = []
    
    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result, None))
        except Exception as e:
            results.append((test_name, False, str(e)))
    
    # Print results
    print("\n" + "="*50)
    print("TEST RESULTS SUMMARY")
    print("="*50)
    
    passed = 0
    total = len(results)
    
    for test_name, success, error in results:
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{test_name:20} | {status}")
        if error:
            print(f"                     Error: {error}")
        if success:
            passed += 1
    
    print(f"\nOverall: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed! The MVP is ready to use.")
        print("\nTo run the system:")
        print("  python speech_to_speech_ai/main.py")
        print("\nSay 'hello' to start ordering!")
    else:
        print(f"\n⚠️  {total - passed} test(s) failed. Please check the errors above.")
    
    return passed == total


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)