"""Facade over long-term patient memory (§5: other modules go through service.py).

Also implements the Context Engine's profile and routines providers, so every
planner turn automatically carries who this person is.
"""

from datetime import UTC, datetime
from typing import Any

from contracts.cards import CaregiverNote, PatientCard
from mira.patients.models import PatientRecord
from mira.patients.repository import PatientMemoryRepository


class PatientMemoryService:
    def __init__(self, repository: PatientMemoryRepository) -> None:
        self._repository = repository

    async def register_patient(
        self, record: PatientRecord, card: PatientCard, source: str = "api"
    ) -> None:
        await self._repository.save_patient(record)
        await self._repository.append_card(record.id, card, source)

    async def get_card(self, patient_id: str) -> PatientCard | None:
        return await self._repository.get_latest_card(patient_id)

    async def update_card(self, patient_id: str, card: PatientCard, source: str = "api") -> None:
        """Append a new card version; history is never rewritten."""
        await self._repository.append_card(patient_id, card, source)

    async def add_caregiver_note(self, patient_id: str, text: str, author: str = "") -> None:
        card = await self._repository.get_latest_card(patient_id)
        if card is None:
            raise ValueError(f"no card for patient {patient_id!r}")
        card.caregiver_notes.append(
            CaregiverNote(text=text, author=author, created_at=datetime.now(UTC))
        )
        await self._repository.append_card(patient_id, card, source="caregiver_note")

    # --- Context Engine providers (mira.planner.context protocols) ----------

    async def get_profile(self, patient_id: str) -> dict[str, Any] | None:
        card = await self._repository.get_latest_card(patient_id)
        if card is None:
            return None
        patient = await self._repository.get_patient(patient_id)
        profile: dict[str, Any] = {
            "first_name": card.first_name,
            "age_range": card.age_range,
            "alzheimers_stage": card.alzheimers_stage,
            "conditions": card.conditions,
            "preferences": card.preferences,
            "family": [
                {"name": m.name, "relation": m.relation, "details": m.details}
                for m in card.family_members
            ],
            "medications": [
                {"name": m.name, "dosage": m.dosage, "schedule": m.schedule}
                for m in card.medications
            ],
            "life_events": [
                f"{e.title} ({e.period})" if e.period else e.title for e in card.life_events
            ],
            "caregiver_notes": [n.text for n in card.caregiver_notes[-3:]],
        }
        if patient is not None:
            profile["tz"] = patient.tz
        return {key: value for key, value in profile.items() if value}

    async def get_routines(self, patient_id: str) -> list[dict[str, Any]]:
        card = await self._repository.get_latest_card(patient_id)
        if card is None:
            return []
        return [
            {key: value for key, value in routine.model_dump().items() if value}
            for routine in card.routines
        ]
