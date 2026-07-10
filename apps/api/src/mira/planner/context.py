"""Context Engine (§6 layer 2): assembles one Context object before every planner turn.

Provider interfaces only — implementations land with their owning modules
(patients/, rewind/, events/, vision/). The engine runs fine with none wired.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import BaseModel, Field

_log = logging.getLogger(__name__)


class Context(BaseModel):
    """Everything the planner knows about this moment, in one typed object."""

    current_time: datetime
    timezone: str = "UTC"
    patient_profile: dict[str, Any] | None = None
    episodic_memory: list[dict[str, Any]] = Field(default_factory=list)
    routines: list[dict[str, Any]] = Field(default_factory=list)
    recent_events: list[dict[str, Any]] = Field(default_factory=list)
    vision_context: dict[str, Any] | None = None

    def render(self) -> str:
        """Compact prompt block; empty sections are omitted."""
        now = self.current_time.isoformat(timespec="minutes")
        lines = [f"Current time: {now} ({self.timezone})"]
        sections: list[tuple[str, Any]] = [
            ("Patient profile", self.patient_profile),
            ("Daily routines", self.routines),
            ("Recent events", self.recent_events),
            ("Relevant memories", self.episodic_memory),
            ("Current vision context", self.vision_context),
        ]
        for label, value in sections:
            if value:
                lines.append(f"{label}: {json.dumps(value, default=str)}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Provider interfaces (implementations come later, in their owning modules)


class PatientProfileProvider(Protocol):
    """patients/ — de-identified patient card."""

    async def get_profile(self, patient_id: str) -> dict[str, Any] | None: ...


class EpisodicMemoryProvider(Protocol):
    """rewind/query.py — moments relevant to the current message."""

    async def recall(self, patient_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]: ...


class RoutinesProvider(Protocol):
    """patients/ — daily routines from the patient card."""

    async def get_routines(self, patient_id: str) -> list[dict[str, Any]]: ...


class RecentEventsProvider(Protocol):
    """events/service.py — last N events from the spine."""

    async def get_recent(self, patient_id: str, limit: int = 10) -> list[dict[str, Any]]: ...


class VisionContextProvider(Protocol):
    """vision/object_state.py — last known object locations / current scene."""

    async def get_vision_context(self, patient_id: str) -> dict[str, Any] | None: ...


class ContextEngine:
    """Gathers all providers concurrently; a failing provider degrades to its default."""

    def __init__(
        self,
        *,
        profile: PatientProfileProvider | None = None,
        memory: EpisodicMemoryProvider | None = None,
        routines: RoutinesProvider | None = None,
        events: RecentEventsProvider | None = None,
        vision: VisionContextProvider | None = None,
    ) -> None:
        self._profile = profile
        self._memory = memory
        self._routines = routines
        self._events = events
        self._vision = vision

    async def build(self, patient_id: str, message: str) -> Context:
        context = Context(current_time=datetime.now(UTC))

        async def fill(field: str, awaitable: Awaitable[Any]) -> None:
            try:
                setattr(context, field, await awaitable)
            except Exception:
                _log.warning("context provider for %r failed; using default", field, exc_info=True)

        tasks: list[Awaitable[None]] = []
        if self._profile:
            tasks.append(fill("patient_profile", self._profile.get_profile(patient_id)))
        if self._memory:
            tasks.append(fill("episodic_memory", self._memory.recall(patient_id, message)))
        if self._routines:
            tasks.append(fill("routines", self._routines.get_routines(patient_id)))
        if self._events:
            tasks.append(fill("recent_events", self._events.get_recent(patient_id)))
        if self._vision:
            tasks.append(fill("vision_context", self._vision.get_vision_context(patient_id)))
        if tasks:
            await asyncio.gather(*tasks)

        tz = context.patient_profile.get("tz") if context.patient_profile else None
        if tz:
            context.timezone = str(tz)
        return context
