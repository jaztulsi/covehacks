"""Postgres patient memory: ORM rows + repository (append-only cards; latest wins — §9)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from contracts.cards import CARD_SCHEMA_VERSION, PatientCard
from mira.db import Base
from mira.patients.models import PatientRecord


class PatientRow(Base):
    __tablename__ = "patients"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str]
    home_id: Mapped[str | None] = mapped_column(default=None)
    tz: Mapped[str] = mapped_column(default="UTC")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PatientCardRow(Base):
    __tablename__ = "patient_cards"
    __table_args__ = (Index("ix_patient_cards_patient_created", "patient_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"))
    card_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    schema_version: Mapped[int]
    source: Mapped[str] = mapped_column(default="api")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SqlPatientMemoryRepository:
    """Postgres-backed. Cards are append-only rows; the latest one wins."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def get_patient(self, patient_id: str) -> PatientRecord | None:
        async with self._sessions() as session:
            row = await session.get(PatientRow, uuid.UUID(patient_id))
            if row is None:
                return None
            return PatientRecord(id=str(row.id), display_name=row.display_name, tz=row.tz)

    async def save_patient(self, record: PatientRecord) -> None:
        async with self._sessions() as session, session.begin():
            row = await session.get(PatientRow, uuid.UUID(record.id))
            if row is None:
                session.add(
                    PatientRow(
                        id=uuid.UUID(record.id), display_name=record.display_name, tz=record.tz
                    )
                )
            else:
                row.display_name = record.display_name
                row.tz = record.tz

    async def get_latest_card(self, patient_id: str) -> PatientCard | None:
        async with self._sessions() as session:
            stmt = (
                select(PatientCardRow)
                .where(PatientCardRow.patient_id == uuid.UUID(patient_id))
                .order_by(PatientCardRow.created_at.desc())
                .limit(1)
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            return PatientCard.model_validate(row.card_json) if row else None

    async def append_card(self, patient_id: str, card: PatientCard, source: str = "api") -> None:
        async with self._sessions() as session, session.begin():
            session.add(
                PatientCardRow(
                    patient_id=uuid.UUID(patient_id),
                    card_json=card.model_dump(mode="json"),
                    schema_version=CARD_SCHEMA_VERSION,
                    source=source,
                )
            )
