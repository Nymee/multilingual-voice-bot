"""
Configuration management for the insurance voice bot.
Loads environment variables and provides config objects.
"""

import os
from typing import Optional
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class TwilioConfig:
    """Twilio configuration"""
    account_sid: str = field(default_factory=lambda: os.getenv("TWILIO_ACCOUNT_SID", ""))
    auth_token: str = field(default_factory=lambda: os.getenv("TWILIO_AUTH_TOKEN", ""))
    phone_number: str = field(default_factory=lambda: os.getenv("TWILIO_PHONE_NUMBER", ""))
    
    def validate(self) -> bool:
        """Check if all required configs are present"""
        return all([self.account_sid, self.auth_token, self.phone_number])


@dataclass
class DeepgramConfig:
    """Deepgram STT configuration"""
    api_key: str = field(default_factory=lambda: os.getenv("DEEPGRAM_API_KEY", ""))
    model: str = field(default_factory=lambda: os.getenv("DEEPGRAM_MODEL", "nova-2"))
    languages: list = field(default_factory=lambda: ["en", "hi", "mr", "ta", "kn"])
    punctuate: bool = True
    numerals: bool = True
    keywords: list = field(default_factory=lambda: [
        "insurance", "premium", "coverage", "policy", "claim",
        "deductible", "network", "hospital", "diabetes",
        "hypertension", "maternity", "critical"
    ])
    
    def validate(self) -> bool:
        return bool(self.api_key)


@dataclass
class GeminiConfig:
    """Google Gemini configuration"""
    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    model: str = "gemini-2.0-flash"

    def validate(self) -> bool:
        return bool(self.api_key)


@dataclass
class ElevenLabsConfig:
    """ElevenLabs TTS configuration"""
    api_key: str = field(default_factory=lambda: os.getenv("ELEVENLABS_API_KEY", ""))
    model: str = "eleven_multilingual_v2"
    # Default voice (Rachel). Override per-language via ELEVENLABS_VOICE_<LANG> env vars.
    default_voice_id: str = field(
        default_factory=lambda: os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")
    )

    def validate(self) -> bool:
        return bool(self.api_key)


@dataclass
class ServerConfig:
    """Server configuration"""
    host: str = field(default_factory=lambda: os.getenv("HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", 8000)))
    debug: bool = field(default_factory=lambda: os.getenv("DEBUG", "false").lower() == "true")
    public_url: Optional[str] = field(default_factory=lambda: os.getenv("PUBLIC_URL", None))
    
    def get_websocket_url(self) -> str:
        """Get the public WebSocket URL"""
        if self.public_url:
            ws_url = self.public_url.replace("https://", "wss://").replace("http://", "ws://")
            return f"{ws_url}/media_stream"
        return None


@dataclass
class SessionConfig:
    """Session configuration"""
    sessions_dir: str = field(default_factory=lambda: os.getenv("SESSIONS_DIR", "sessions"))
    max_sessions: int = field(default_factory=lambda: int(os.getenv("MAX_SESSIONS", 1000)))
    session_timeout: int = field(default_factory=lambda: int(os.getenv("SESSION_TIMEOUT", 3600)))


@dataclass
class AppConfig:
    """Main application configuration"""
    twilio: TwilioConfig = field(default_factory=TwilioConfig)
    deepgram: DeepgramConfig = field(default_factory=DeepgramConfig)
    gemini: GeminiConfig = field(default_factory=GeminiConfig)
    elevenlabs: ElevenLabsConfig = field(default_factory=ElevenLabsConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    session: SessionConfig = field(default_factory=SessionConfig)

    def validate(self) -> bool:
        valid = True
        if not self.twilio.validate():
            print("❌ Twilio configuration missing")
            valid = False
        if not self.deepgram.validate():
            print("❌ Deepgram API key missing")
            valid = False
        if not self.gemini.validate():
            print("❌ Gemini API key missing")
            valid = False
        if not self.elevenlabs.validate():
            print("❌ ElevenLabs API key missing")
            valid = False
        return valid

    def print_config(self):
        sid = self.twilio.account_sid
        print("\n" + "="*50)
        print("📋 CONFIGURATION SUMMARY")
        print("="*50)
        print(f"Twilio Account SID: {sid[:10]}..." if sid else "Twilio Account SID: (not set)")
        print(f"Twilio Phone: {self.twilio.phone_number}")
        print(f"Deepgram Model: {self.deepgram.model}")
        print(f"Deepgram Languages: {', '.join(self.deepgram.languages)}")
        print(f"ElevenLabs Model: {self.elevenlabs.model}")
        print(f"Server: {self.server.host}:{self.server.port}")
        print(f"Debug: {self.server.debug}")
        print(f"Public URL: {self.server.public_url or 'Not set'}")
        print(f"Sessions Directory: {self.session.sessions_dir}")
        print("="*50 + "\n")


def get_config() -> AppConfig:
    """Get the application configuration"""
    return AppConfig()


# Singleton config instance
config = get_config()