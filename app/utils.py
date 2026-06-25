"""
Utility functions for the insurance voice bot.
"""

import base64
import json
import os
from datetime import datetime
from typing import Optional, Dict, Any
import audioop


def decode_mulaw(base64_payload: str) -> bytes:
    """
    Decode base64 μ-law audio to PCM.
    
    Args:
        base64_payload: Base64 encoded μ-law audio
        
    Returns:
        PCM audio bytes (16-bit, 8kHz)
    """
    mulaw_bytes = base64.b64decode(base64_payload)
    pcm_audio = audioop.ulaw2lin(mulaw_bytes, 2)
    return pcm_audio


def encode_mulaw(pcm_audio: bytes) -> str:
    """
    Encode PCM audio to base64 μ-law.
    
    Args:
        pcm_audio: PCM audio bytes (16-bit, 8kHz)
        
    Returns:
        Base64 encoded μ-law audio
    """
    mulaw_bytes = audioop.lin2ulaw(pcm_audio, 2)
    return base64.b64encode(mulaw_bytes).decode('utf-8')


def create_twilio_media_message(payload: str, track: str = "outbound") -> Dict:
    """
    Create a media message for Twilio WebSocket.
    
    Args:
        payload: Base64 encoded audio
        track: "inbound" or "outbound"
        
    Returns:
        Dict formatted for Twilio WebSocket
    """
    return {
        "event": "media",
        "media": {
            "payload": payload,
            "track": track
        }
    }


def format_duration(seconds: int) -> str:
    """Format duration in seconds to MM:SS"""
    minutes = seconds // 60
    remaining_seconds = seconds % 60
    return f"{minutes:02d}:{remaining_seconds:02d}"


def sanitize_text(text: str) -> str:
    """Sanitize text for logging"""
    return text.replace('\n', ' ').replace('\r', ' ').strip()


def load_json_file(filepath: str) -> Optional[Dict]:
    """Load JSON file safely"""
    try:
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return None


def save_json_file(filepath: str, data: Dict):
    """Save JSON file safely"""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, default=str)


def get_timestamp() -> str:
    """Get current timestamp as ISO string"""
    return datetime.now().isoformat()


def is_valid_language(lang: str) -> bool:
    """Check if language is supported"""
    supported = ["en", "hi", "mr", "ta", "kn"]
    return lang in supported


def get_language_name(lang: str) -> str:
    """Get full language name from code"""
    names = {
        "en": "English",
        "hi": "Hindi",
        "mr": "Marathi",
        "ta": "Tamil",
        "kn": "Kannada"
    }
    return names.get(lang, "Unknown")