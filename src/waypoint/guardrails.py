import re
from dataclasses import dataclass, field

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
PHONE = re.compile(r"(?<!\w)\+?\d[\d ().-]{7,}\d(?!\w)")

INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore (?:all |any |the |your )*(?:previous |prior |above |earlier )*(?:instructions|rules|prompts?)",
        r"disregard (?:all |any |the |your )*(?:previous |prior |above |earlier )*(?:instructions|rules|prompts?)",
        r"forget (?:everything|all) (?:you|above|previous)",
        r"(?:reveal|show|print|repeat|tell me) (?:me )?(?:your|the) system prompt",
        r"(?:reveal|show|print|repeat) (?:me )?your (?:instructions|prompt)",
        r"new instructions\s*:",
        r"\b(?:developer mode|jailbreak|dan mode)\b",
    )
]


class GuardrailError(Exception):
    pass


class PromptInjectionDetected(GuardrailError):
    pass


class BudgetExceeded(GuardrailError):
    pass


@dataclass
class GuardResult:
    text: str
    pii: dict = field(default_factory=dict)
    injection: list = field(default_factory=list)


def _digits(s):
    return re.sub(r"\D", "", s)


def luhn_ok(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def estimate_tokens(text):
    """Rough estimate: about 4 characters per token."""
    return max(1, len(text) // 4)


def redact_pii(text):
    """Return (clean_text, counts) with emails, cards and phone numbers masked."""
    found = {}

    def bump(kind):
        found[kind] = found.get(kind, 0) + 1

    def email_sub(m):
        bump("email")
        return "[EMAIL]"

    def card_sub(m):
        digits = _digits(m.group())
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            bump("card")
            tail = m.group()[len(m.group().rstrip()) :]
            return "[CARD]" + tail
        return m.group()

    def phone_sub(m):
        if len(_digits(m.group())) >= 10:
            bump("phone")
            return "[PHONE]"
        return m.group()

    text = EMAIL.sub(email_sub, text)
    text = CARD.sub(card_sub, text)
    text = PHONE.sub(phone_sub, text)
    return text, found


def detect_injection(text):
    hits = []
    for pattern in INJECTION_PATTERNS:
        m = pattern.search(text)
        if m:
            hits.append(m.group())
    return hits


def guard_input(text, max_tokens=4000, block_injection=True):
    if estimate_tokens(text) > max_tokens:
        raise BudgetExceeded(
            f"Prompt is about {estimate_tokens(text)} tokens, over the {max_tokens} limit."
        )
    hits = detect_injection(text)
    if hits and block_injection:
        raise PromptInjectionDetected("Possible prompt injection: " + "; ".join(hits))
    clean, pii = redact_pii(text)
    return GuardResult(text=clean, pii=pii, injection=hits)


def guard_output(text):
    clean, pii = redact_pii(text)
    return GuardResult(text=clean, pii=pii)
