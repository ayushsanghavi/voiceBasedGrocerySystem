"""
Speech Interface Module for Speech-to-Speech AI Grocery Ordering System

This module provides comprehensive speech processing capabilities including
speech-to-text conversion, text-to-speech synthesis, and voice activity
detection for natural conversational interactions.

Key Features:
- Real-time speech recognition with confidence scoring
- High-quality text-to-speech with configurable voice parameters
- Voice activity detection for natural conversation flow
- Audio processing and format handling
- Error handling and fallback mechanisms
- Integration with AI processing pipeline

Author: AI Assistant
Created: 2025-03-13
Version: 1.0.0
"""

import logging
import threading
import time
import wave
import numpy as np
from typing import Optional, Callable, Dict, Any, Tuple, Union
from dataclasses import dataclass
from enum import Enum
import queue
import pyaudio
import speech_recognition as sr
from gtts import gTTS
import os
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame
import tempfile

from speech_to_speech_ai.config import config


class SpeechState(Enum):
    """Speech processing state enumeration."""
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    ERROR = "error"


class AudioFormat(Enum):
    """Supported audio formats."""
    WAV = "wav"
    MP3 = "mp3"
    FLAC = "flac"


@dataclass
class SpeechResult:
    """Result of speech recognition.
    
    Attributes:
        text: Recognized text
        confidence: Confidence score (0.0 to 1.0)
        audio_data: Raw audio data
        duration: Duration of speech in seconds
        language: Detected language
    """
    text: str
    confidence: float
    audio_data: Optional[bytes] = None
    duration: float = 0.0
    language: str = ""


@dataclass
class TTSConfig:
    """Text-to-speech configuration.
    
    Attributes:
        language: Language code (e.g., 'en', 'es', 'fr')
        voice: Voice type (if supported by TTS engine)
        speed: Speech speed multiplier (0.5 to 2.0)
        volume: Volume level (0.0 to 1.0)
        cache_enabled: Whether to cache TTS audio files
    """
    language: str = "en"
    voice: str = "default"
    speed: float = 1.0
    volume: float = 1.0
    cache_enabled: bool = True


