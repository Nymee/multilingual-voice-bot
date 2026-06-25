"""
Google Gemini conversation layer using the current google-genai SDK.

Uses gemini-2.0-flash for:
  - Multi-turn insurance conversation in 5 languages
  - Structured entity extraction via response_schema → response.parsed
  - Signals when all data is collected (ready_to_recommend)
  - Generates a warm spoken recommendation explanation
"""

from typing import Optional, List, Dict
from pydantic import BaseModel
from google import genai
from google.genai import types


LANGUAGE_NAMES: Dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "mr": "Marathi",
    "ta": "Tamil",
    "kn": "Kannada",
}

_MODEL = "gemini-2.0-flash"


class ExtractedData(BaseModel):
    """Entities found in the current user utterance."""
    name: Optional[str] = None
    age: Optional[int] = None            # numeric, 1–120
    income_amount: Optional[int] = None  # annual income in ₹ (0 is valid)
    has_condition: Optional[bool] = None # True/False once user answers


class TurnResponse(BaseModel):
    """Structured response for one conversation turn."""
    reply: str               # what the bot says next, in the caller's language
    extracted: ExtractedData
    ready_to_recommend: bool  # True once name+age+income+has_condition all known


def _to_genai_contents(history: List[Dict]) -> List[Dict]:
    """Convert OpenAI-style history (role: assistant) to Gemini format (role: model)."""
    result = []
    for msg in history:
        role = "model" if msg["role"] == "assistant" else "user"
        result.append({"role": role, "parts": [{"text": msg["content"]}]})
    return result


class LLMService:
    """Wraps Gemini 2.0 Flash for insurance conversation management."""

    def __init__(self, api_key: str):
        self._api_key = api_key
        self._client: Optional[genai.Client] = None

    @property
    def client(self) -> Optional[genai.Client]:
        """Lazy-init so tests that mock methods never need a real key."""
        if self._client is None and self._api_key:
            self._client = genai.Client(api_key=self._api_key)
        return self._client

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def process_turn(
        self,
        user_message: str,
        language: str,
        history: List[Dict],
        collected: Dict,
    ) -> Optional[TurnResponse]:
        """
        Run one conversation turn.
        Returns a TurnResponse (reply + extracted entities + ready flag).
        Returns None on error so the caller can use a spoken fallback.
        """
        if not self.client:
            return None

        contents = _to_genai_contents(history) + [
            {"role": "user", "parts": [{"text": user_message}]}
        ]
        config = types.GenerateContentConfig(
            system_instruction=self._collection_prompt(language, collected),
            response_mime_type="application/json",
            response_schema=TurnResponse,
            temperature=0.4,
        )
        try:
            response = await self.client.aio.models.generate_content(
                model=_MODEL,
                contents=contents,
                config=config,
            )
            # response.parsed returns a validated TurnResponse instance directly
            return response.parsed
        except Exception as e:
            print(f"Gemini process_turn error: {e}")
            return None

    async def explain_recommendation(
        self,
        language: str,
        name: str,
        policy: str,
        premium: int,
        coverage: int,
        reason: str,
        history: List[Dict],
    ) -> Optional[str]:
        """
        Generate a natural spoken recommendation explanation in the caller's language.
        Called after the deterministic policy selection logic has run.
        """
        if not self.client:
            return None

        lang_name = LANGUAGE_NAMES.get(language, "English")
        system = (
            f"You are a friendly health insurance advisor. "
            f"Respond ONLY in {lang_name}. "
            f"In 2–3 warm sentences suitable for a phone call, tell {name} that you "
            f"recommend the '{policy}' plan. "
            f"State the annual premium (₹{premium:,}) and coverage (₹{coverage:,}). "
            f"Briefly explain why: {reason}. "
            f"End with a sincere thank-you for calling. "
            f"Return plain text only — no JSON, no markdown."
        )
        contents = _to_genai_contents(history) + [
            {"role": "user", "parts": [{"text": "Please give me my insurance recommendation now."}]}
        ]
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.5,
            max_output_tokens=220,
        )
        try:
            response = await self.client.aio.models.generate_content(
                model=_MODEL,
                contents=contents,
                config=config,
            )
            return response.text.strip()
        except Exception as e:
            print(f"Gemini explain_recommendation error: {e}")
            return None

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _collection_prompt(self, language: str, collected: Dict) -> str:
        lang_name = LANGUAGE_NAMES.get(language, "English")

        have: List[str] = []
        if collected.get("name"):
            have.append(f"name: {collected['name']}")
        if collected.get("age") is not None:
            have.append(f"age: {collected['age']}")
        if collected.get("income_amount") is not None:
            have.append(f"income: ₹{collected['income_amount']:,}")
        if collected.get("has_condition") is not None:
            have.append(f"pre-existing condition: {collected['has_condition']}")
        summary = ", ".join(have) if have else "nothing collected yet"

        return f"""You are a friendly health insurance advisor at an Indian insurance company.
Have a warm, natural phone conversation to collect the caller's details.

LANGUAGE RULE: Respond ONLY in {lang_name}.
If the caller speaks a different language, switch to it immediately in your next reply.

COLLECT in this order — one question at a time:
1. Full name
2. Age (whole number 1–120; if unclear, ask again politely)
3. Annual income in rupees
   — Understand: "5 lakh"=500000, "1 crore"=10000000, "पाँच लाख"=500000,
     "ஐந்து லட்சம்"=500000, "ಐದು ಲಕ್ಷ"=500000.
   — Store the rupee integer in income_amount.
4. Pre-existing medical conditions (diabetes, hypertension, heart disease, etc.)
   — A yes/no answer is enough; set has_condition to true or false.

Already collected: {summary}

When all four items are known, set ready_to_recommend=true and say a short
warm transition such as "Let me find the best plan for you."

Rules:
- Never guess or invent missing information.
- Keep replies short — this is a phone call.
- Do not repeat questions for data already collected."""
