"""
Guardrails Module for Speech-to-Speech AI Grocery Ordering System

This module provides comprehensive guardrails to prevent AI hallucination and
ensure accurate, reliable order processing. It implements validation rules,
confidence checking, and fallback mechanisms to maintain system integrity.

Key Features:
- AI hallucination prevention through strict validation
- Confidence threshold enforcement
- Order validation and verification
- Fallback mechanisms for uncertain responses
- Audit logging for compliance and debugging
- Real-time validation during conversation flow

Author: AI Assistant
Created: 2025-03-13
Version: 1.0.0
"""

import logging
import re
from typing import List, Dict, Optional, Tuple, Any, Union
from dataclasses import dataclass
from enum import Enum
import json
from datetime import datetime

from speech_to_speech_ai.database import db_manager, Product
from speech_to_speech_ai.inventory import inventory_manager, inventory_validator
from speech_to_speech_ai.config import config


class ValidationLevel(Enum):
    """Validation level for guardrail checks."""
    STRICT = "strict"
    MODERATE = "moderate"
    LENIENT = "lenient"


class ValidationResult(Enum):
    """Result of validation checks."""
    PASS = "pass"
    FAIL = "fail"
    WARNING = "warning"


@dataclass
class ValidationRule:
    """Validation rule for order processing.
    
    Attributes:
        name: Rule name
        description: Rule description
        level: Validation level
        enabled: Whether rule is active
        error_message: Message to show on failure
    """
    name: str
    description: str
    level: ValidationLevel
    enabled: bool
    error_message: str


@dataclass
class ValidationReport:
    """Report of validation results.
    
    Attributes:
        passed: Whether validation passed
        failed_rules: List of failed rules
        warnings: List of warning messages
        confidence_score: Overall confidence score
        details: Detailed validation information
    """
    passed: bool
    failed_rules: List[str]
    warnings: List[str]
    confidence_score: float
    details: Dict[str, Any]


