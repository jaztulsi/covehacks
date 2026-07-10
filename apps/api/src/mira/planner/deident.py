"""PHI scrubbing chokepoint — the single door before any LLM call (§6).

Keep ALL LLM-bound context routed through scrub() so hardening it later
(age ranges only, condition names only, first name only) is a one-file change.
"""

from mira.planner.context import Context


def scrub(context: Context) -> Context:
    # ponytail: pass-through until patient cards exist; the seam is the point
    return context
