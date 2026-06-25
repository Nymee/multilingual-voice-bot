"""
Session management for insurance voice bot.
Tracks call state, transcript, and collected data.
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, field, asdict

@dataclass
class InsuranceSession:
    """Represents a single call session"""
    call_sid: str
    start_time: datetime = field(default_factory=datetime.now)
    end_time: Optional[datetime] = None
    language: str = "en"
    current_state: str = "active"
    transcript: List[Dict] = field(default_factory=list)
    language_switches: List[Dict] = field(default_factory=list)
    collected_data: Dict = field(default_factory=dict)
    recommendation: Optional[Dict] = None
    # OpenAI message history — passed to GPT-4o each turn for context
    conversation_history: List[Dict] = field(default_factory=list)

    def __post_init__(self):
        self.collected_data = {
            "name": None,
            "age": None,
            "income": None,         # raw text the caller said
            "income_amount": None,  # parsed ₹ integer (extracted by LLM)
            "pre_existing": [],     # raw text
            "has_condition": None,  # bool extracted by LLM
        }
    
    def add_exchange(self, speaker: str, text: str, language: str):
        """Add a transcript entry"""
        self.transcript.append({
            "speaker": speaker,
            "text": text,
            "language": language,
            "timestamp": datetime.now().isoformat()
        })
    
    def switch_language(self, from_lang: str, to_lang: str):
        """Track language switches"""
        self.language_switches.append({
            "timestamp": datetime.now().isoformat(),
            "from": from_lang,
            "to": to_lang
        })
        self.language = to_lang
    
    def set_recommendation(self, policy: str, premium: int, coverage: int, reasons: str):
        """Set insurance recommendation"""
        self.recommendation = {
            "policy": policy,
            "premium": premium,
            "coverage": coverage,
            "reasons": reasons,
            "timestamp": datetime.now().isoformat()
        }
    
    def end_call(self):
        """Mark call as ended"""
        self.end_time = datetime.now()
    
    def to_dict(self) -> Dict:
        """Convert session to dictionary"""
        data = asdict(self)
        data["duration"] = (
            (self.end_time - self.start_time).seconds 
            if self.end_time else 0
        )
        return data


class SessionManager:
    """Manages all active call sessions"""
    
    def __init__(self, sessions_dir: str = "sessions"):
        self.sessions: Dict[str, InsuranceSession] = {}
        self.sessions_dir = sessions_dir
        os.makedirs(sessions_dir, exist_ok=True)
    
    def create_session(self, call_sid: str) -> InsuranceSession:
        """Create a new session for a call"""
        session = InsuranceSession(call_sid)
        self.sessions[call_sid] = session
        return session
    
    def get_session(self, call_sid: str) -> Optional[InsuranceSession]:
        """Get an existing session"""
        return self.sessions.get(call_sid)
    
    def end_session(self, call_sid: str):
        """End and save a session"""
        session = self.sessions.get(call_sid)
        if session:
            session.end_call()
            self.save_session(call_sid)
            del self.sessions[call_sid]
    
    def save_session(self, call_sid: str):
        """Save session to disk"""
        session = self.sessions.get(call_sid)
        if not session:
            return
        
        session.end_call()
        filepath = os.path.join(self.sessions_dir, f"{call_sid}.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(session.to_dict(), f, indent=2, default=str)
    
    async def save_all_sessions(self):
        """Save all active sessions"""
        for call_sid in list(self.sessions.keys()):
            self.save_session(call_sid)