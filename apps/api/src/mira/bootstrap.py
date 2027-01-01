"""Composition root: repos, services, context engine, and the planner — wired from settings.

With MIRA_DATABASE_URL set, storage is Postgres (+pgvector). Without it, in-memory
stores keep the whole stack runnable offline, seeded with a demo patient in dev.
"""

import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from google import genai
from sqlalchemy.ext.asyncio import AsyncEngine

from contracts.cards import FamilyMember, LifeEvent, Medication, PatientCard, Routine
from mira.config import Settings
from mira.db import create_engine, create_session_factory
from mira.patients.memory import InMemoryPatientMemoryRepository
from mira.patients.models import PatientRecord
from mira.patients.repository import PatientMemoryRepository
from mira.patients.service import PatientMemoryService
from mira.patients.sql import SqlPatientMemoryRepository
from mira.planner.agent import Planner
from mira.planner.context import ContextEngine
from mira.planner.observability import LoggingObserver
from mira.planner.tools.base import ToolServices
from mira.planner.tools.registry import discover_tools
from mira.rewind.embeddings import Embedder, GeminiEmbedder, HashingEmbedder
from mira.rewind.ingest import RewindIngestor
from mira.rewind.query import RewindQueryService
from mira.rewind.repository import (
    InMemoryRewindRepository,
    RewindRepository,
    SqlRewindRepository,
)
from mira.vision.localization import CameraPose
from mira.vision.repository import (
    InMemorySceneGraphRepository,
    SceneGraphRepository,
    SqlSceneGraphRepository,
)
from mira.vision.scene_graph import Position
from mira.vision.spatial import SpatialService

_log = logging.getLogger(__name__)

DEMO_PATIENT_ID = "demo-patient"


@dataclass
class AppComponents:
    planner: Planner
    patients: PatientMemoryService
    rewind_ingestor: RewindIngestor
    rewind_query: RewindQueryService
    spatial: SpatialService
    db_engine: AsyncEngine | None


async def bootstrap(settings: Settings) -> AppComponents:
    client = make_gemini_client(settings)

    db_engine: AsyncEngine | None = None
    patients_repo: PatientMemoryRepository
    rewind_repo: RewindRepository
    scene_repo: SceneGraphRepository
    if settings.database_url:
        db_engine = create_engine(settings.database_url)
        sessions = create_session_factory(db_engine)
        patients_repo = SqlPatientMemoryRepository(sessions)
        rewind_repo = SqlRewindRepository(sessions)
        scene_repo = SqlSceneGraphRepository(sessions)
    else:
        _log.warning("no MIRA_DATABASE_URL configured; using in-memory stores")
        patients_repo = InMemoryPatientMemoryRepository()
        rewind_repo = InMemoryRewindRepository()
        scene_repo = InMemorySceneGraphRepository()

    embedder: Embedder = GeminiEmbedder(client) if client else HashingEmbedder()
    patients = PatientMemoryService(patients_repo)
    rewind_ingestor = RewindIngestor(rewind_repo, embedder)
    rewind_query = RewindQueryService(rewind_repo, embedder)
    spatial = SpatialService(scene_repo)

    context_engine = ContextEngine(
        profile=patients, memory=rewind_query, routines=patients, vision=spatial
    )
    planner = Planner(
        client=client,
        registry=discover_tools(services=ToolServices(spatial=spatial)),
        context_engine=context_engine,
        observers=(LoggingObserver(),),
        model=settings.gemini_model,
        max_tool_rounds=settings.planner_max_tool_rounds,
    )

    if settings.env == "dev" and not settings.database_url:
        await _seed_demo(patients, rewind_ingestor)
        await _seed_scene(spatial)

    return AppComponents(
        planner=planner,
        patients=patients,
        rewind_ingestor=rewind_ingestor,
        rewind_query=rewind_query,
        spatial=spatial,
        db_engine=db_engine,
    )


def make_gemini_client(settings: Settings) -> genai.Client | None:
    if settings.gemini_api_key:
        return genai.Client(api_key=settings.gemini_api_key)
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return genai.Client()
    _log.warning("no Gemini API key configured; planner will return fallback responses")
    return None


async def _seed_demo(patients: PatientMemoryService, ingestor: RewindIngestor) -> None:
    """Dev fixture so context assembly is demonstrable offline (matches the mock tools)."""
    await patients.register_patient(
        PatientRecord(id=DEMO_PATIENT_ID, display_name="Margaret", tz="UTC"),
        PatientCard(
            first_name="Margaret",
            age_range="70s",
            alzheimers_stage="early",
            conditions=["early-stage Alzheimer's disease"],
            family_members=[
                FamilyMember(
                    name="Sarah", relation="daughter", details="adult, lives nearby, visits Sundays"
                )
            ],
            medications=[
                Medication(name="morning pills", schedule="with breakfast, blue pill organizer")
            ],
            routines=[
                Routine(name="breakfast and morning pills", time_of_day="08:00"),
                Routine(name="afternoon tea", time_of_day="15:00"),
            ],
            preferences=["chamomile tea", "looking at family photos", "classical radio"],
            life_events=[LifeEvent(title="worked as a primary school teacher", period="1968-1998")],
        ),
        source="seed",
    )
    now = datetime.now(UTC)
    await ingestor.record(
        DEMO_PATIENT_ID,
        caption="taking morning pills from the blue pill organizer at the kitchen sink",
        ts=now - timedelta(hours=2),
        location={"room": "kitchen"},
    )
    await ingestor.record(
        DEMO_PATIENT_ID,
        caption="putting reading glasses down on the side table in the living room",
        kind="frame",
        ts=now - timedelta(minutes=40),
        location={"room": "living room"},
    )
    await ingestor.record(
        DEMO_PATIENT_ID,
        caption="Sarah visited and had tea with Margaret",
        ts=now - timedelta(days=1),
        location={"room": "living room"},
    )


async def _seed_scene(spatial: SpatialService) -> None:
    """Demo scene graph: the home the mock walkthrough would have produced."""
    now = datetime.now(UTC)
    await spatial.update_object_location(
        DEMO_PATIENT_ID,
        object_class="pill bottle",
        label="pills",
        aliases=["medication", "meds", "pill organizer"],
        position=Position(x=2.0, y=0.9, z=1.0),
        room="kitchen",
        confidence=0.95,
        description="on the counter, next to the kettle",
        ts=now - timedelta(minutes=25),
    )
    await spatial.update_object_location(
        DEMO_PATIENT_ID,
        object_class="glasses",
        label="reading glasses",
        aliases=["spectacles"],
        position=Position(x=5.0, y=0.5, z=3.0),
        room="living room",
        confidence=0.9,
        description="on the side table, next to the armchair",
        ts=now - timedelta(minutes=40),
    )
    await spatial.update_object_location(
        DEMO_PATIENT_ID,
        object_class="keys",
        label="house keys",
        aliases=["keychain"],
        position=Position(x=8.0, y=1.0, z=0.5),
        room="hallway",
        confidence=0.88,
        description="in the bowl by the front door",
        ts=now - timedelta(hours=3),
    )
    await spatial.update_wearer_pose(
        DEMO_PATIENT_ID,
        CameraPose(position=Position(x=4.5, y=1.6, z=2.5), room="living room", ts=now),
    )
