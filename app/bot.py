"""
Insurance bot — audio pipeline and conversation orchestration.

Pipeline per turn:
  μ-law audio (Twilio)
    → Deepgram Nova-2 REST  (STT + language detection)
    → LLMService / GPT-4o   (conversation, entity extraction, ready signal)
    → deterministic _recommend() when LLMService signals ready
    → LLMService.explain_recommendation() for the final spoken explanation
    → ElevenLabs eleven_multilingual_v2  (TTS, output_format=ulaw_8000)
  → μ-law audio (Twilio)
"""

import os
import base64
from typing import Optional, Tuple, Dict
import httpx

from app.llm import LLMService, ExtractedData
from app.session import SessionManager, InsuranceSession


# Deepgram language-code → internal code
_LANG_MAP = {
    "en": "en", "english": "en",
    "hi": "hi", "hindi": "hi",
    "mr": "mr", "marathi": "mr",
    "ta": "ta", "tamil": "ta",
    "kn": "kn", "kannada": "kn",
}

# ElevenLabs voice IDs per language (all use eleven_multilingual_v2)
_DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # Rachel
_VOICE_IDS = {
    lang: os.getenv(f"ELEVENLABS_VOICE_{lang.upper()}", _DEFAULT_VOICE_ID)
    for lang in ("en", "hi", "mr", "ta", "kn")
}

# Spoken fallback when the LLM is unavailable
_FALLBACKS = {
    "en": "Sorry, I didn't catch that. Could you please repeat?",
    "hi": "माफ़ करें, मैं समझ नहीं पाया। क्या आप दोबारा कह सकते हैं?",
    "mr": "माफ करा, मला ऐकू आलं नाही. कृपया पुन्हा सांगाल का?",
    "ta": "மன்னிக்கவும், எனக்கு புரியவில்லை. மீண்டும் சொல்ல முடியுமா?",
    "kn": "ಕ್ಷಮಿಸಿ, ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳುತ್ತೀರಾ?",
}


_CHUNKS_PER_BATCH = 75   # 75 × 20 ms = 1.5 s of audio before we send to Deepgram


