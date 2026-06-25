# Multilingual Insurance Voice Bot

A production-ready voice bot for **health insurance** that handles incoming phone calls via Twilio, automatically detects the caller's language, collects their details, and recommends the best policy — all in the caller's own language.

**Supported languages:** English · Hindi · Marathi · Tamil · Kannada

---

## How it works

```
Caller dials Twilio number
        │
        ▼
  POST /incoming_call          ← FastAPI returns TwiML
        │
        ▼
  WebSocket /media_stream      ← bi-directional μ-law audio
        │
   ┌────┴─────────────────────────────────────┐
   │                                          │
   ▼                                          ▼
Deepgram Nova-2 (STT)               ElevenLabs eleven_multilingual_v2 (TTS)
 • transcribes μ-law audio           • generates μ-law audio reply
 • detects language automatically    • switches voice language automatically
   │
   ▼
Bot state machine
  greeting → ask_name → ask_age → ask_income → ask_health → recommend
        │
        ▼
  sessions/<callSid>.json     ← full transcript + recommendation saved
```

### Conversation flow

| Step | Bot asks | Data collected |
|------|----------|----------------|
| 1 | Welcome + name? | `name` |
| 2 | Age? | `age` |
| 3 | Annual income? | `income`, `income_amount` (₹) |
| 4 | Pre-existing conditions? | `pre_existing` |
| 5 | Recommendation + explanation | policy, premium, coverage, reason |

### Policy recommendation matrix

| Condition | Policy | Premium | Coverage |
|-----------|--------|---------|----------|
| Age > 50 **or** pre-existing condition **or** income > ₹10 L | Health Plus Gold | ₹35,000/yr | ₹1 Cr |
| Age 31–50 **or** income ₹3–10 L | Health Standard | ₹25,000/yr | ₹75 L |
| Age ≤ 30 **and** income ≤ ₹3 L **and** healthy | Health Basic | ₹15,000/yr | ₹50 L |

---

## Prerequisites

