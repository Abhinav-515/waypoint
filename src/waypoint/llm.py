import time

from google import genai
from google.genai import types

from waypoint.config import GEMINI_API_KEY
from waypoint.tracing import span

_client = None


def _get_client():
    global _client
    if _client is None:
        if not GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not set. Add it to the .env file.")
        _client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=30_000),
        )
    return _client


def call_llm(prompt, model, schema=None, retries=3):
    """Call Gemini. If schema (a Pydantic class) is given, return a parsed
    instance of it; otherwise return plain text."""
    if schema is not None:
        config = types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=schema,
        )
    else:
        config = types.GenerateContentConfig(temperature=0)

    for attempt in range(retries):
        try:
            with span(
                "llm.gemini.generate_content",
                model=model,
                prompt_chars=len(prompt),
                retry_attempt=attempt + 1,
            ):
                response = _get_client().models.generate_content(
                    model=model, contents=prompt, config=config
                )
        except Exception as exc:
            if (
                any(code in str(exc) for code in ("429", "503", "504"))
                and attempt < retries - 1
            ):
                time.sleep(5 * (2**attempt))
                continue
            raise
        if schema is not None:
            if response.parsed is None:
                raise ValueError("Model output did not match the expected schema.")
            return response.parsed
        return response.text