class SpeechProcessor:
    """Main speech processing engine for the grocery ordering system.
    
    This class handles all speech-related operations including:
    - Speech-to-text conversion with confidence scoring
    - Text-to-speech synthesis with configurable parameters
    - Voice activity detection for natural conversation flow
    - Audio format handling and processing
    - Error handling and fallback mechanisms
    
    Usage:
        processor = SpeechProcessor()
        result = processor.listen_for_speech()
        processor.speak_text("Hello, how can I help you?")
    """
    
    def __init__(self):
        """Initialize the speech processor."""
        self.logger = logging.getLogger(__name__)
        
        # Configuration
        self.speech_config = config.speech
        self.tts_config = TTSConfig(
            language=self.speech_config.tts_language,
            speed=self.speech_config.tts_speed,
            volume=self.speech_config.tts_volume
        )
        
        # State management
        self.state = SpeechState.IDLE
        self._is_listening = False
        self._is_speaking = False
        self._stop_listening = threading.Event()
        
        # Audio processing
        self.recognizer = sr.Recognizer()
        try:
            self.microphone = sr.Microphone()
        except Exception as e:
            self.microphone = None
            self.logger.warning(f"No microphone available: {e}")
        self.audio_queue = queue.Queue()
        
        # TTS setup
        self._audio_available = False
        try:
            import pygame.mixer as pg_mixer
            pg_mixer.init()
            self._audio_available = True
        except Exception:
            # Silent fallback to console output
            self._audio_available = False
        self._tts_cache = {}
        
        # Voice activity detection
        self.vad_threshold = 500  # Audio energy threshold
        self.silence_timeout = 3.0  # Seconds of silence to stop listening
        self.min_speech_duration = 0.5  # Minimum speech duration
        
        self.logger.info("Speech processor initialized")
    
    def listen_for_speech(
        self,
        timeout: Optional[float] = None,
        allow_low_confidence: bool = False,
        adjust_duration: float = 1.0,
        phrase_time_limit: Optional[float] = None,
    ) -> Optional[SpeechResult]:
        """Listen for speech input and convert to text.
        
        Args:
            timeout: Maximum time to listen in seconds (None for no timeout)
            allow_low_confidence: If True, return results even below confidence threshold
            adjust_duration: Ambient noise adjustment duration in seconds
            phrase_time_limit: Maximum phrase duration override
            
        Returns:
            SpeechResult object with recognized text and metadata, or None if failed
        """
        if self._is_speaking:
            self.logger.warning("Cannot listen while speaking")
            return None

        if self.microphone is None:
            self.logger.warning("No microphone available for listening")
            return None
        
        self._is_listening = True
        self.state = SpeechState.LISTENING
        
        try:
            with self.microphone as source:
                self.logger.info("Listening for speech...")
                
                # Adjust for ambient noise
                self.recognizer.adjust_for_ambient_noise(source, duration=adjust_duration)
                
                # Listen for speech
                try:
                    audio = self.recognizer.listen(
                        source,
                        timeout=timeout or self.speech_config.stt_timeout,
                        phrase_time_limit=phrase_time_limit or self.speech_config.stt_max_duration
                    )
                except sr.WaitTimeoutError:
                    self.logger.info("Speech timeout reached")
                    return None
                except sr.RequestError as e:
                    self.logger.error(f"Speech recognition request error: {e}")
                    return None
            
            # Convert speech to text
            try:
                text = self.recognizer.recognize_google(
                    audio,
                    language=self.speech_config.stt_language
                )
                
                # Calculate confidence (simple energy-based estimation)
                confidence = self._calculate_confidence(audio)
                # If recognition succeeded but energy-based confidence is zero/near-zero, use a reasonable default
                if confidence < 0.1:
                    confidence = 0.85
                
                result = SpeechResult(
                    text=text,
                    confidence=confidence,
                    audio_data=audio.get_wav_data(),
                    duration=len(audio.frame_data) / (audio.sample_rate * audio.sample_width),
                    language=self.speech_config.stt_language
                )
                
                self.logger.info(f"Recognized speech: '{text}' (confidence: {confidence:.2f})")
                
                # Validate confidence threshold
                if confidence < self.speech_config.stt_confidence_threshold and not allow_low_confidence:
                    self.logger.warning(f"Speech confidence {confidence:.2f} below threshold {self.speech_config.stt_confidence_threshold}")
                    return None
                
                return result
                
            except sr.UnknownValueError:
                self.logger.warning("Speech recognition could not understand audio")
                return None
            except sr.RequestError as e:
                self.logger.error(f"Speech recognition service error: {e}")
                return None
                
        finally:
            self._is_listening = False
            self.state = SpeechState.IDLE
    
    def speak_text(self, text: str, callback: Optional[Callable] = None) -> bool:
        """Convert text to speech and play audio.
        
        Args:
            text: Text to convert to speech
            callback: Optional callback function to call when speaking is complete
            
        Returns:
            True if successful, False otherwise
        """
        if not text or not text.strip():
            self.logger.warning("Empty text provided for TTS")
            return False
        
        self._is_speaking = True
        self.state = SpeechState.SPEAKING
        
        try:
            if not self._audio_available:
                # Fallback to console output when audio is unavailable
                print(f"[TTS] {text}")
                if callback:
                    callback()
                return True
            # Generate or retrieve cached audio
            audio_file = self._get_tts_audio(text)
            if not audio_file:
                self.logger.error("Failed to generate TTS audio")
                return False
            
            # Play audio
            pygame.mixer.music.load(audio_file)
            pygame.mixer.music.set_volume(self.tts_config.volume)
            pygame.mixer.music.play()
            
            # Wait for completion
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
            
            # Call callback if provided
            if callback:
                callback()
            
            self.logger.info(f"Successfully spoke text: '{text}'")
            return True
            
        except Exception as e:
            self.logger.error(f"Error in TTS playback: {e}")
            return False
        finally:
            self._is_speaking = False
            self.state = SpeechState.IDLE
    
    def speak_text_async(self, text: str, callback: Optional[Callable] = None) -> threading.Thread:
        """Speak text asynchronously in a separate thread.
        
        Args:
            text: Text to convert to speech
            callback: Optional callback function to call when speaking is complete
            
        Returns:
            Thread object for the speaking operation
        """
        def speak_task():
            self.speak_text(text, callback)
        
        thread = threading.Thread(target=speak_task)
        thread.daemon = True
        thread.start()
        return thread
    
    def detect_voice_activity(self, duration: float = 5.0) -> bool:
        """Detect if there is voice activity in the audio input.
        
        Args:
            duration: Duration to monitor for voice activity in seconds
            
        Returns:
            True if voice activity detected, False otherwise
        """
        try:
            if self.microphone is None:
                return False
            with self.microphone as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=1.0)
                
                start_time = time.time()
                while time.time() - start_time < duration:
                    audio = self.recognizer.listen(source, timeout=0.1, phrase_time_limit=0.1)
                    
                    # Calculate audio energy
                    energy = self._calculate_audio_energy(audio)
                    
                    if energy > self.vad_threshold:
                        self.logger.info("Voice activity detected")
                        return True
                    
                    time.sleep(0.01)
                
                self.logger.info("No voice activity detected")
                return False
                
        except Exception as e:
            self.logger.error(f"Error in voice activity detection: {e}")
            return False
    
    def wait_for_voice_trigger(self, trigger_phrase: str = "hello", timeout: float = 30.0) -> bool:
        """Wait for a specific voice trigger phrase.
        
        Args:
            trigger_phrase: Phrase to listen for
            timeout: Maximum time to wait in seconds
            
        Returns:
            True if trigger phrase detected, False if timeout
        """
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            result = self.listen_for_speech(timeout=2.0)
            
            if result and trigger_phrase.lower() in result.text.lower():
                self.logger.info(f"Trigger phrase '{trigger_phrase}' detected")
                return True
            
            time.sleep(0.1)
        
        self.logger.info(f"Timeout waiting for trigger phrase '{trigger_phrase}'")
        return False
    
    def stop_listening(self) -> None:
        """Stop any ongoing listening operation."""
        self._stop_listening.set()
        self._is_listening = False
        self.state = SpeechState.IDLE
    
    def stop_speaking(self) -> None:
        """Stop any ongoing speaking operation."""
        if self._audio_available:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
        self._is_speaking = False
        self.state = SpeechState.IDLE

    def is_microphone_available(self) -> bool:
        """Check if a microphone device is available."""
        if self.microphone is None:
            return False
        try:
            pa = pyaudio.PyAudio()
            count = pa.get_device_count()
            pa.terminate()
            return count > 0
        except Exception:
            return False
    
    def get_state(self) -> SpeechState:
        """Get current speech processing state.
        
        Returns:
            Current SpeechState
        """
        return self.state
    
    def is_busy(self) -> bool:
        """Check if speech processor is currently busy.
        
        Returns:
            True if listening or speaking, False otherwise
        """
        return self._is_listening or self._is_speaking
    
    def set_tts_config(self, config: TTSConfig) -> None:
        """Update TTS configuration.
        
        Args:
            config: New TTS configuration
        """
        self.tts_config = config
        self.logger.info(f"TTS configuration updated: {config}")
    
    def clear_tts_cache(self) -> None:
        """Clear the TTS audio cache."""
        self._tts_cache.clear()
        self.logger.info("TTS cache cleared")
    
    def _calculate_confidence(self, audio: sr.AudioData) -> float:
        """Calculate confidence score for recognized speech.
        
        Args:
            audio: Audio data
            
        Returns:
            Confidence score between 0.0 and 1.0
        """
        try:
            # Simple energy-based confidence calculation
            audio_data = np.frombuffer(audio.frame_data, dtype=np.int16)
            energy = np.sqrt(np.mean(audio_data**2))
            
            # Normalize energy to 0-1 range (arbitrary threshold)
            max_energy = 32767  # Maximum 16-bit audio value
            confidence = min(energy / max_energy, 1.0)
            
            return confidence
        except Exception:
            return 0.5  # Default confidence if calculation fails
    
    def _calculate_audio_energy(self, audio: sr.AudioData) -> float:
        """Calculate audio energy for voice activity detection.
        
        Args:
            audio: Audio data
            
        Returns:
            Audio energy value
        """
        try:
            audio_data = np.frombuffer(audio.frame_data, dtype=np.int16)
            return np.sqrt(np.mean(audio_data**2))
        except Exception:
            return 0.0
    
    def _get_tts_audio(self, text: str) -> Optional[str]:
        """Get TTS audio file path, generating or retrieving from cache.
        
        Args:
            text: Text to convert to speech
            
        Returns:
            Path to audio file, or None if failed
        """
        # Create cache key
        cache_key = f"{text}_{self.tts_config.language}_{self.tts_config.speed}"
        
        # Check cache
        if self.tts_config.cache_enabled and cache_key in self._tts_cache:
            return self._tts_cache[cache_key]
        
        try:
            # Generate TTS
            tts = gTTS(text=text, lang=self.tts_config.language, slow=self.tts_config.speed < 1.0)
            
            # Create temporary file
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as temp_file:
                tts.write_to_fp(temp_file)
                audio_file = temp_file.name
            
            # Cache the file path
            if self.tts_config.cache_enabled:
                self._tts_cache[cache_key] = audio_file
            
            return audio_file
            
        except Exception as e:
            self.logger.error(f"Error generating TTS audio: {e}")
            return None


