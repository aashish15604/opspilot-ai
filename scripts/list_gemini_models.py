import os

from dotenv import load_dotenv
from google import genai

load_dotenv()
key = os.environ.get("GEMINI_API_KEY")
if not key:
    raise SystemExit("GEMINI_API_KEY is missing. Check your .env file.")

client = genai.Client(api_key=key)
for m in client.models.list():
    actions = getattr(m, "supported_actions", None) or []
    if "gemini" in m.name and "generateContent" in actions:
        print(m.name)