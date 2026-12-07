import pytest

from waypoint import gemini_fallback


@pytest.fixture(autouse=True)
def reset_fallback_memory():
    gemini_fallback.reset()
    yield
    gemini_fallback.reset()
