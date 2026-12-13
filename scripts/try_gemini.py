import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

MODELS = ["gemini-3.6-flash", "gemini-2.5-flash"]

search_logs = {
    "name": "search_logs",
    "description": "Search the payment-service log. Read-only.",
    "parameters": {
        "type": "object",
        "properties": {
            "keyword": {"type": "string", "description": "Word to look for, such as timeout"},
            "level": {"type": "string", "description": "INFO, WARNING or ERROR"},
        },
    },
}
config = types.GenerateContentConfig(
    tools=[types.Tool(function_declarations=[search_logs])]
)
incident = "Incident: the payment service is returning HTTP 500 errors. Investigate."

for model in MODELS:
    print(f"\n=== {model} ===")
    try:
        t = time.time()
        r = client.models.generate_content(
            model=model, contents="Reply with the single word: ready"
        )
        print(f"1. plain reply: {(r.text or '').strip()!r}  ({time.time() - t:.1f}s)")

        t = time.time()
        r = client.models.generate_content(model=model, contents=incident, config=config)
        calls = [
            p.function_call
            for p in r.candidates[0].content.parts
            if p.function_call
        ]
        if calls:
            for c in calls:
                print(f"2. tool request: {c.name}({dict(c.args)})  ({time.time() - t:.1f}s)")
        else:
            print(f"2. no tool request. Text: {(r.text or '')[:150]!r}")
    except Exception as e:
        print("   error:", type(e).__name__, "-", str(e)[:300])