# voiceBasedGrocerySystem - MVP

A minimal viable product for a voice-activated grocery ordering system with strong guardrails against AI hallucination.

## 🎯 Core Features

- **Voice-Activated Ordering**: Speak your grocery list naturally
- **Real-Time Inventory Validation**: Ensures all items are in stock before confirming
- **Strong Guardrails**: Prevents AI hallucination with strict validation rules
- **Accurate Order Processing**: Validates prices, quantities, and product availability
- **Natural Conversation Flow**: Handles multi-turn ordering conversations

## 🏗️ System Architecture

```
speech_to_speech_ai/
├── config/           # Configuration management
├── database/         # Database models and operations  
├── inventory/        # Inventory management and validation
├── speech_interface/ # Speech processing and conversation management
├── guardrails/       # AI hallucination prevention
├── order_processing/ # Order lifecycle management
├── main.py          # MVP system orchestrator
└── tests/           # Test modules
```

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

**Note**: You may need additional system dependencies:
- **macOS**: `brew install portaudio`
- **Linux**: `sudo apt-get install portaudio19-dev python3-pyaudio`
- **Windows**: Usually works out of the box

### 2. Run the System

```bash
python3 -m speech_to_speech_ai.main
```

### 3. Start Ordering

1. Type "hello" (or press Enter) to activate the system
2. Speak your order: "I want 3 apples and 2 bananas"
3. When asked, say "yes" to place the order
4. Receive an order confirmation with order ID
5. Say "quit" or "end" to exit when prompted

## 🧪 Testing

Run the test suite to validate all components:

```bash
python3 test_mvp.py
```

This tests:
- Database setup and sample data
- Inventory management operations
- Guardrails validation
- Cart management
- Order processing
- System integration

## 📋 Supported Products

The system comes pre-loaded with 10 grocery items:

**Fruits**: Organic Apples, Bananas  
**Dairy**: Milk, Eggs  
**Bakery**: Bread  
**Meat**: Chicken Breast  
**Pantry**: Rice, Pasta  
**Vegetables**: Tomatoes, Carrots

## 🛡️ Guardrails Against Hallucination

The system implements multiple layers of validation:

1. **Product Validation**: All products must exist in inventory
2. **Stock Validation**: Quantities must be available in stock
3. **Price Validation**: Prices must match current inventory prices
4. **Confidence Thresholds**: Speech recognition must meet confidence requirements
5. **Order Validation**: Mathematical accuracy in calculations
6. **Fallback Responses**: Graceful handling of uncertain responses

## 🎙️ Speech Commands

### Activation
- Type "hello" (or press Enter) - Start the system

### Ordering
- "I want 3 apples" - Add 3 apples to cart
- "Give me 2 bananas and 1 milk" - Add multiple items
- "I need 5 eggs" - Add 5 eggs

### Confirmation
- "yes" - Place order now
- "no" - Do not place order
- "quit"/"end"/"exit" - End the session when prompted

## 🔧 Configuration

Edit `speech_to_speech_ai/config/__init__.py` to customize:

- Speech recognition settings (languages, confidence thresholds)
- Database connections (SQLite for dev, PostgreSQL for production)
- Order limits (max quantities, order values)
- Guardrails settings (validation rules, confidence thresholds)

## 📊 Sample Database Schema

The system uses SQLite with these main tables:

- **products**: Product catalog with prices and stock
- **orders**: Customer orders with status tracking
- **order_items**: Individual items within orders
- **inventory_transactions**: Stock movement audit trail

## 🧪 Development

### Adding New Products

```python
# In database/__init__.py, add to _seed_initial_data()
products_data.append(("New Product", "Category", 2.99, 50, "Description", "unit", "SKU-001"))
```

### Extending Speech Recognition

The current MVP uses keyword-based parsing. For enhanced NLP:

```python
# Consider adding spaCy or similar NLP libraries
# for more sophisticated intent recognition
```

### Adding New Guardrails

```python
# In guardrails/__init__.py, add to _initialize_rules()
ValidationRule(
    name="new_rule",
    description="New validation rule",
    level=ValidationLevel.STRICT,
    enabled=True,
    error_message="Custom error message"
)
```

## 🐛 Troubleshooting

### Common Issues

1. **Microphone not detected**
   - Check microphone permissions
   - Ensure microphone is connected and working
   - Try different microphone in system settings

2. **Speech recognition fails**
   - Speak clearly and at moderate pace
   - Reduce background noise
   - Check internet connection (Google API required)

3. **TTS not working**
   - If audio output is unavailable, the app will print `[TTS] ...` to the console instead of playing audio
   - Ensure pygame is properly installed if you want audio playback

4. **Database errors**
   - Check file permissions in project directory
   - Ensure `data/` directory exists
   - Delete `data/grocery_system.db` to reset database

### Debug Mode

Enable debug logging in config:

```python
config.system.debug = True
config.system.log_level = "DEBUG"
```

## 📈 Performance Notes

- **Response Time**: System aims for <3 second response times
- **Speech Recognition**: Uses Google Cloud Speech API (requires internet)
- **Database**: SQLite for development, PostgreSQL recommended for production
- **Memory Usage**: ~50MB typical usage

## 🔮 Future Enhancements

- Web interface for order management
- Mobile app integration
- Advanced NLP for complex order parsing
- Integration with real grocery inventory systems
- Multi-language support
- Voice profile recognition for different customers

## 📄 License

This project is created for educational and demonstration purposes.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Submit a pull request

## 📞 Support

For issues and questions:
- Check the troubleshooting section above
- Review test output for diagnostic information
- Ensure all dependencies are properly installed
