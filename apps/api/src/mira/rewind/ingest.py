"""Frame/transcript -> captioned, embedded moments.

Vision and voice will call record() when they land; nothing here depends on them.
"""

from datetime import UTC, datetime
from typing import Any

from mira.rewind.embeddings import Embedder
from mira.rewind.models import Moment
from mira.rewind.repository import RewindRepository


class RewindIngestor:
    def __init__(self, repository: RewindRepository, embedder: Embedder) -> None:
        self._repository = repository
        self._embedder = embedder

    async def record(
        self,
        patient_id: str,
        *,
        caption: str = "",
        transcript: str = "",
        kind: str = "activity",
        ts: datetime | None = None,
        location: dict[str, Any] | None = None,
        media_url: str | None = None,
    ) -> Moment:
        text = " ".join(part for part in (caption, transcript) if part).strip()
        if not text:
            raise ValueError("a moment needs a caption or a transcript")
        [embedding] = await self._embedder.embed([text])
        moment = Moment(
            patient_id=patient_id,
            ts=ts or datetime.now(UTC),
            kind=kind,
            caption=caption,
            transcript=transcript,
            media_url=media_url,
            location=location,
            embedding=embedding,
        )
        await self._repository.add(moment)
        return moment