class GuardrailsEngine:
    """Core guardrails engine to prevent AI hallucination and ensure accuracy.
    
    This class implements multiple layers of validation to ensure:
    - All product references are real and available
    - Order quantities are valid and in stock
    - Prices are accurate and up-to-date
    - Customer information is properly validated
    - Conversation flow maintains context accuracy
    
    Usage:
        guardrails = GuardrailsEngine()
        report = guardrails.validate_order_intent(intent_data)
        if report.passed:
            # Process order
            pass
    """
    
    def __init__(self):
        """Initialize the guardrails engine."""
        self.logger = logging.getLogger(__name__)
        self.config = config.guardrails
        
        # Validation rules
        self.rules = self._initialize_rules()
        
        # Context tracking
        self.conversation_context = {}
        self.validation_history = []
        
        self.logger.info("Guardrails engine initialized")
    
    def _initialize_rules(self) -> List[ValidationRule]:
        """Initialize validation rules.
        
        Returns:
            List of validation rules
        """
        return [
            ValidationRule(
                name="product_exists",
                description="Verify product exists in inventory",
                level=ValidationLevel.STRICT,
                enabled=True,
                error_message="Product not found in inventory"
            ),
            ValidationRule(
                name="product_active",
                description="Verify product is active and available",
                level=ValidationLevel.STRICT,
                enabled=True,
                error_message="Product is discontinued or unavailable"
            ),
            ValidationRule(
                name="stock_availability",
                description="Verify sufficient stock for requested quantity",
                level=ValidationLevel.STRICT,
                enabled=True,
                error_message="Insufficient stock available"
            ),
            ValidationRule(
                name="quantity_limits",
                description="Verify quantity is within allowed limits",
                level=ValidationLevel.MODERATE,
                enabled=True,
                error_message="Quantity exceeds maximum allowed"
            ),
            ValidationRule(
                name="price_accuracy",
                description="Verify prices match current inventory prices",
                level=ValidationLevel.STRICT,
                enabled=True,
                error_message="Price mismatch detected"
            ),
            ValidationRule(
                name="order_total",
                description="Verify order total calculation is correct",
                level=ValidationLevel.STRICT,
                enabled=True,
                error_message="Order total calculation error"
            ),
            ValidationRule(
                name="confidence_threshold",
                description="Verify AI confidence meets threshold",
                level=ValidationLevel.STRICT,
                enabled=True,
                error_message="AI confidence below acceptable threshold"
            )
        ]
    
    def validate_order_intent(self, intent_data: Dict[str, Any]) -> ValidationReport:
        """Validate order intent extracted from speech.
        
        Args:
            intent_data: Extracted intent data with products and quantities
            
        Returns:
            ValidationReport with results
        """
        failed_rules = []
        warnings = []
        confidence_score = 1.0
        details = {}
        
        # Validate each product in the order
        if 'products' in intent_data:
            for product_data in intent_data['products']:
                product_name = product_data.get('name', '')
                quantity = product_data.get('quantity', 0)
                
                # Find product
                product = db_manager.get_product_by_name(product_name)
                if not product:
                    failed_rules.append(f"product_exists: {product_name}")
                    confidence_score *= 0.5
                    continue
                
                # Validate product is active
                if not product.is_active:
                    failed_rules.append(f"product_active: {product_name}")
                    confidence_score *= 0.3
                    continue
                
                # Validate stock availability
                if product.stock_quantity < quantity:
                    failed_rules.append(f"stock_availability: {product_name}")
                    confidence_score *= 0.4
                    continue
                
                # Validate quantity limits
                if quantity > self.config.max_item_quantity:
                    failed_rules.append(f"quantity_limits: {product_name}")
                    confidence_score *= 0.8
                    warnings.append(f"Quantity {quantity} for {product_name} exceeds recommended limit")
                
                # Validate price accuracy (only if a price was provided)
                if 'price' in product_data:
                    expected_price = product_data.get('price', 0)
                    if expected_price != product.price:
                        failed_rules.append(f"price_accuracy: {product_name}")
                        confidence_score *= 0.6
                        warnings.append(
                            f"Price mismatch for {product_name}: expected {product.price}, got {expected_price}"
                        )
                
                # Add product details to validation report
                details[product_name] = {
                    'product_id': product.id,
                    'available_stock': product.stock_quantity,
                    'unit_price': product.price,
                    'category': product.category
                }
        
        # Validate order total if provided
        if 'order_total' in intent_data and 'products' in intent_data:
            calculated_total = sum(
                details.get(p['name'], {}).get('unit_price', 0) * p['quantity']
                for p in intent_data['products']
                if p['name'] in details
            )
            
            if abs(calculated_total - intent_data['order_total']) > 0.01:
                failed_rules.append("order_total")
                confidence_score *= 0.7
        
        # Check overall confidence threshold (optionally incorporate speech confidence)
        if 'speech_confidence' in intent_data:
            speech_conf = intent_data.get('speech_confidence', 1.0)
            if speech_conf < self.config.confidence_threshold:
                failed_rules.append("confidence_threshold")
                confidence_score *= 0.5

        # Check overall confidence threshold from computed score
        if confidence_score < self.config.confidence_threshold:
            failed_rules.append("confidence_threshold")
        
        passed = len(failed_rules) == 0
        
        report = ValidationReport(
            passed=passed,
            failed_rules=failed_rules,
            warnings=warnings,
            confidence_score=confidence_score,
            details=details
        )
        
        # Log validation result
        self._log_validation_result("order_intent", report)
        
        return report
    
    def validate_speech_confidence(self, confidence: float) -> bool:
        """Validate speech recognition confidence.
        
        Args:
            confidence: Speech recognition confidence score
            
        Returns:
            True if confidence is acceptable
        """
        if confidence < self.config.confidence_threshold:
            self.logger.warning(f"Low speech confidence: {confidence:.2f} < {self.config.confidence_threshold:.2f}")
            return False
        return True
    
    def validate_product_reference(self, product_name: str, quantity: int) -> Tuple[bool, str, Optional[Product]]:
        """Validate a single product reference.
        
        Args:
            product_name: Name of the product
            quantity: Requested quantity
            
        Returns:
            Tuple of (is_valid, message, product_object)
        """
        # Find product
        product = db_manager.get_product_by_name(product_name)
        if not product:
            return False, f"Product '{product_name}' not found", None
        
        if not product.is_active:
            return False, f"Product '{product_name}' is discontinued", product
        
        if product.stock_quantity < quantity:
            return False, f"Insufficient stock for '{product_name}': {product.stock_quantity} available, {quantity} requested", product
        
        if quantity > self.config.max_item_quantity:
            return False, f"Quantity {quantity} exceeds maximum {self.config.max_item_quantity} for '{product_name}'", product
        
        return True, "Product valid", product
    
    def validate_order_confirmation(self, order_data: Dict[str, Any]) -> ValidationReport:
        """Validate order before final confirmation.
        
        Args:
            order_data: Complete order data
            
        Returns:
            ValidationReport with final validation results
        """
        failed_rules = []
        warnings = []
        confidence_score = 1.0
        details = {}
        
        # Re-validate all products and quantities
        if 'items' in order_data:
            for item in order_data['items']:
                product_id = item.get('product_id')
                quantity = item.get('quantity')
                
                product = db_manager.get_product_by_id(product_id)
                if not product or product.stock_quantity < quantity:
                    failed_rules.append(f"stock_check: {product.name if product else 'Unknown'}")
                    confidence_score *= 0.3
        
        # Validate order total
        if 'total_amount' in order_data and 'items' in order_data:
            calculated_total = sum(
                item.get('unit_price', 0) * item.get('quantity', 0)
                for item in order_data['items']
            )
            
            if abs(calculated_total - order_data['total_amount']) > 0.01:
                failed_rules.append("final_total")
                confidence_score *= 0.5
        
        # Check for any last-minute stock changes
        stock_warnings = self._check_stock_changes(order_data)
        warnings.extend(stock_warnings)
        
        passed = len(failed_rules) == 0
        
        report = ValidationReport(
            passed=passed,
            failed_rules=failed_rules,
            warnings=warnings,
            confidence_score=confidence_score,
            details=details
        )
        
        self._log_validation_result("order_confirmation", report)
        
        return report
    
    def apply_fallback_response(self, error_type: str, context: Dict[str, Any]) -> str:
        """Generate fallback response for validation failures.
        
        Args:
            error_type: Type of error encountered
            context: Context information for the error
            
        Returns:
            Fallback response text
        """
        fallback_responses = {
            "product_not_found": "I'm sorry, I couldn't find that product. Could you please specify the exact name or try a different product?",
            "insufficient_stock": f"Unfortunately, we only have {context.get('available_stock', 0)} units of {context.get('product_name', '')} in stock. Would you like to adjust the quantity?",
            "confidence_low": "I didn't catch that clearly. Could you please repeat that?",
            "validation_failed": "I need to verify some information. Let me check our inventory for you.",
            "general_error": "I'm having trouble processing your request. Let me try again or you can try rephrasing your request."
        }
        
        response = fallback_responses.get(error_type, fallback_responses["general_error"])
        
        # Log fallback usage
        self.logger.info(f"Using fallback response for {error_type}: {response}")
        
        return response
    
    def enforce_context_consistency(self, current_context: Dict[str, Any], previous_context: Dict[str, Any]) -> bool:
        """Ensure conversation context remains consistent.
        
        Args:
            current_context: Current conversation context
            previous_context: Previous conversation context
            
        Returns:
            True if context is consistent
        """
        # Check for major context shifts that might indicate hallucination
        if 'products' in current_context and 'products' in previous_context:
            current_products = {p['name'] for p in current_context['products']}
            previous_products = {p['name'] for p in previous_context['products']}
            
            # Allow additions but flag major changes
            if not current_products.issuperset(previous_products):
                self.logger.warning("Potential context inconsistency detected in product list")
                return False
        
        return True
    
    def _check_stock_changes(self, order_data: Dict[str, Any]) -> List[str]:
        """Check for stock changes since order was created.
        
        Args:
            order_data: Order data to check
            
        Returns:
            List of stock change warnings
        """
        warnings = []
        
        if 'items' in order_data:
            for item in order_data['items']:
                product_id = item.get('product_id')
                requested_quantity = item.get('quantity')
                
                product = db_manager.get_product_by_id(product_id)
                if product and product.stock_quantity < requested_quantity:
                    warnings.append(
                        f"Stock update: Only {product.stock_quantity} units of {product.name} available (requested: {requested_quantity})"
                    )
        
        return warnings
    
    def _log_validation_result(self, validation_type: str, report: ValidationReport) -> None:
        """Log validation results for audit and debugging.
        
        Args:
            validation_type: Type of validation performed
            report: Validation report to log
        """
        log_data = {
            'timestamp': datetime.now().isoformat(),
            'validation_type': validation_type,
            'passed': report.passed,
            'confidence_score': report.confidence_score,
            'failed_rules': report.failed_rules,
            'warning_count': len(report.warnings)
        }
        
        self.logger.info(f"Guardrails validation: {validation_type} - {'PASS' if report.passed else 'FAIL'} "
                        f"(confidence: {report.confidence_score:.2f})")
        
        # Store in validation history
        self.validation_history.append(log_data)
        
        # Keep only last 100 entries
        if len(self.validation_history) > 100:
            self.validation_history.pop(0)


