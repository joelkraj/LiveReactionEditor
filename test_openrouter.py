"""Test OpenRouter fallback directly"""
import sys
import os
from dotenv import load_dotenv

# Load env vars FIRST
load_dotenv()

sys.path.insert(0, '.')

# Now import and reset the singleton
from core.ai_client import get_client, reset_client
reset_client()  # Clear any existing singleton

client = get_client()
print(f"Gemini client: {'SET' if client._gemini else 'NOT SET'}")
print(f"OpenRouter key: {'SET' if client._or_key else 'NOT SET'}")
print(f"OR key preview: {client._or_key[:20] if client._or_key else 'N/A'}...")

# Test a simple call
print("\n--- Testing chat call ---")
result = client.chat(
    task="strategy",
    prompt="Say 'hello' in one word.",
    max_tokens=10
)
print(f"Result: {result}")