class InsuranceBot:
    """Orchestrates STT → LLM → recommendation → TTS for each call."""

    def __init__(self, session_manager: SessionManager):
        self.session_manager = session_manager
        self.deepgram_api_key = os.getenv("DEEPGRAM_API_KEY", "")
        self.elevenlabs_api_key = os.getenv("ELEVENLABS_API_KEY", "")
        self.llm = LLMService(api_key=os.getenv("GEMINI_API_KEY", ""))
        # Per-call audio buffers so we accumulate enough audio before STT
        self._audio_buffers: Dict[str, bytearray] = {}
        self._chunk_counts: Dict[str, int] = {}

    # ------------------------------------------------------------------
    # STT — Deepgram Nova-2 REST
    # ------------------------------------------------------------------

    async def transcribe_audio(self, mulaw_bytes: bytes) -> Tuple[Optional[str], str]:
        """Return (transcript, detected_language_code)."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.deepgram.com/v1/listen",
                    headers={
                        "Authorization": f"Token {self.deepgram_api_key}",
                        "Content-Type": "audio/x-mulaw;rate=8000",
                    },
                    params={
                        "model": "nova-2",
                        "detect_language": "true",
                        "punctuate": "true",
                        "numerals": "true",
                        "language": "multi",
                    },
                    content=mulaw_bytes,
                )
                resp.raise_for_status()
                data = resp.json()
                channel = data["results"]["channels"][0]
                transcript = channel["alternatives"][0]["transcript"].strip()
                raw_lang = channel.get("detected_language", "en")
                lang = _LANG_MAP.get(raw_lang.lower(), "en")
                return transcript or None, lang
        except Exception as e:
            print(f"STT error: {e}")
            return None, "en"

    # ------------------------------------------------------------------
    # TTS — ElevenLabs eleven_multilingual_v2 → μ-law 8 kHz
    # ------------------------------------------------------------------

    async def synthesize_speech(self, text: str, language: str) -> Optional[bytes]:
        """Return μ-law audio bytes (8 kHz) ready to stream back to Twilio."""
        voice_id = _VOICE_IDS.get(language, _DEFAULT_VOICE_ID)
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                    headers={
                        "xi-api-key": self.elevenlabs_api_key,
                        "Content-Type": "application/json",
                    },
                    params={"output_format": "ulaw_8000"},
                    json={
                        "text": text,
                        "model_id": "eleven_multilingual_v2",
                        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
                    },
                )
                resp.raise_for_status()
                return resp.content  # raw μ-law at 8 kHz
        except Exception as e:
            print(f"TTS error: {e}")
            return None

    # ------------------------------------------------------------------
    # Call lifecycle
    # ------------------------------------------------------------------

    async def handle_call_start(self, call_sid: str) -> Optional[bytes]:
        """Send the opening greeting and return μ-law audio."""
        session = self.session_manager.get_session(call_sid)
        if not session:
            return None
        session.current_state = "active"
        welcome = (
            "Welcome to Health Insurance! "
            "I'll help you find the best plan for your needs. "
            "Could I start with your name please?"
        )
        session.add_exchange("bot", welcome, "en")
        # Seed the conversation history so the LLM has context from turn 1
        session.conversation_history.append({"role": "assistant", "content": welcome})
        return await self.synthesize_speech(welcome, "en")

    async def handle_call_end(self, call_sid: str):
        """Persist session on call end."""
        session = self.session_manager.get_session(call_sid)
        if session:
            self.session_manager.save_session(call_sid)
            print(f"Session saved: {call_sid}")
        self._audio_buffers.pop(call_sid, None)
        self._chunk_counts.pop(call_sid, None)

    async def process_audio(self, call_sid: str, audio_payload: str) -> Optional[bytes]:
        """Full pipeline: buffer → STT → LLM → TTS → return μ-law bytes."""
        session = self.session_manager.get_session(call_sid)
        if not session:
            return None

        # Accumulate chunks; only send to Deepgram every _CHUNKS_PER_BATCH chunks
        mulaw_bytes = base64.b64decode(audio_payload)
        self._audio_buffers.setdefault(call_sid, bytearray()).extend(mulaw_bytes)
        self._chunk_counts[call_sid] = self._chunk_counts.get(call_sid, 0) + 1
        if self._chunk_counts[call_sid] < _CHUNKS_PER_BATCH:
            return None

        buffered = bytes(self._audio_buffers[call_sid])
        self._audio_buffers[call_sid].clear()
        self._chunk_counts[call_sid] = 0

        transcript, detected_lang = await self.transcribe_audio(buffered)
        if not transcript:
            return None

        # Auto language switch — no user action required
        if detected_lang != session.language:
            session.switch_language(session.language, detected_lang)
            print(f"🔄 Language switched to: {detected_lang}")

        session.add_exchange("user", transcript, session.language)

        reply = await self.ask_llm(transcript, session)
        if not reply:
            return None

        session.add_exchange("bot", reply, session.language)
        return await self.synthesize_speech(reply, session.language)

    # ------------------------------------------------------------------
    # LLM conversation turn
    # ------------------------------------------------------------------

    async def ask_llm(self, user_message: str, session: InsuranceSession) -> str:
        """
        Send one user utterance through GPT-4o.
        Updates collected_data and conversation_history in place.
        When the LLM signals ready_to_recommend, runs the deterministic
        recommendation logic and generates a natural explanation.
        """
        if session.current_state == "end":
            return _FALLBACKS.get(session.language, _FALLBACKS["en"])

        turn = await self.llm.process_turn(
            user_message=user_message,
            language=session.language,
            history=session.conversation_history,
            collected=session.collected_data,
        )

        if not turn:
            # LLM unavailable — give a graceful fallback
            return _FALLBACKS.get(session.language, _FALLBACKS["en"])

        # Merge any newly extracted entities into the session
        self._merge_extracted(turn.extracted, session)

        # Always record the raw user message and the LLM reply in history
        session.conversation_history.append({"role": "user", "content": user_message})

        # Check whether all required fields are genuinely present
        ready = (
            turn.ready_to_recommend
            and session.collected_data.get("name") is not None
            and session.collected_data.get("age") is not None
            and session.collected_data.get("income_amount") is not None
            and session.collected_data.get("has_condition") is not None
        )

        if ready:
            session.current_state = "end"
            rec = self._recommend(session)
            explanation = await self.llm.explain_recommendation(
                language=session.language,
                name=session.collected_data.get("name", ""),
                policy=rec["policy"],
                premium=rec["premium"],
                coverage=rec["coverage"],
                reason=rec["reason"],
                history=session.conversation_history,
            )
            reply = explanation or turn.reply
            session.conversation_history.append({"role": "assistant", "content": reply})
            return reply

        session.conversation_history.append({"role": "assistant", "content": turn.reply})
        return turn.reply

    # ------------------------------------------------------------------
    # Deterministic recommendation logic
    # ------------------------------------------------------------------

    def _recommend(self, session: InsuranceSession) -> Dict:
        """
        Select a policy tier based on age, income, and health conditions.
        Returns a dict and also persists the recommendation on the session.

        Tiers:
          Gold     — age > 50  OR  pre-existing condition  OR  income > ₹10 L
          Standard — age 31–50 OR  income ₹3–10 L
          Basic    — age ≤ 30  AND income ≤ ₹3 L AND no conditions
        """
        age = session.collected_data.get("age", 0)
        income = session.collected_data.get("income_amount", 0)
        has_condition = session.collected_data.get("has_condition", False)

        high_income = income > 1_000_000
        mid_income = 300_000 < income <= 1_000_000

        if age > 50 or has_condition or high_income:
            policy, premium, coverage = "Health Plus Gold", 35_000, 10_000_000
            if has_condition:
                reason = "comprehensive cover including a pre-existing disease rider"
            elif high_income:
                reason = "premium coverage that matches your income bracket"
            else:
                reason = "wide coverage suited for senior citizens"
        elif age > 30 or mid_income:
            policy, premium, coverage = "Health Standard", 25_000, 7_500_000
            reason = "best value for mid-age and mid-income individuals"
        else:
            policy, premium, coverage = "Health Basic", 15_000, 5_000_000
            reason = "affordable cover for young, healthy individuals"

        session.set_recommendation(policy, premium, coverage, reason)
        return {"policy": policy, "premium": premium, "coverage": coverage, "reason": reason}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _merge_extracted(self, extracted: ExtractedData, session: InsuranceSession):
        """Merge LLM-extracted entities into collected_data without overwriting."""
        cd = session.collected_data
        if extracted.name and cd.get("name") is None:
            cd["name"] = extracted.name
        if extracted.age is not None and cd.get("age") is None:
            if 1 <= extracted.age <= 120:
                cd["age"] = extracted.age
        if extracted.income_amount is not None and cd.get("income_amount") is None:
            cd["income_amount"] = extracted.income_amount
        if extracted.has_condition is not None and cd.get("has_condition") is None:
            cd["has_condition"] = extracted.has_condition
