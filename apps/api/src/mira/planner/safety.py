"""Deterministic distress pre-filter. Runs BEFORE any LLM; escalation never waits on one (§6).

This module owns the escalation policy (which tool, what args, what to say),
so the planner loop itself stays free of hardcoded tool names.
"""

import re
from dataclasses import dataclass
from typing import Any

ESCALATION_TOOL = "escalate"
REASSURANCE = (
    "I hear you, and I'm letting your caregiver know right now. "
    "Stay right where you are — help is coming."
)

# ponytail: keyword patterns only; §6 accepts false positives, never misses.
# Upgrade path: prosody flag from the audio pipeline + a tiny local classifier.
_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bi(?:'ve| have)? ?fall(?:en)?\b",
        r"\bfell (?:down|over)\b",
        r"\bchest (?:hurts?|pains?)\b",
        r"\bcan'?t breathe\b",
        r"\bcall (?:911|999|an ambulance)\b",
        r"\bemergency\b",
        r"\b(?:i'?m|i am) (?:hurt|bleeding)\b",
        r"\bhelp me\b(?!\s+(?:find|look|remember|with))",
    )
)


@dataclass(frozen=True)
class SafetyVerdict:
    distress: bool
    matched: str | None = None


def check(transcript: str) -> SafetyVerdict:
    for pattern in _PATTERNS:
        if match := pattern.search(transcript):
            return SafetyVerdict(distress=True, matched=match.group(0))
    return SafetyVerdict(distress=False)


def escalation_args(verdict: SafetyVerdict) -> dict[str, Any]:
    return {"reason": f"Distress phrase detected: {verdict.matched!r}", "severity": "RED"}
