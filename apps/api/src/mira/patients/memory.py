"""In-memory patient memory repository (dev/tests) — same contract as sql.py."""

from contracts.cards import PatientCard
from mira.patients.models import PatientRecord


class InMemoryPatientMemoryRepository:
    def __init__(self) -> None:
        self._patients: dict[str, PatientRecord] = {}
        self._cards: dict[str, list[PatientCard]] = {}

    async def get_patient(self, patient_id: str) -> PatientRecord | None:
        return self._patients.get(patient_id)

    async def save_patient(self, record: PatientRecord) -> None:
        self._patients[record.id] = record.model_copy(deep=True)

    async def get_latest_card(self, patient_id: str) -> PatientCard | None:
        cards = self._cards.get(patient_id)
        return cards[-1].model_copy(deep=True) if cards else None

    async def append_card(self, patient_id: str, card: PatientCard, source: str = "api") -> None:
        self._cards.setdefault(patient_id, []).append(card.model_copy(deep=True))

    def card_versions(self, patient_id: str) -> int:
        """Test/inspection helper — not part of the repository protocol."""
        return len(self._cards.get(patient_id, []))
