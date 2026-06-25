#!/usr/bin/env python3
"""
Entry point for the insurance voice bot.
Starts the FastAPI server with ngrok tunnel.
"""

import os
import sys
from dotenv import load_dotenv
from app.config import config

load_dotenv()

def start_ngrok(port=8000):
    """Start ngrok tunnel using pyngrok"""
    try:
        from pyngrok import ngrok
        
        # Get auth token from env
        auth_token = os.getenv("NGROK_AUTH_TOKEN")
        if not auth_token:
            print("\n⚠️  NGROK_AUTH_TOKEN not found in .env")
            print("   Get one from: https://dashboard.ngrok.com/get-started/your-authtoken")
            print("   Then add to .env: NGROK_AUTH_TOKEN=your_token")
            return None
        
        # Configure ngrok
        ngrok.set_auth_token(auth_token)
        print("🔗 Starting ngrok tunnel...")
        
        # Kill any existing tunnels
        ngrok.kill()
        
        # Start tunnel
        tunnel = ngrok.connect(port)
        public_url = tunnel.public_url
        
        print(f"\n✅ ngrok tunnel established!")
        print(f"   Public URL: {public_url}")
        print(f"   Webhook: {public_url}/incoming_call")
        print(f"   WebSocket: {public_url.replace('https://', 'wss://')}/media_stream")
        print(f"   Health: {public_url}/health")
        
        # Save to config
        config.server.public_url = public_url
        
        # Show ngrok web interface URL
        print(f"\n🔍 ngrok dashboard: http://localhost:4040")
        
        return public_url
        
    except ImportError:
        print("\n❌ pyngrok not installed")
        print("   Install with: pip install pyngrok")
        return None
    except Exception as e:
        print(f"\n❌ ngrok error: {e}")
        print("\n   Try installing ngrok manually:")
        print("   curl -sSL https://ngrok-agent.s3.amazonaws.com/ngrok.asc | sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null")
        print("   echo 'deb https://ngrok-agent.s3.amazonaws.com buster main' | sudo tee /etc/apt/sources.list.d/ngrok.list")
        print("   sudo apt update && sudo apt install ngrok")
        return None

def main():
    """Start the uvicorn server"""
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))
    reload = os.getenv("DEBUG", "false").lower() == "true"
    
    print("\n" + "="*60)
    print("🏥 INSURANCE VOICE BOT")
    print("="*60)
    
    # Try to start ngrok if no public URL configured
    if not config.server.public_url:
        print("\n🌐 No PUBLIC_URL in .env - starting ngrok...")
        public_url = start_ngrok(port)
        
        if public_url:
            print(f"\n📋 To configure Twilio, run in another terminal:")
            print(f"   python configure_twilio.py")
            print(f"   When prompted, enter: {public_url}")
        else:
            print("\n📌 Manual setup needed:")
            print("   1. Get ngrok from: https://ngrok.com/download")
            print("   2. Run: ngrok http 8000")
            print("   3. Copy the URL and run: python configure_twilio.py")
    else:
        print(f"\n📍 Using PUBLIC_URL: {config.server.public_url}")
        print("\n📋 To configure Twilio, run:")
        print(f"   python configure_twilio.py")
        print(f"   When prompted, enter: {config.server.public_url}")
    
    print(f"\n🚀 Starting server on {host}:{port}")
    print(f"   Health check: http://localhost:{port}/health")
    print(f"   Incoming call: http://localhost:{port}/incoming_call")
    print("   Press Ctrl+C to stop\n")
    print("="*60 + "\n")
    
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=reload
    )

if __name__ == "__main__":
    main()