| Tool | Purpose | Free tier |
|------|---------|-----------|
| [Twilio](https://twilio.com) account + phone number | Incoming call routing | Trial credit |
| [Deepgram](https://console.deepgram.com) API key | Speech-to-text | 45,000 min/month |
| [ElevenLabs](https://elevenlabs.io) API key | Text-to-speech | 10,000 chars/month |
| Python 3.10+ | Runtime | — |
| Docker + Docker Compose (optional) | Containerised run | — |
| [ngrok](https://ngrok.com) (local dev only) | Public HTTPS tunnel | Free |

---

## Quick start (local)

### 1. Clone and install

```bash
git clone <repo-url>
cd multilingual-voice-bot
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Open `.env` and fill in:

```env
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_PHONE_NUMBER=+1234567890

DEEPGRAM_API_KEY=dg_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

GEMINI_API_KEY=your-google-gemini-api-key

ELEVENLABS_API_KEY=sk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8ikWAM   # Rachel — works for all 5 languages
```

### 3. Start the server

```bash
python3 run.py
```

`run.py` auto-starts an ngrok tunnel if `PUBLIC_URL` is not set and prints the public webhook URL.

Expected output:
```
============================================================
🏥 INSURANCE VOICE BOT
============================================================

✅ ngrok tunnel established!
   Public URL: https://abc123.ngrok-free.app
   Webhook:    https://abc123.ngrok-free.app/incoming_call
   WebSocket:  wss://abc123.ngrok-free.app/media_stream

🚀 Starting server on 0.0.0.0:8000
============================================================
```

### 4. Point Twilio at your server

**Option A — automatic (recommended):**
```bash
python3 -m app.configure_twilio
# Enter the ngrok URL when prompted
```

**Option B — manual:**
1. Go to [Twilio Console → Phone Numbers](https://console.twilio.com/us1/develop/phone-numbers/manage/incoming)
2. Click your number → Voice Configuration
3. Set **A call comes in** → Webhook → `https://<your-ngrok-url>/incoming_call` (HTTP POST)
4. Save

### 5. Make a test call

Call your Twilio number. The bot will:
1. Play a short multilingual greeting
2. Ask your name in English
3. Switch automatically to whichever language you reply in
4. Walk through the full insurance questionnaire
5. Give a personalised policy recommendation

---

## Run with Docker

```bash
cp .env.example .env   # fill in your keys

docker compose up --build
```

The container exposes port `8000`. You still need a public URL (ngrok or a deployed host) for Twilio to reach it.

To run ngrok separately pointing at the container:
```bash
ngrok http 8000
```

Then configure the Twilio webhook as described above.

---

## Session output

Every completed call is saved to `sessions/<callSid>.json`:

```json
{
  "call_sid": "CA1234567890abcdef",
  "start_time": "2024-01-15T10:30:00",
  "end_time": "2024-01-15T10:34:22",
  "duration": 262,
  "language": "hi",
  "language_switches": [
    { "from": "en", "to": "hi", "timestamp": "2024-01-15T10:30:12" }
  ],
  "collected_data": {
    "name": "Rajesh Kumar",
    "age": 45,
    "income": "पाँच लाख",
    "income_amount": 500000,
    "pre_existing": ["yes, diabetes"]
  },
  "recommendation": {
    "policy": "Health Plus Gold",
    "premium": 35000,
    "coverage": 10000000,
    "reasons": "comprehensive cover with pre-existing disease rider",
    "timestamp": "2024-01-15T10:34:10"
  },
  "transcript": [
    { "speaker": "bot",  "text": "हेल्थ इंश्योरेंस में आपका स्वागत है! ...", "language": "hi", "timestamp": "..." },
    { "speaker": "user", "text": "राजेश कुमार", "language": "hi", "timestamp": "..." }
  ]
}
```

---

## Run unit tests

```bash
pytest tests/ -v
```

All 28 tests cover session management, state machine, all 5 language responses, and all recommendation tiers.

## Run integration test (requires live API keys)

```bash
python3 test_integration.py
```

This calls the ElevenLabs TTS API for all 5 languages and exercises the bot state machine end-to-end.

---

## Project structure

```
multilingual-voice-bot/
├── app/
│   ├── bot.py              # Orchestration: STT → LLM → recommendation → TTS
│   ├── llm.py              # LLMService: Gemini 2.0 Flash conversation + structured extraction
│   ├── main.py             # FastAPI server: /incoming_call, /media_stream WebSocket
│   ├── session.py          # Session data model + disk persistence
│   ├── config.py           # Env-var config dataclasses
│   ├── utils.py            # Audio helpers (μ-law encode/decode)
│   └── configure_twilio.py # One-shot Twilio webhook setup script
├── tests/
│   └── test_bot.py         # 24 unit tests (no API keys needed)
├── sessions/               # Call transcripts saved here (gitignored)
├── test_integration.py     # Manual live-API smoke test
├── run.py                  # Entrypoint: starts server + optional ngrok tunnel
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Environment variables reference

| Variable | Required | Description |
|----------|----------|-------------|
| `TWILIO_ACCOUNT_SID` | ✅ | Twilio account SID |
| `TWILIO_AUTH_TOKEN` | ✅ | Twilio auth token |
| `TWILIO_PHONE_NUMBER` | ✅ | Your Twilio number (E.164 format) |
| `GEMINI_API_KEY` | ✅ | Google Gemini API key (gemini-2.0-flash for conversation + extraction) |
| `DEEPGRAM_API_KEY` | ✅ | Deepgram API key for STT |
| `DEEPGRAM_MODEL` | — | Default: `nova-2` |
| `ELEVENLABS_API_KEY` | ✅ | ElevenLabs API key for TTS |
| `ELEVENLABS_VOICE_ID` | — | Default voice ID (Rachel: `21m00Tcm4TlvDq8ikWAM`) |
| `ELEVENLABS_VOICE_EN/HI/MR/TA/KN` | — | Per-language voice overrides |
| `PUBLIC_URL` | — | Your public HTTPS URL (set when deploying; omit to use ngrok) |
| `PORT` | — | Default: `8000` |
| `DEBUG` | — | Default: `false` |
| `SESSIONS_DIR` | — | Default: `sessions` |
| `NGROK_AUTH_TOKEN` | — | Enables auto-ngrok in `run.py` |

---

## Audio + AI pipeline

```
Twilio → base64 μ-law (8 kHz)
    │
    ▼
Deepgram Nova-2 REST          ← raw μ-law bytes, detect_language=true
    │ transcript + language code
    ▼
Gemini 2.0 Flash (Gemini)               ← structured output (TurnResponse)
    │                            • reply: what to say next (in caller's language)
    │                            • extracted: {name, age, income_amount, has_condition}
    │                            • ready_to_recommend: bool
    ▼
deterministic _recommend()    ← runs only when ready_to_recommend=true
    │ policy / premium / coverage / reason
    ▼
Gemini 2.0 Flash explain_recommendation ← generates warm spoken explanation in caller's language
    │ reply text
    ▼
ElevenLabs eleven_multilingual_v2   output_format=ulaw_8000
    │ raw μ-law bytes
    ▼
WebSocket → Twilio → Caller hears bot
```

**Why two Gemini 2.0 Flash calls at recommendation time?**
The first call (`process_turn`) signals readiness and extracts the final entity.
The second call (`explain_recommendation`) generates a natural, warm explanation *after* the deterministic logic has chosen the correct policy tier — so the recommendation numbers are always correct and the explanation is always natural.

No audio format conversion is needed anywhere: Deepgram accepts raw μ-law directly, and ElevenLabs returns μ-law at 8 kHz natively via `output_format=ulaw_8000`.
