import asyncio

import pytest

from contracts.cards import FamilyMember, LifeEvent, Medication, PatientCard, Routine
from mira.patients.models import PatientRecord
from mira.patients.repository import InMemoryPatientMemoryRepository
from mira.patients.service import PatientMemoryService


def make_card() -> PatientCard:
    return PatientCard(
        first_name="Margaret",
        age_range="70s",
        alzheimers_stage="early",
        conditions=["early-stage Alzheimer's disease"],
        family_members=[FamilyMember(name="Sarah", relation="daughter", details="lives nearby")],
        medications=[Medication(name="morning pills", schedule="with breakfast")],
        routines=[Routine(name="breakfast and pills", time_of_day="08:00")],
        preferences=["chamomile tea"],
        life_events=[LifeEvent(title="primary school teacher", period="1968-1998")],
    )


def make_service() -> tuple[PatientMemoryService, InMemoryPatientMemoryRepository]:
    repository = InMemoryPatientMemoryRepository()
    service = PatientMemoryService(repository)
    asyncio.run(
        service.register_patient(
            PatientRecord(id="p1", display_name="Margaret", tz="Europe/London"), make_card()
        )
    )
    return service, repository


def test_card_updates_are_append_only_latest_wins() -> None:
    service, repository = make_service()
    updated = make_card().model_copy(update={"preferences": ["peppermint tea"]})
    asyncio.run(service.update_card("p1", updated))
    assert repository.card_versions("p1") == 2
    card = asyncio.run(service.get_card("p1"))
    assert card is not None
    assert card.preferences == ["peppermint tea"]
    assert card.first_name == "Margaret"


def test_add_caregiver_note_appends_a_new_version() -> None:
    service, repository = make_service()
    asyncio.run(service.add_caregiver_note("p1", "Restless in the evenings this week", "Sarah"))
    assert repository.card_versions("p1") == 2
    card = asyncio.run(service.get_card("p1"))
    assert card is not None
    assert card.caregiver_notes[-1].text == "Restless in the evenings this week"
    assert card.caregiver_notes[-1].author == "Sarah"
    assert card.caregiver_notes[-1].created_at is not None


def test_add_caregiver_note_unknown_patient_raises() -> None:
    service, _ = make_service()
    with pytest.raises(ValueError, match="no card"):
        asyncio.run(service.add_caregiver_note("nope", "text"))


def test_profile_provider_derives_compact_profile() -> None:
    service, _ = make_service()
    profile = asyncio.run(service.get_profile("p1"))
    assert profile is not None
    assert profile["first_name"] == "Margaret"
    assert profile["alzheimers_stage"] == "early"
    assert profile["family"] == [
        {"name": "Sarah", "relation": "daughter", "details": "lives nearby"}
    ]
    assert profile["medications"][0]["schedule"] == "with breakfast"
    assert profile["life_events"] == ["primary school teacher (1968-1998)"]
    assert profile["tz"] == "Europe/London"
    assert "caregiver_notes" not in profile  # empty sections are dropped


def test_profile_provider_returns_none_for_unknown_patient() -> None:
    service, _ = make_service()
    assert asyncio.run(service.get_profile("unknown")) is None


def test_routines_provider() -> None:
    service, _ = make_service()
    routines = asyncio.run(service.get_routines("p1"))
    assert routines == [{"name": "breakfast and pills", "time_of_day": "08:00"}]
    assert asyncio.run(service.get_routines("unknown")) == []


def test_mutating_a_returned_card_does_not_leak_into_the_store() -> None:
    service, _ = make_service()
    card = asyncio.run(service.get_card("p1"))
    assert card is not None
    card.preferences.append("mutated")
    fresh = asyncio.run(service.get_card("p1"))
    assert fresh is not None
    assert fresh.preferences == ["chamomile tea"]
