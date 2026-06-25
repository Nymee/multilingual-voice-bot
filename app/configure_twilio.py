#!/usr/bin/env python3
"""
Configure Twilio phone number webhook programmatically.
Sets up the voice webhook to point to your backend /incoming_call endpoint.
"""

import os
import sys
import time
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

# Import config to get credentials
from app.config import config

def get_public_url():
    """Get the public URL for your backend"""
    print("\n" + "="*60)
    print("📞 TWILIO WEBHOOK CONFIGURATION")
    print("="*60)
    
    # Check if PUBLIC_URL is set in .env
    if config.server.public_url:
        print(f"\n📍 Using PUBLIC_URL from .env: {config.server.public_url}")
        use_env = input("Use this URL? (y/n): ").strip().lower()
        if use_env == 'y':
            return config.server.public_url
    
    print("\n" + "-"*60)
    print("How to get your public URL:")
    print("  • If using ngrok: Copy the forwarding URL (e.g., https://abc123.ngrok.io)")
    print("  • If deployed: Use your domain (e.g., https://your-domain.com)")
    print("-"*60)
    
    url = input("\n🔗 Enter your public URL: ").strip()
    
    if not url:
        print("\n❌ URL is required!")
        sys.exit(1)
    
    # Add protocol if missing
    if not url.startswith("http"):
        url = "https://" + url
    
    # Remove trailing slash
    url = url.rstrip('/')
    
    return url

def configure_twilio(public_url):
    """Configure Twilio phone number with webhook"""
    
    print("\n" + "="*60)
    print("⚙️  CONFIGURING TWILIO WEBHOOK")
    print("="*60)
    
    # Get credentials from config
    account_sid = config.twilio.account_sid
    auth_token = config.twilio.auth_token
    phone_number = config.twilio.phone_number
    
    if not account_sid or not auth_token:
        print("\n❌ Twilio credentials not found in .env")
        print("   Please set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN")
        return False
    
    if not phone_number:
        print("\n❌ Twilio phone number not found in .env")
        print("   Please set TWILIO_PHONE_NUMBER")
        return False
    
    # Build endpoints
    webhook_url = f"{public_url}/incoming_call"
    websocket_url = f"{public_url.replace('https://', 'wss://').replace('http://', 'ws://')}/media_stream"
    
    print(f"\n📋 Configuration:")
    print(f"   Phone Number: {phone_number}")
    print(f"   Webhook URL: {webhook_url}")
    print(f"   WebSocket URL: {websocket_url}")
    
    try:
        # Initialize Twilio client
        client = Client(account_sid, auth_token)
        print("\n✅ Twilio client initialized")
        
        # Find your phone number
        print(f"🔍 Searching for phone number: {phone_number}")
        numbers = client.incoming_phone_numbers.list(phone_number=phone_number)
        
        if not numbers:
            print(f"\n❌ Phone number {phone_number} not found in your account")
            print("   Please check:")
            print("   1. The number format (should be +18604671353)")
            print("   2. The number is purchased in your Twilio account")
            print("   3. You have the correct Account SID")
            return False
        
        phone = numbers[0]
        print(f"✅ Found phone number: {phone.friendly_name}")
        print(f"   SID: {phone.sid}")
        
        # Show current configuration
        print("\n📊 Current Configuration:")
        print(f"   Voice URL: {phone.voice_url or 'Not set'}")
        print(f"   Voice Method: {phone.voice_method or 'Not set'}")
        
        # Confirm update
        print(f"\n⚠️  This will update the voice webhook to:")
        print(f"   {webhook_url}")
        confirm = input("\nContinue? (y/n): ").strip().lower()
        
        if confirm != 'y':
            print("\n⏹️  Configuration cancelled")
            return False
        
        # Update the phone number
        print("\n⏳ Updating webhook configuration...")
        
        phone.update(
            voice_url=webhook_url,
            voice_method="POST",
            voice_fallback_url=None,
            voice_fallback_method="POST",
            status_callback=None,
            status_callback_method="POST"
        )
        
        print("\n✅ Webhook configured successfully!")
        
        # Verify the update
        print("\n🔍 Verifying configuration...")
        time.sleep(2)  # Wait for update to propagate
        
        # Fetch updated number
        updated = client.incoming_phone_numbers(phone.sid).fetch()
        
        print("\n📋 Final Configuration:")
        print(f"   Phone Number: {updated.phone_number}")
        print(f"   Voice URL: {updated.voice_url}")
        print(f"   Voice Method: {updated.voice_method}")
        
        # Test the endpoint
        print("\n🧪 Testing endpoint...")
        try:
            import httpx
            response = httpx.get(f"{public_url}/health", timeout=5.0)
            if response.status_code == 200:
                print("   ✅ Health check passed!")
            else:
                print(f"   ⚠️  Health check returned status: {response.status_code}")
        except Exception as e:
            print(f"   ⚠️  Could not reach health endpoint: {e}")
        
        print("\n" + "="*60)
        print("✅ TWILIO CONFIGURATION COMPLETE")
        print("="*60)
        print("\n📞 To test:")
        print("   1. Call your Twilio number")
        print("   2. Check your server logs for incoming calls")
        print("   3. You should see: '📞 Call from: ...'")
        print("\n🔍 To check current config:")
        print(f"   python -c \"from twilio.rest import Client; client = Client('{account_sid[:10]}...', '...'); print(client.incoming_phone_numbers.list(phone_number='{phone_number}')[0].voice_url)\"")
        print("="*60)
        
        return True
        
    except TwilioRestException as e:
        print(f"\n❌ Twilio API Error:")
        print(f"   Status: {e.status}")
        print(f"   Code: {e.code}")
        print(f"   Message: {e.msg}")
        
        if e.code == 20003:
            print("\n   🔑 Invalid Account SID or Auth Token")
            print("   Please check your .env file")
        elif e.code == 20404:
            print(f"\n   📱 Phone number {phone_number} not found")
            print("   Please check the number format and that it's purchased")
        elif e.code == 30001:
            print("\n   🔒 Authentication failed")
            print("   Please check your credentials")
        
        return False
        
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        return False

def main():
    """Main entry point"""
    print("\n" + "="*60)
    print("🏥 INSURANCE VOICE BOT - TWILIO SETUP")
    print("="*60)
    
    # Check if config is valid
    if not config.validate():
        print("\n❌ Configuration validation failed")
        print("   Please check your .env file")
        sys.exit(1)
    
    # Get public URL
    public_url = get_public_url()
    
    # Configure Twilio
    success = configure_twilio(public_url)
    
    if success:
        print("\n🎉 Setup complete! Your bot is ready to receive calls.")
        sys.exit(0)
    else:
        print("\n❌ Setup failed. Please fix the issues and try again.")
        sys.exit(1)

if __name__ == "__main__":
    main()