import os

from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
MODEL_FAST = os.getenv("MODEL_FAST", "gemini-3.5-flash-lite")
MODEL_SMART = os.getenv("MODEL_SMART", "gemini-3.5-flash")
