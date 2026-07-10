"""Repository layer for episodic memory: protocol + pgvector + in-memory cosine."""

import math
import uuid
from datetime import datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mira.rewind.models import Moment, MomentRow, ScoredMoment


class RewindRepository(Protocol):
    async def add(self, moment: Moment) -> None: ...

    async def search(
        self,
        patient_id: str,
        embedding: list[float],
        *,
        limit: int = 5,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[ScoredMoment]: ...


class SqlRewindRepository:
    """Postgres + pgvector cosine search over moments."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def add(self, moment: Moment) -> None:
        async with self._sessions() as session, session.begin():
            session.add(
                MomentRow(
                    id=uuid.UUID(moment.id),
                    patient_id=uuid.UUID(moment.patient_id),
                    ts=moment.ts,
                    kind=moment.kind,
                    caption=moment.caption,
                    transcript=moment.transcript,
                    media_url=moment.media_url,
                    location=moment.location,
                    embedding=moment.embedding,
                )
            )

    async def search(
        self,
        patient_id: str,
        embedding: list[float],
        *,
        limit: int = 5,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[ScoredMoment]:
        distance = MomentRow.embedding.cosine_distance(embedding).label("distance")
        stmt = select(MomentRow, distance).where(MomentRow.patient_id == uuid.UUID(patient_id))
        if since is not None:
            stmt = stmt.where(MomentRow.ts >= since)
        if until is not None:
            stmt = stmt.where(MomentRow.ts < until)
        stmt = stmt.order_by(distance).limit(limit)
        async with self._sessions() as session:
            rows = (await session.execute(stmt)).all()
        return [
            ScoredMoment(moment=_to_domain(row), similarity=1.0 - float(dist)) for row, dist in rows
        ]


def _to_domain(row: MomentRow) -> Moment:
    return Moment(
        id=str(row.id),
        patient_id=str(row.patient_id),
        ts=row.ts,
        kind=row.kind,
        caption=row.caption,
        transcript=row.transcript,
        media_url=row.media_url,
        location=row.location,
        embedding=list(row.embedding),
    )


class InMemoryRewindRepository:
    """Dev/test store: same contract, cosine similarity in Python."""

    def __init__(self) -> None:
        self._moments: dict[str, list[Moment]] = {}

    async def add(self, moment: Moment) -> None:
        self._moments.setdefault(moment.patient_id, []).append(moment.model_copy(deep=True))

    async def search(
        self,
        patient_id: str,
        embedding: list[float],
        *,
        limit: int = 5,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[ScoredMoment]:
        candidates = [
            moment
            for moment in self._moments.get(patient_id, [])
            if (since is None or moment.ts >= since) and (until is None or moment.ts < until)
        ]
        scored = [
            ScoredMoment(moment=m, similarity=_cosine(embedding, m.embedding)) for m in candidates
        ]
        scored.sort(key=lambda s: s.similarity, reverse=True)
        return scored[:limit]


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0
