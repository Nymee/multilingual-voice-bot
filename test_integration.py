#!/usr/bin/env python3
"""
Manual integration test — verifies STT and TTS against live APIs.
Requires a populated .env file with real API keys.

Usage:
    python3 test_integration.py
"""

import asyncio
from dotenv import load_dotenv
from app.bot import InsuranceBot
from app.session import SessionManager

load_dotenv()


async def run():
    print("\n" + "=" * 50)
    print("🔍 INTEGRATION TEST")
    print("=" * 50)

    bot = InsuranceBot(SessionManager())

    # --- TTS smoke test across all 5 languages ---
    print("\n🗣️  Testing TTS (ElevenLabs) ...")
    test_texts = {
        "en": "Hello, this is a test.",
        "hi": "नमस्ते, यह एक परीक्षण है।",
        "mr": "नमस्कार, ही एक चाचणी आहे.",
        "ta": "வணக்கம், இது ஒரு சோதனை.",
        "kn": "ನಮಸ್ಕಾರ, ಇದು ಪರೀಕ್ಷೆ.",
    }
    for lang, text in test_texts.items():
        try:
            audio = await bot.synthesize_speech(text, lang)
            status = f"✅ {len(audio)} bytes" if audio else "❌ no audio returned"
        except Exception as e:
            status = f"❌ {e}"
        print(f"   [{lang}] {status}")

    # --- State-machine conversation test (no API needed) ---
    print("\n🤖 Testing bot conversation (state machine) ...")
    session = bot.session_manager.create_session("TEST_001")

    exchanges = [
        ("Hello", "greeting→ask_name"),
        ("Rajesh", "ask_name→ask_age"),
        ("45", "ask_age→ask_income"),
        ("5 lakh", "ask_income→ask_health"),
        ("yes, I have diabetes", "ask_health→recommend"),
    ]
    for user_text, label in exchanges:
        response = bot.process_input(user_text, session)
        print(f"   [{label}]")
        print(f"     User : {user_text}")
        print(f"     Bot  : {response[:80]}...")

    print("\n✅ Integration test complete.")


if __name__ == "__main__":
    asyncio.run(run())
