import time

SKIP_SECONDS = 3600
_skip_until = 0.0


def smart_available():
    return time.monotonic() >= _skip_until


def mark_smart_exhausted():
    global _skip_until
    _skip_until = time.monotonic() + SKIP_SECONDS


def reset():
    global _skip_until
    _skip_until = 0.0
