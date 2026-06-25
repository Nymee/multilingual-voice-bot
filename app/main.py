"""
FastAPI server for Twilio webhook and WebSocket media stream handling.
"""

import base64
import json

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse, Connect

from app.bot import InsuranceBot
from app.session import SessionManager

app = FastAPI(title="Insurance Voice Bot")
session_manager = SessionManager()
bot = InsuranceBot(session_manager)


@app.post("/incoming_call")
async def incoming_call(request: Request):
    """
    Twilio webhook: respond with TwiML that connects the call to our WebSocket.
    """
    caller = request.query_params.get("From", "unknown")
    print(f"[CALL] Incoming call from {caller}")

    response = VoiceResponse()
    host = request.headers.get("host")
    connect = Connect()
    connect.stream(url=f"wss://{host}/media_stream")
    response.append(connect)

    return Response(content=str(response), media_type="text/xml")


@app.websocket("/media_stream")
async def media_stream(websocket: WebSocket):
    """
    Twilio Media Streams WebSocket.
    Receives μ-law audio from the caller, passes it through the bot,
    and sends TTS audio back so the caller hears the bot speak.
    """
    await websocket.accept()

    call_sid: str | None = None
    stream_sid: str | None = None  # required to address outbound media frames

    try:
        async for raw in websocket.iter_text():
            data = json.loads(raw)
            event = data.get("event")

            if event == "start":
                call_sid = data["start"]["callSid"]
                stream_sid = data["start"]["streamSid"]
                print(f"[STREAM] Started: call={call_sid}")
                session_manager.create_session(call_sid)

                audio = await bot.handle_call_start(call_sid)
                if audio and stream_sid:
                    print(f"[GREETING] Sending {len(audio)} bytes of audio")
                    await _send_audio(websocket, stream_sid, audio)

            elif event == "media":
                if call_sid and stream_sid:
                    audio = await bot.process_audio(call_sid, data["media"]["payload"])
                    if audio:
                        await _send_audio(websocket, stream_sid, audio)

            elif event == "stop":
                if call_sid:
                    session_manager.save_session(call_sid)
                break

    except WebSocketDisconnect:
        pass
    finally:
        if call_sid:
            session_manager.save_session(call_sid)


async def _send_audio(websocket: WebSocket, stream_sid: str, mulaw_bytes: bytes):
    """Send μ-law audio back to Twilio as a media frame."""
    await websocket.send_text(
        json.dumps({
            "event": "media",
            "streamSid": stream_sid,
            "media": {"payload": base64.b64encode(mulaw_bytes).decode("utf-8")},
        })
    )


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.on_event("shutdown")
async def shutdown_event():
    await session_manager.save_all_sessions()
