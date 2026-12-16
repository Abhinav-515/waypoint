import time

import httpx
import httpx2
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
    """Call Gemini with retries for transient errors and network timeouts."""
    if schema is not None:
        config = types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=schema,
        )
    else:
        config = types.GenerateContentConfig(temperature=0)

    timeout_errors = (
        httpx.TimeoutException,
        httpx2.TimeoutException,
    )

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
            is_timeout = isinstance(exc, timeout_errors)
            is_transient_status = any(
                code in str(exc) for code in ("429", "503", "504")
            )

            if (is_timeout or is_transient_status) and attempt < retries - 1:
                time.sleep(5 * (2**attempt))
                continue
            raise

        if schema is not None:
            if response.parsed is None:
                raise ValueError("Model output did not match the expected schema.")
            return response.parsed

        return response.text

    raise RuntimeError("LLM retry loop ended unexpectedly.")
