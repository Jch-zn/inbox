"""Rule-based classifier. Zero network calls, runs in microseconds.

M4 will add an LLM classifier that runs in the background and only
updates category/tags/confidence (never the text content or the row itself).
This module is intentionally simple so M2 can later swap it for a
configurable ruleset (JSON in the settings table) without touching the
save pipeline.
"""
from __future__ import annotations

import re
from typing import List, Tuple

VAULT_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bsk_live_[A-Za-z0-9]{16,}"),
    re.compile(r"\bsk_test_[A-Za-z0-9]{16,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\bpassword\s*[:=]\s*\S{6,}"),
]

URL_PATTERN = re.compile(r"https?://[^\s<>\"'`,)]+", re.IGNORECASE)

CODE_HINT_RE = r"(?:^\s{2,}\S|[;{}]\s*$|^\s*(?:def|class|function|var|let|const|import|from|return|if|elif|else|for|while|switch|case)\b|^\s*\$\s+|^\s*#\s*!|^\s*(?:SELECT|INSERT|UPDATE|DELETE|FROM|WHERE)\b)"
CODE_HINT_PATTERN = re.compile(CODE_HINT_RE, re.MULTILINE)

IDEA_PREFIXES = ("TODO:", "FIXME:", "💡", "I should", "we should", "在想", "想到")


def classify(text):
    """Return (category, tags, confidence). M1 always returns rule-based."""
    if not text:
        return "misc", [], 0.0

    for pat in VAULT_PATTERNS:
        if pat.search(text):
            return "vault", [], 1.0

    if URL_PATTERN.search(text):
        return "link", [], 0.9

    lines = text.splitlines()
    if len(lines) >= 3:
        hits = sum(1 for ln in lines if CODE_HINT_PATTERN.search(ln))
        if hits >= 3 or (hits >= 2 and len(lines) <= 5):
            return "code", [], 0.7

    if len(text) > 200:
        return "guide", [], 0.4

    stripped = text.strip()
    if any(stripped.startswith(p) for p in IDEA_PREFIXES):
        return "idea", [], 0.5

    head = stripped[:200]
    if head.startswith(">") or head.startswith("# "):
        return "quote", [], 0.4

    return "misc", [], 0.3
