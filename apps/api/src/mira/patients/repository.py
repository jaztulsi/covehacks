"""Repository interface for long-term patient memory.

Implementations: sql.py (Postgres) and memory.py (dev/tests). Only those
modules may import SQLAlchemy/database machinery.
"""

from typing import Protocol

from contracts.cards import PatientCard
from mira.patients.models import PatientRecord


class PatientMemoryRepository(Protocol):
    async def get_patient(self, patient_id: str) -> PatientRecord | None: ...
    async def save_patient(self, record: PatientRecord) -> None: ...
    async def get_latest_card(self, patient_id: str) -> PatientCard | None: ...
    async def append_card(
        self, patient_id: str, card: PatientCard, source: str = "api"
    ) -> None: ...
