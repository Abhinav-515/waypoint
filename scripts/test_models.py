import os

from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

candidates = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
]

for name in candidates:
    try:
        reply = client.models.generate_content(
            model=name,
            contents="Reply with the single word: ready",
        )
        print("OK     ", name, "->", reply.text.strip())
    except Exception as e:  # noqa: BLE001
        print("FAILED ", name, "->", str(e)[:120])
