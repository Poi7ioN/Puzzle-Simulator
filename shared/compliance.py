"""Meta/Facebook & Instagram anti-engagement-bait and URL compliance guard (pure stdlib)."""

from __future__ import annotations

import re

BRAND_FOOTER = (
    "Puzzle Simulator (@PuzzleSimulator)\n"
    "Deterministic physics & logic simulation."
)

_FORBIDDEN_CAPTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("external_url", re.compile(r"https?://|t\.me/|bit\.ly/|tinyurl\.com/", re.IGNORECASE)),
    (
        "engagement_bait",
        re.compile(
            r"\b("
            r"comment\s+(your\s+answer|below|a|b|c|d)|"
            r"tell\s+us\s+in\s+the\s+comments|"
            r"drop\s+your\s+answer|"
            r"only\s+geniuses|"
            r"99%\s+(fail|get\s+this\s+wrong)|"
            r"tag\s+a\s+friend|"
            r"like\s+if\s+you|"
            r"share\s+if\s+you"
            r")\b",
            re.IGNORECASE,
        ),
    ),
]

_FB_NATIVE_URL_RE = re.compile(
    r"https?://(?:www\.|m\.)?(?:facebook\.com|fb\.watch|instagram\.com)/[^\s]+",
    re.IGNORECASE,
)


def validate_caption(text: str) -> list[str]:
    """Return compliance violations found in feed/Reel caption text."""
    if not text or not text.strip():
        return ["empty_caption"]
    return [code for code, pat in _FORBIDDEN_CAPTION_PATTERNS if pat.search(text)]


def assert_compliant_caption(text: str) -> str:
    """Validate caption text and raise ValueError on engagement bait or outbound URLs."""
    issues = validate_caption(text)
    if issues:
        raise ValueError(f"Caption failed Meta compliance checks: {issues}")
    return text


def validate_comment(text: str) -> list[str]:
    """Validate first-comment text: allow native Meta Reel links while blocking external spam."""
    if not text or not text.strip():
        return ["empty_comment"]
    cleaned = _FB_NATIVE_URL_RE.sub("", text)
    return [code for code, pat in _FORBIDDEN_CAPTION_PATTERNS if pat.search(cleaned)]


def assert_compliant_comment(text: str) -> str:
    issues = validate_comment(text)
    if issues:
        raise ValueError(f"Comment failed Meta compliance checks: {issues}")
    return text
