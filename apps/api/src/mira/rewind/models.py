"""Moment storage: domain model + ORM row (§9 moments table)."""

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mira.db import Base
from mira.rewind.embeddings import EMBEDDING_DIM


class Moment(BaseModel):
    """One timestamped entry in the passive first-person memory log."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    patient_id: str
    ts: datetime
    kind: str = "activity"  # 'frame' | 'utterance' | 'activity'
    caption: str = ""
    transcript: str = ""
    media_url: str | None = None
    location: dict[str, Any] | None = None
    embedding: list[float] = Field(default_factory=list, repr=False)

    @property
    def text(self) -> str:
        return " ".join(part for part in (self.caption, self.transcript) if part)


class ScoredMoment(BaseModel):
    moment: Moment
    similarity: float


class MomentRow(Base):
    __tablename__ = "moments"
    __table_args__ = (Index("ix_moments_patient_ts", "patient_id", "ts"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str]
    caption: Mapped[str] = mapped_column(default="")
    transcript: Mapped[str] = mapped_column(default="")
    media_url: Mapped[str | None] = mapped_column(default=None)
    location: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
