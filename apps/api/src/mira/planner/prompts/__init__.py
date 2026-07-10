"""Versioned prompt files (§6). Every planner response records the version that produced it."""

from pathlib import Path

SYSTEM_PROMPT_VERSION = "system_v1"

_PROMPT_DIR = Path(__file__).parent


def load(version: str = SYSTEM_PROMPT_VERSION) -> str:
    return (_PROMPT_DIR / f"{version}.md").read_text(encoding="utf-8")
