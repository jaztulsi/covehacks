"""Scene graph persistence: protocol + Postgres (one live doc per patient) + in-memory."""

import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from mira.db import Base
from mira.vision.scene_graph import SceneGraph


class SceneGraphRow(Base):
    __tablename__ = "scene_graphs"

    patient_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    graph_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SceneGraphRepository(Protocol):
    async def load(self, patient_id: str) -> SceneGraph | None: ...
    async def save(self, graph: SceneGraph) -> None: ...


class SqlSceneGraphRepository:
    """One live graph per patient, upserted in place.

    # ponytail: versioned `scenes` rows (§9) arrive with the mapping pipeline;
    # this is the continuously-updated working copy.
    """

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def load(self, patient_id: str) -> SceneGraph | None:
        async with self._sessions() as session:
            row = await session.get(SceneGraphRow, uuid.UUID(patient_id))
            return SceneGraph.model_validate(row.graph_json) if row else None

    async def save(self, graph: SceneGraph) -> None:
        payload = graph.model_dump(mode="json", by_alias=True)
        now = datetime.now(UTC)
        stmt = insert(SceneGraphRow).values(
            patient_id=uuid.UUID(graph.patient_id), graph_json=payload, updated_at=now
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[SceneGraphRow.patient_id],
            set_={"graph_json": payload, "updated_at": now},
        )
        async with self._sessions() as session, session.begin():
            await session.execute(stmt)


class InMemorySceneGraphRepository:
    """Dev/test store with the same contract as the SQL repository."""

    def __init__(self) -> None:
        self._graphs: dict[str, SceneGraph] = {}

    async def load(self, patient_id: str) -> SceneGraph | None:
        graph = self._graphs.get(patient_id)
        return graph.model_copy(deep=True) if graph else None

    async def save(self, graph: SceneGraph) -> None:
        self._graphs[graph.patient_id] = graph.model_copy(deep=True)
