"""Memory -> Context Engine -> planner: every turn automatically carries relevant memories."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import cast

from google import genai
from google.genai import types

from contracts.cards import FamilyMember, PatientCard, Routine
from mira.patients.models import PatientRecord
from mira.patients.repository import InMemoryPatientMemoryRepository
from mira.patients.service import PatientMemoryService
from mira.planner.agent import Planner
from mira.planner.context import ContextEngine
from mira.planner.tools.registry import discover_tools
from mira.rewind.embeddings import HashingEmbedder
from mira.rewind.ingest import RewindIngestor
from mira.rewind.query import RewindQueryService
from mira.rewind.repository import InMemoryRewindRepository
from tests.test_planner import FakeClient


def make_engine() -> ContextEngine:
    patients = PatientMemoryService(InMemoryPatientMemoryRepository())
    rewind_repo = InMemoryRewindRepository()
    embedder = HashingEmbedder()
    ingestor = RewindIngestor(rewind_repo, embedder)

    async def seed() -> None:
        await patients.register_patient(
            PatientRecord(id="p1", display_name="Margaret", tz="Europe/London"),
            PatientCard(
                first_name="Margaret",
                alzheimers_stage="early",
                family_members=[FamilyMember(name="Sarah", relation="daughter")],
                routines=[Routine(name="morning pills", time_of_day="08:00")],
            ),
        )
        await ingestor.record(
            "p1",
            caption="taking morning pills at the kitchen sink",
            ts=datetime.now(UTC) - timedelta(hours=1),
        )

    asyncio.run(seed())
    return ContextEngine(
        profile=patients,
        memory=RewindQueryService(rewind_repo, embedder),
        routines=patients,
    )


def test_context_engine_assembles_memory_into_context() -> None:
    context = asyncio.run(make_engine().build("p1", "Did I take my pills?"))
    assert context.patient_profile is not None
    assert context.patient_profile["first_name"] == "Margaret"
    assert context.timezone == "Europe/London"
    assert context.routines == [{"name": "morning pills", "time_of_day": "08:00"}]
    assert context.episodic_memory
    assert "pills" in context.episodic_memory[0]["caption"]
    rendered = context.render()
    assert "Margaret" in rendered and "kitchen sink" in rendered


def test_planner_prompt_automatically_includes_relevant_memories() -> None:
    client = FakeClient([[types.Part(text="Yes, you took them at the kitchen sink.")]])
    planner = Planner(
        client=cast(genai.Client, client),
        registry=discover_tools(),
        context_engine=make_engine(),
    )
    response = asyncio.run(planner.plan(message="Did I take my pills?", patient_id="p1"))
    assert response.response_text == "Yes, you took them at the kitchen sink."
    system = client.configs[0].system_instruction
    assert "Margaret" in system  # profile made it into the prompt
    assert "kitchen sink" in system  # episodic memory made it into the prompt
    assert "morning pills" in system  # routines made it into the prompt


def test_unknown_patient_yields_empty_but_valid_context() -> None:
    context = asyncio.run(make_engine().build("stranger", "hello"))
    assert context.patient_profile is None
    assert context.episodic_memory == []
    assert context.routines == []
    assert context.render().startswith("Current time:")
