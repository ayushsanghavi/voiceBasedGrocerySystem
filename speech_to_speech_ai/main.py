"""
Speech-to-Speech AI Grocery Ordering System - MVP

Minimal Viable Product implementation using the existing infrastructure.
Focuses on core functionality: speech recognition, order processing, and guardrails.

Usage:
    python main.py

Author: AI Assistant
Created: 2025-03-13
Version: 1.0.0
"""

import logging
import re
import time
import sys
from typing import Dict, Any, Optional, List

# Import our infrastructure modules
from speech_to_speech_ai.config import config
from speech_to_speech_ai.speech_interface import speech_processor, conversation_manager
from speech_to_speech_ai.database import db_manager
from speech_to_speech_ai.inventory import inventory_manager
from speech_to_speech_ai.guardrails import guardrails_engine
from speech_to_speech_ai.order_processing import cart_manager, order_processor


class GroceryOrderingSystem:
    """Minimal speech-to-speech grocery ordering system.
    
    This MVP provides:
    - Voice-activated order taking
    - Real-time inventory validation
    - Order confirmation and placement
    - Strong guardrails against hallucination
    """
    
    def __init__(self):
        """Initialize the grocery ordering system."""
        # Set up logging
        logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
        self.logger = logging.getLogger(__name__)

        # Reduce noise from subsystem loggers
        for noisy_logger in [
            "speech_to_speech_ai.speech_interface",
            "speech_to_speech_ai.order_processing",
            "speech_to_speech_ai.guardrails",
            "speech_to_speech_ai.inventory",
        ]:
            logging.getLogger(noisy_logger).setLevel(logging.ERROR)
        
        self.customer_id = "customer_01"  # Simple customer ID for MVP
        self.cart_id = None
        
        # System state
        self.is_active = False
        
        self.logger.info("Grocery Ordering System")
    
    def start_system(self) -> None:
        """Start the grocery ordering system."""
        self.is_active = True
        
        try:
            while self.is_active:
                # Wait for keyboard trigger or voice trigger
                self.logger.info("Waiting for start trigger...")
                try:
                    user_input = input("Press Enter or type 'hello' to start (or 'quit' to exit): ").strip().lower()
                except EOFError:
                    user_input = ""

                if user_input in {"quit", "exit"}:
                    break

                if user_input not in {"", "hello"}:
                    # Fallback to voice trigger if user typed something else
                    self.logger.info("Waiting for voice trigger 'hello'...")
                    triggered = speech_processor.wait_for_voice_trigger("hello", timeout=30.0)
                    if not triggered:
                        continue
                
                # Ensure microphone is available
                if not speech_processor.is_microphone_available():
                    print("Microphone not detected. Please check macOS microphone permissions and input device, then try again.")
                    break

                # Start conversation
                conversation_manager.start_conversation()
                self.cart_id = cart_manager.create_cart(self.customer_id)
                
                # Greet customer
                speech_processor.speak_text("Hello! Welcome to Grocery Ordering System. What would you like to order today?")
                
                # Main ordering loop
                self.ordering_loop()
                
        except KeyboardInterrupt:
            self.logger.info("System shutdown requested")
        finally:
            self.shutdown()
    
    def ordering_loop(self) -> None:
        """Main ordering conversation loop."""
        max_attempts = 5
        attempts = 0
        
        while attempts < max_attempts and conversation_manager.is_conversation_active():
            try:
                # Listen for order
                speech_processor.speak_text("Please tell me what you'd like to order.")
                result = speech_processor.listen_for_speech(timeout=10.0)
                
                if not result:
                    attempts += 1
                    if attempts >= max_attempts:
                        speech_processor.speak_text("I'm having trouble understanding. Let's try again later.")
                        break
                    
                    speech_processor.speak_text("I didn't catch that. Could you please repeat?")
                    continue
                
                # Handle cancel/stop
                if any(word in result.text.lower() for word in ["cancel", "stop", "exit"]):
                    speech_processor.speak_text("Okay, cancelling the order.")
                    cart_manager.clear_cart(self.cart_id)
                    break

                # If user responds with yes/no at the order prompt, nudge them to provide items
                if self._is_yes_no_cancel(result.text):
                    speech_processor.speak_text("Please tell me the items you'd like to order, for example: '3 apples and 2 bananas'.")
                    attempts += 1
                    continue

                # If user responds with yes/no at the order prompt, nudge them to provide items
                if self._is_yes_no_cancel(result.text):
                    speech_processor.speak_text("Please tell me the items you'd like to order, for example: '3 apples and 2 bananas'.")
                    attempts += 1
                    continue

                # Process the order
                order_success = self.process_order(result.text, result.confidence)
                
                if order_success:
                    # Ask if they want to place the order now
                    place_order = self._listen_yes_no_cancel(
                        "Do you want to place the order now? Say 'yes' or 'no'.",
                        timeout=8.0,
                        retries=1,
                    )
                    if place_order == "yes":
                        order_id = self.checkout_order()
                        self._handle_next_action(after_order=order_id is not None)
                        break
                    if place_order == "cancel":
                        speech_processor.speak_text("Okay, cancelling the order.")
                        cart_manager.clear_cart(self.cart_id)
                        break

                    # They said no or did not respond clearly
                    self._handle_next_action(after_order=False)
                    if not self.is_active:
                        break
                    attempts = 0
                
                attempts = 0  # Reset attempts on successful processing
                
            except Exception as e:
                self.logger.error(f"Error in ordering loop: {e}")
                speech_processor.speak_text("I'm having trouble processing your order. Let's try again.")
                attempts += 1
        
        conversation_manager.end_conversation()
    
    def process_order(self, speech_text: str, speech_confidence: Optional[float] = None) -> bool:
        """Process a speech order request.
        
        Args:
            speech_text: Recognized speech text
            speech_confidence: Optional speech confidence score
            
        Returns:
            True if order processed successfully
        """
        try:
            self.logger.info(f"Processing order: {speech_text}")
            
            # Simple keyword-based order parsing (MVP approach)
            order_data = self.parse_order_text(speech_text)
            if speech_confidence is not None:
                order_data["speech_confidence"] = speech_confidence
            
            if not order_data.get('products'):
                speech_processor.speak_text("I didn't understand your order. Please say something like 'I want 3 apples'.")
                return False
            
            # Validate with guardrails
            validation_report = guardrails_engine.validate_order_intent(order_data)
            
            if not validation_report.passed:
                error_msg = guardrails_engine.apply_fallback_response(
                    "validation_failed", 
                    {"failed_rules": validation_report.failed_rules}
                )
                speech_processor.speak_text(error_msg)
                return False
            
            # Pre-validate and add items to cart (all-or-nothing)
            added_items = []
            for product_data in order_data['products']:
                product_name = product_data.get('name', '')
                quantity = product_data.get('quantity', 1)
                
                product = db_manager.get_product_by_name(product_name)
                if product:
                    if product.stock_quantity < quantity:
                        speech_processor.speak_text(
                            f"Sorry, we only have {product.stock_quantity} of {product_name} in stock."
                        )
                        # Rollback any added items
                        for added in added_items:
                            cart_manager.remove_item_from_cart(self.cart_id, added['product_id'], added['quantity'])
                        return False

                    success, message = cart_manager.add_item_to_cart(
                        self.cart_id, product.id, quantity
                    )
                    
                    if success:
                        speech_processor.speak_text(f"Added {quantity} {product_name} to your cart.")
                        added_items.append({'product_id': product.id, 'quantity': quantity})
                    else:
                        speech_processor.speak_text(f"Sorry, {message}")
                        for added in added_items:
                            cart_manager.remove_item_from_cart(self.cart_id, added['product_id'], added['quantity'])
                        return False
                else:
                    speech_processor.speak_text(f"Sorry, I couldn't find {product_name} in our inventory.")
                    for added in added_items:
                        cart_manager.remove_item_from_cart(self.cart_id, added['product_id'], added['quantity'])
                    return False
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error processing order: {e}")
            speech_processor.speak_text("I'm having trouble with your order. Let's try again.")
            return False
    
    def parse_order_text(self, text: str) -> Dict[str, Any]:
        """Simple order parsing from speech text.
        
        Args:
            text: Speech text to parse
            
        Returns:
            Parsed order data
        """
        text = text.lower()
        products: List[Dict[str, Any]] = []

        # Simple keyword matching for MVP with synonyms/plurals
        product_keywords = {
            'apple': 'Organic Apples',
            'apples': 'Organic Apples',
            'banana': 'Bananas',
            'bananas': 'Bananas',
            'milk': 'Milk',
            'egg': 'Eggs',
            'eggs': 'Eggs',
            'bread': 'Bread',
            'chicken': 'Chicken Breast',
            'rice': 'Rice',
            'pasta': 'Pasta',
            'tomato': 'Tomatoes',
            'tomatoes': 'Tomatoes',
            'carrot': 'Carrots',
            'carrots': 'Carrots'
        }

        import re
        # Normalize number words to digits for basic cases
        number_words = {
            "one": "1",
            "two": "2",
            "three": "3",
            "four": "4",
            "five": "5",
            "six": "6",
            "seven": "7",
            "eight": "8",
            "nine": "9",
            "ten": "10",
        }
        for word, digit in number_words.items():
            text = re.sub(rf'\b{word}\b', digit, text)

        item_pattern = r'(apples?|bananas?|milk|eggs?|bread|chicken|rice|pasta|tomatoes?|carrots?)'

        # Collect items in order of appearance
        items = []
        for m in re.finditer(rf'\b{item_pattern}\b', text):
            item_word = m.group(1)
            items.append({
                'item': item_word,
                'start': m.start(),
                'end': m.end(),
                'quantity': None
            })

        # Assign quantities when adjacent: "3 apples" or "apples 3"
        for m in re.finditer(rf'\b(\d+)\s+{item_pattern}\b', text):
            qty = int(m.group(1))
            item_word = m.group(2)
            # Find the first matching item span that doesn't have quantity yet
            for it in items:
                if it['item'] == item_word and it['quantity'] is None and it['start'] >= m.start():
                    it['quantity'] = qty
                    break

        for m in re.finditer(rf'\b{item_pattern}\s+(\d+)\b', text):
            item_word = m.group(1)
            qty = int(m.group(2))
            for it in items:
                if it['item'] == item_word and it['quantity'] is None and it['start'] <= m.start():
                    it['quantity'] = qty
                    break

        # If there's a trailing number and any item without quantity, assign it to the last such item
        trailing_num = re.search(r'\b(\d+)\b\s*$', text)
        if trailing_num:
            trailing_qty = int(trailing_num.group(1))
            for it in reversed(items):
                if it['quantity'] is None:
                    it['quantity'] = trailing_qty
                    break

        # Default remaining quantities to 1
        for it in items:
            if it['quantity'] is None:
                it['quantity'] = 1

        # Aggregate by product name
        totals: Dict[str, int] = {}
        for it in items:
            full_name = product_keywords.get(it['item'], it['item'])
            totals[full_name] = totals.get(full_name, 0) + it['quantity']

        for full_name, qty in totals.items():
            product = db_manager.get_product_by_name(full_name)
            products.append({
                'name': full_name,
                'quantity': qty,
                **({'price': product.price} if product else {})
            })

        return {'products': products}
    
    def checkout_order(self) -> Optional[int]:
        """Process order checkout."""
        try:
            # Get cart summary
            cart_summary = cart_manager.get_cart_summary(self.cart_id)
            if not cart_summary or cart_summary['item_count'] == 0:
                speech_processor.speak_text("Your cart is empty. No order to process.")
                return None
            
            # Place order directly (confirmation already handled earlier)
            speech_processor.speak_text("Placing your order now.")
            order_id, message = cart_manager.checkout_cart(self.cart_id, self.customer_id)
            
            if order_id:
                speech_processor.speak_text(f"Order {order_id} confirmed successfully! Thank you for your business.")
                return order_id
            else:
                speech_processor.speak_text(f"Order failed: {message}")
                return None
                
        except Exception as e:
            self.logger.error(f"Error in checkout: {e}")
            speech_processor.speak_text("There was an error processing your order. Please try again.")
            return None
    
    def shutdown(self) -> None:
        """Shutdown the system gracefully."""
        self.is_active = False
        speech_processor.stop_listening()
        speech_processor.stop_speaking()
        self.logger.info("System shutdown complete")

    def _listen_yes_no_cancel(self, prompt: str, timeout: float = 6.0, retries: int = 1) -> Optional[str]:
        """Listen for a yes/no/cancel response with simple retries.

        Returns:
            "yes", "no", "cancel", or None if no clear response.
        """
        yes_words = {"y", "ya", "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "go", "ahead"}
        no_words = {"n", "no", "nope", "nah", "not", "don't", "do not", "stop"}

        speech_processor.speak_text(prompt)
        for attempt in range(retries + 1):
            response = speech_processor.listen_for_speech(
                timeout=timeout,
                allow_low_confidence=True,
                adjust_duration=0.2,
                phrase_time_limit=3.0,
            )
            if not response:
                if attempt < retries:
                    speech_processor.speak_text("Please say 'yes' or 'no'.")
                continue
            text = response.text.lower()
            words = set(re.findall(r"\b\w+\b", text))
            if {"cancel", "stop", "exit"} & words:
                return "cancel"
            if words & yes_words:
                return "yes"
            if words & no_words:
                return "no"
            if "know" in words:
                return "no"
        return None

    def _is_yes_no_cancel(self, text: str) -> bool:
        """Quick check to detect yes/no/cancel utterances."""
        if not text:
            return False
        t = text.lower().strip()
        words = set(re.findall(r"\b\w+\b", t))
        yes_words = {"y", "ya", "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "go", "ahead"}
        no_words = {"n", "no", "nope", "nah"}
        if {"cancel", "stop", "exit"} & words:
            return True
        if words & yes_words:
            return True
        if words & no_words:
            return True
        if "know" in words:
            return True
        return False

    def _handle_next_action(self, after_order: bool) -> None:
        """Ask user what to do next and handle quit/continue."""
        if after_order:
            prompt = "What would you like to do next? You can say 'order more' or 'quit'."
        else:
            prompt = "What would you like to do next? You can say 'add more items' or 'quit'."

        speech_processor.speak_text(prompt)
        response = speech_processor.listen_for_speech(
            timeout=8.0,
            allow_low_confidence=True,
            adjust_duration=0.2,
            phrase_time_limit=3.0,
        )
        if response:
            text = response.text.lower()
            words = set(re.findall(r"\b\w+\b", text))
            if {"quit", "exit", "end", "stop"} & words:
                speech_processor.speak_text("Okay, ending the session. Goodbye.")
                self.is_active = False
                return

        if after_order:
            speech_processor.speak_text("Okay. If you'd like to place another order, say 'hello' at the start screen.")


def main():
    """Main entry point for the grocery ordering system."""
    try:
        # Initialize system
        system = GroceryOrderingSystem()
        
        # Start the system
        system.start_system()
        
    except Exception as e:
        logging.error(f"System error: {e}")
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