class HallucinationDetector:
    """Specialized detector for identifying potential AI hallucinations.
    
    This class implements heuristics and patterns to detect when the AI
    might be generating false or inaccurate information.
    """
    
    def __init__(self, guardrails_engine: GuardrailsEngine):
        """Initialize the hallucination detector.
        
        Args:
            guardrails_engine: GuardrailsEngine instance to use
        """
        self.logger = logging.getLogger(__name__)
        self.guardrails = guardrails_engine
        
        # Hallucination patterns
        self.hallucination_patterns = [
            r"let me check|let me verify|let me confirm",  # AI stalling
            r"according to our records|based on the information",  # Making up sources
            r"i believe|i think|i assume",  # Uncertain language
            r"approximately|around|about",  # Vague quantities when specific expected
        ]
    
    def detect_hallucination_risk(self, text: str, context: Dict[str, Any]) -> float:
        """Detect potential hallucination risk in text.
        
        Args:
            text: Text to analyze
            context: Conversation context
            
        Returns:
            Risk score (0.0 to 1.0) where higher values indicate higher risk
        """
        risk_score = 0.0
        
        # Check for hallucination patterns
        for pattern in self.hallucination_patterns:
            if re.search(pattern, text.lower()):
                risk_score += 0.2
        
        # Check for product claims without verification
        if 'products' in context:
            product_names = [p.get('name', '') for p in context['products']]
            for product_name in product_names:
                if product_name.lower() in text.lower():
                    # Verify the product actually exists
                    product = db_manager.get_product_by_name(product_name)
                    if not product:
                        risk_score += 0.5
        
        # Check for price claims
        price_pattern = r'\$\d+(\.\d{1,2})?'
        prices_in_text = re.findall(price_pattern, text)
        if prices_in_text and 'products' in context:
            # Verify prices match inventory
            for product_data in context['products']:
                product = db_manager.get_product_by_name(product_data.get('name', ''))
                if product:
                    price_str = f"${product.price:.2f}"
                    if price_str not in text:
                        risk_score += 0.3
        
        return min(risk_score, 1.0)
    
    def validate_factual_claims(self, claims: List[str], context: Dict[str, Any]) -> List[str]:
        """Validate factual claims made by the AI.
        
        Args:
            claims: List of claims to validate
            context: Conversation context
            
        Returns:
            List of invalid claims
        """
        invalid_claims = []
        
        for claim in claims:
            # Extract product information from claims
            product_match = re.search(r'(\w+(?:\s+\w+)*)', claim)
            if product_match:
                product_name = product_match.group(1)
                product = db_manager.get_product_by_name(product_name)
                
                if not product:
                    invalid_claims.append(claim)
                    continue
                
                # Check price claims
                price_match = re.search(r'\$(\d+(\.\d{1,2})?)', claim)
                if price_match:
                    claimed_price = float(price_match.group(1))
                    if abs(claimed_price - product.price) > 0.01:
                        invalid_claims.append(claim)
        
        return invalid_claims


# Global guardrails instances
guardrails_engine = GuardrailsEngine()
hallucination_detector = HallucinationDetector(guardrails_engine)
