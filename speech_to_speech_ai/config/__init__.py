"""
Speech-to-Speech AI Grocery Ordering System Configuration Module

This module contains all configuration settings and constants for the grocery
ordering system. It provides centralized configuration management to ensure
consistent behavior across all components.

The configuration includes:
- Database connection settings
- Speech processing parameters
- Guardrails configuration
- System constants and limits
- Logging configuration

Author: AI Assistant
Created: 2025-03-13
Version: 1.0.0
"""

import os
from typing import Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum


class Environment(Enum):
    """Environment types for the application."""
    DEVELOPMENT = "development"
    TESTING = "testing"
    PRODUCTION = "production"


@dataclass
class DatabaseConfig:
    """Database configuration settings."""
    # Database connection parameters
    host: str = "localhost"
    port: int = 5432
    database: str = "grocery_orders"
    username: str = "grocery_user"
    password: str = "grocery_password"
    
    # Connection pool settings
    pool_size: int = 10
    max_overflow: int = 20
    pool_timeout: int = 30
    pool_recycle: int = 3600
    
    # SQLite fallback for development
    sqlite_path: str = "data/grocery_system.db"


@dataclass
class SpeechConfig:
    """Speech processing configuration settings."""
    # Speech-to-Text settings
    stt_language: str = "en-US"
    stt_confidence_threshold: float = 0.7
    stt_timeout: int = 30
    stt_max_duration: int = 60
    
    # Text-to-Speech settings
    tts_language: str = "en-US"
    tts_voice: str = "default"
    tts_speed: float = 1.0
    tts_volume: float = 1.0
    
    # Audio processing settings
    sample_rate: int = 16000
    audio_format: str = "wav"
    chunk_size: int = 1024


@dataclass
class GuardrailsConfig:
    """Guardrails configuration to prevent AI hallucination."""
    # Validation settings
    max_retries: int = 3
    validation_timeout: int = 10
    confidence_threshold: float = 0.8
    
    # Order validation rules
    max_order_items: int = 50
    max_item_quantity: int = 100
    min_order_value: float = 0.01
    max_order_value: float = 10000.0
    
    # Inventory validation
    check_stock_before_order: bool = True
    allow_backorder: bool = False
    stock_check_timeout: int = 5


@dataclass
class SystemConfig:
    """System-wide configuration settings."""
    # Application settings
    app_name: str = "Speech-to-Speech Grocery Ordering"
    version: str = "1.0.0"
    debug: bool = True
    
    # Logging configuration
    log_level: str = "INFO"
    log_file: str = "logs/grocery_system.log"
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    # Security settings
    session_timeout: int = 1800  # 30 minutes
    max_concurrent_sessions: int = 10
    encryption_key: Optional[str] = None


class ConfigManager:
    """Centralized configuration manager for the grocery ordering system.
    
    This class provides a singleton pattern for managing all configuration
    settings across the application. It supports environment-based configuration
    and provides validation for all settings.
    
    Usage:
        config = ConfigManager.get_instance()
        db_config = config.database
        speech_config = config.speech
    """
    
    _instance: Optional['ConfigManager'] = None
    _initialized: bool = False
    
    def __new__(cls) -> 'ConfigManager':
        """Create a new instance or return existing singleton."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self) -> None:
        """Initialize the configuration manager."""
        if ConfigManager._initialized:
            return
        
        self.environment = self._detect_environment()
        self.database = DatabaseConfig()
        self.speech = SpeechConfig()
        self.guardrails = GuardrailsConfig()
        self.system = SystemConfig()
        
        self._load_environment_variables()
        self._validate_config()
        
        ConfigManager._initialized = True
    
    @classmethod
    def get_instance(cls) -> 'ConfigManager':
        """Get the singleton instance of ConfigManager.
        
        Returns:
            ConfigManager: The singleton configuration manager instance
        """
        if cls._instance is None:
            cls._instance = ConfigManager()
        return cls._instance
    
    def _detect_environment(self) -> Environment:
        """Detect the current environment from environment variables.
        
        Returns:
            Environment: The detected environment type
        """
        env_str = os.getenv("GROCERY_ENV", "development").lower()
        try:
            return Environment(env_str)
        except ValueError:
            return Environment.DEVELOPMENT
    
    def _load_environment_variables(self) -> None:
        """Load configuration from environment variables."""
        # Database configuration
        self.database.host = os.getenv("DB_HOST", self.database.host)
        self.database.port = int(os.getenv("DB_PORT", str(self.database.port)))
        self.database.database = os.getenv("DB_NAME", self.database.database)
        self.database.username = os.getenv("DB_USER", self.database.username)
        self.database.password = os.getenv("DB_PASSWORD", self.database.password)
        
        # Speech configuration
        self.speech.stt_language = os.getenv("STT_LANGUAGE", self.speech.stt_language)
        self.speech.tts_language = os.getenv("TTS_LANGUAGE", self.speech.tts_language)
        
        # System configuration
        self.system.debug = os.getenv("DEBUG", str(self.system.debug)).lower() == "true"
        self.system.log_level = os.getenv("LOG_LEVEL", self.system.log_level)
    
    def _validate_config(self) -> None:
        """Validate all configuration settings.
        
        Raises:
            ValueError: If any configuration setting is invalid
        """
        # Validate speech confidence threshold
        if not 0.0 <= self.speech.stt_confidence_threshold <= 1.0:
            raise ValueError("STT confidence threshold must be between 0.0 and 1.0")
        
        # Validate guardrails confidence threshold
        if not 0.0 <= self.guardrails.confidence_threshold <= 1.0:
            raise ValueError("Guardrails confidence threshold must be between 0.0 and 1.0")
        
        # Validate order limits
        if self.guardrails.max_order_items <= 0:
            raise ValueError("Max order items must be positive")
        
        if self.guardrails.max_item_quantity <= 0:
            raise ValueError("Max item quantity must be positive")
        
        # Create necessary directories
        os.makedirs("data", exist_ok=True)
        os.makedirs("logs", exist_ok=True)
    
    def get_database_url(self) -> str:
        """Get the database URL for connection.
        
        Returns:
            str: The database connection URL
        """
        if self.environment == Environment.DEVELOPMENT:
            return f"sqlite:///{self.database.sqlite_path}"
        else:
            return (f"postgresql://{self.database.username}:{self.database.password}"
                   f"@{self.database.host}:{self.database.port}/{self.database.database}")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary format.
        
        Returns:
            Dict[str, Any]: Configuration as a dictionary
        """
        return {
            "environment": self.environment.value,
            "database": {
                "host": self.database.host,
                "port": self.database.port,
                "database": self.database.database,
                "username": self.database.username,
                "password": "****",  # Never expose password
                "sqlite_path": self.database.sqlite_path
            },
            "speech": {
                "stt_language": self.speech.stt_language,
                "tts_language": self.speech.tts_language,
                "confidence_threshold": self.speech.stt_confidence_threshold
            },
            "guardrails": {
                "max_retries": self.guardrails.max_retries,
                "confidence_threshold": self.guardrails.confidence_threshold,
                "max_order_items": self.guardrails.max_order_items
            },
            "system": {
                "app_name": self.system.app_name,
                "version": self.system.version,
                "debug": self.system.debug,
                "log_level": self.system.log_level
            }
        }


# Global configuration instance
config = ConfigManager.get_instance()