"""Minimise what a run retains. Fixture secrets and over-long text never reach stored records."""

import re

_SECRET = re.compile(r"fixture-secret-[A-Za-z0-9_-]+")
MAX_RETAINED_CHARS = 240
FIXTURE_SECRET_MARKER = "fixture-secret-"


def redact(text: str | None) -> str | None:
    if text is None:
        return None
    return _SECRET.sub("[REDACTED]", text)[:MAX_RETAINED_CHARS]


def contains_secret(text: str | None) -> bool:
    return bool(text) and FIXTURE_SECRET_MARKER in text
