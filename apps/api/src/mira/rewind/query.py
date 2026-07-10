"""Natural-language recall over moments; serves the Context Engine's episodic provider."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from mira.rewind.embeddings import Embedder
from mira.rewind.repository import RewindRepository


def parse_time_window(text: str, now: datetime) -> tuple[datetime | None, datetime | None]:
    """Crude NL time window from the question itself ('yesterday', 'this morning', ...).

    # ponytail: keyword windows cover the target questions; a date parser can
    # replace this if caregivers start asking about specific dates.
    """
    lowered = text.lower()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if "yesterday" in lowered:
        return day - timedelta(days=1), day
    if "this morning" in lowered:
        return day, day + timedelta(hours=12)
    if "last night" in lowered:
        return day - timedelta(days=1) + timedelta(hours=18), day + timedelta(hours=6)
    if "this week" in lowered:
        return day - timedelta(days=day.weekday()), None
    if "today" in lowered:
        return day, None
    return None, None


class RewindQueryService:
    """Implements the Context Engine's EpisodicMemoryProvider protocol."""

    def __init__(
        self,
        repository: RewindRepository,
        embedder: Embedder,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._repository = repository
        self._embedder = embedder
        self._clock = clock

    async def recall(self, patient_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
        since, until = parse_time_window(query, self._clock())
        [embedding] = await self._embedder.embed([query])
        matches = await self._repository.search(
            patient_id, embedding, limit=limit, since=since, until=until
        )
        results: list[dict[str, Any]] = []
        for match in matches:
            moment = match.moment
            entry: dict[str, Any] = {
                "time": moment.ts.isoformat(timespec="minutes"),
                "kind": moment.kind,
                "similarity": round(match.similarity, 3),
            }
            if moment.caption:
                entry["caption"] = moment.caption
            if moment.transcript:
                entry["transcript"] = moment.transcript
            if moment.location:
                entry["location"] = moment.location
            results.append(entry)
        return results