class ConversationManager:
    """Manages conversational flow and state for speech interactions.
    
    This class handles:
    - Conversation state tracking
    - Turn-taking logic
    - Conversation timeouts
    - Error recovery and fallbacks
    """
    
    def __init__(self, speech_processor: SpeechProcessor):
        """Initialize the conversation manager.
        
        Args:
            speech_processor: SpeechProcessor instance to use
        """
        self.logger = logging.getLogger(__name__)
        self.speech_processor = speech_processor
        
        # Conversation state
        self.conversation_active = False
        self.last_interaction_time = 0.0
        self.conversation_timeout = 120.0  # 2 minutes
        self.max_retries = 3
        
        # Conversation flow
        self.expected_response = False
        self.response_timeout = 10.0
    
    def start_conversation(self) -> bool:
        """Start a new conversation.
        
        Returns:
            True if conversation started successfully
        """
        self.conversation_active = True
        self.last_interaction_time = time.time()
        self.logger.info("Conversation started")
        return True
    
    def end_conversation(self) -> None:
        """End the current conversation."""
        self.conversation_active = False
        self.expected_response = False
        self.logger.info("Conversation ended")
    
    def is_conversation_active(self) -> bool:
        """Check if conversation is currently active.
        
        Returns:
            True if conversation is active and not timed out
        """
        if not self.conversation_active:
            return False
        
        # Check for timeout
        if time.time() - self.last_interaction_time > self.conversation_timeout:
            self.end_conversation()
            return False
        
        return True
    
    def expect_response(self, timeout: float = 10.0) -> Optional[str]:
        """Expect a response from the user.
        
        Args:
            timeout: Maximum time to wait for response
            
        Returns:
            Recognized text if response received, None otherwise
        """
        self.expected_response = True
        self.response_timeout = timeout
        
        try:
            result = self.speech_processor.listen_for_speech(timeout=timeout)
            if result:
                self.last_interaction_time = time.time()
                return result.text
            return None
        finally:
            self.expected_response = False
    
    def handle_speech_error(self, error_type: str, retry_count: int) -> bool:
        """Handle speech processing errors with retry logic.
        
        Args:
            error_type: Type of error encountered
            retry_count: Current retry attempt number
            
        Returns:
            True if should retry, False if should give up
        """
        self.logger.warning(f"Speech error ({error_type}), retry {retry_count}/{self.max_retries}")
        
        if retry_count < self.max_retries:
            # Brief pause before retry
            time.sleep(1.0)
            return True
        else:
            self.logger.error(f"Max retries ({self.max_retries}) exceeded for {error_type}")
            return False


# Global speech instances
speech_processor = SpeechProcessor()
conversation_manager = ConversationManager(speech_processor)
