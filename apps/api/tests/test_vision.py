"""Detector/localization mocks, Spatial Service, and planner integration — no GPU anywhere."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import cast

from google import genai
from google.genai import types

from mira.planner.agent import Planner
from mira.planner.context import ContextEngine
from mira.planner.tools.base import ToolServices, TurnContext
from mira.planner.tools.registry import discover_tools
from mira.vision.detector import BoundingBox, Detection, Frame, MockDetector
from mira.vision.localization import CameraPose, MockPoseEstimator
from mira.vision.repository import InMemorySceneGraphRepository
from mira.vision.scene_graph import Position
from mira.vision.spatial import SpatialService
from tests.test_planner import FakeClient

NOW = datetime(2026, 7, 9, 10, 0, tzinfo=UTC)
TURN = TurnContext(patient_id="p1")


def seeded_spatial() -> SpatialService:
    spatial = SpatialService(InMemorySceneGraphRepository())

    async def seed() -> None:
        await spatial.update_object_location(
            "p1",
            object_class="pill bottle",
            label="pills",
            aliases=["medication"],
            position=Position(x=2.0, y=0.9, z=1.0),
            room="kitchen",
            confidence=0.95,
            description="on the counter, next to the kettle",
            ts=NOW - timedelta(minutes=25),
        )
        await spatial.update_object_location(
            "p1",
            object_class="glasses",
            label="reading glasses",
            position=Position(x=5.0, y=0.5, z=3.0),
            room="living room",
            description="on the side table",
            ts=NOW - timedelta(minutes=40),
        )
        await spatial.update_object_location(
            "p1",
            object_class="keys",
            label="house keys",
            position=Position(x=8.0, y=1.0, z=0.5),
            room="hallway",
            description="in the bowl by the front door",
            ts=NOW - timedelta(hours=3),
        )

    asyncio.run(seed())
    return spatial


# --- detector + localization mocks -------------------------------------------


def frame() -> Frame:
    return Frame(image=b"\x89PNG-fake", ts=NOW)


def test_mock_detector_returns_scripted_detections_per_query() -> None:
    detection = Detection(
        object_class="keys",
        confidence=0.8,
        box=BoundingBox(x_min=0.1, y_min=0.2, x_max=0.3, y_max=0.4),
    )
    detector = MockDetector({"keys": [detection]})
    results = asyncio.run(detector.detect(frame(), ["keys", "pills"]))
    assert results == [detection]
    assert detector.calls == [["keys", "pills"]]


def test_mock_pose_estimator_scripted_then_default() -> None:
    scripted = CameraPose(position=Position(x=1, y=1.6, z=1), room="bedroom", ts=NOW)
    default = CameraPose(position=Position(x=0, y=1.6, z=0), room="hallway", ts=NOW)
    estimator = MockPoseEstimator(poses=[scripted, None], default=default)
    assert asyncio.run(estimator.estimate(frame())) == scripted
    assert asyncio.run(estimator.estimate(frame())) is None
    assert asyncio.run(estimator.estimate(frame())) == default


# --- spatial service -----------------------------------------------------------


def test_find_object_answers_the_three_demo_questions() -> None:
    spatial = seeded_spatial()
    for query, room in (("pills", "kitchen"), ("glasses", "living room"), ("keys", "hallway")):
        found = asyncio.run(spatial.find_object("p1", query))
        assert found is not None, query
        assert found.room == room


def test_find_nearest_and_objects_in_room() -> None:
    spatial = seeded_spatial()
    nearest = asyncio.run(spatial.find_nearest_object("p1", Position(x=4.8, y=0.6, z=2.8)))
    assert nearest is not None and nearest.label == "reading glasses"
    kitchen = asyncio.run(spatial.find_objects_in_room("p1", "kitchen"))
    assert [obj.label for obj in kitchen] == ["pills"]


def test_update_object_location_persists_across_service_instances() -> None:
    repository = InMemorySceneGraphRepository()
    writer = SpatialService(repository)
    asyncio.run(
        writer.update_object_location(
            "p1", label="pills", position=Position(x=1, y=1, z=1), room="bedroom", ts=NOW
        )
    )
    reader = SpatialService(repository)
    found = asyncio.run(reader.find_object("p1", "pills"))
    assert found is not None and found.room == "bedroom"
    assert len(found.history) == 1


def test_unknown_object_and_unknown_patient() -> None:
    spatial = seeded_spatial()
    assert asyncio.run(spatial.find_object("p1", "umbrella")) is None
    assert asyncio.run(spatial.find_object("stranger", "pills")) is None
    assert asyncio.run(spatial.get_vision_context("stranger")) is None


def test_detection_plus_pose_updates_the_graph() -> None:
    """The future pipeline path: detector + pose estimator feed the graph through
    the same update_object_location seam — nothing in the planner changes."""
    spatial = seeded_spatial()
    detector = MockDetector(
        {
            "keys": [
                Detection(
                    object_class="keys",
                    confidence=0.82,
                    box=BoundingBox(x_min=0.4, y_min=0.5, x_max=0.5, y_max=0.6),
                    position=Position(x=3.1, y=0.4, z=4.0),  # from depth backprojection later
                )
            ]
        }
    )
    estimator = MockPoseEstimator(
        default=CameraPose(position=Position(x=3.0, y=1.6, z=3.8), room="bedroom", ts=NOW)
    )

    async def perceive() -> None:
        pose = await estimator.estimate(frame())
        assert pose is not None
        await spatial.update_wearer_pose("p1", pose)
        for detection in await detector.detect(frame(), ["keys"]):
            await spatial.update_object_location(
                "p1",
                object_class=detection.object_class,
                position=detection.position or pose.position,
                room=pose.room,
                confidence=detection.confidence,
                ts=NOW,
            )

    asyncio.run(perceive())
    keys = asyncio.run(spatial.find_object("p1", "keys"))
    assert keys is not None
    assert keys.room == "bedroom"
    assert keys.history[-2].room == "hallway"  # movement history kept


# --- vision context -------------------------------------------------------------


def test_vision_context_has_current_room_and_nearby_objects() -> None:
    spatial = seeded_spatial()
    asyncio.run(
        spatial.update_wearer_pose(
            "p1", CameraPose(position=Position(x=4.5, y=1.6, z=2.5), room="living room", ts=NOW)
        )
    )
    context = asyncio.run(spatial.get_vision_context("p1"))
    assert context is not None
    assert context["current_room"] == "living room"
    assert [obj["label"] for obj in context["nearby_objects"]][0] == "reading glasses"
    assert all("distance_m" in obj for obj in context["nearby_objects"])
    assert "kitchen" in context["rooms"]


def test_vision_context_without_pose_falls_back_to_recently_seen() -> None:
    spatial = seeded_spatial()
    context = asyncio.run(spatial.get_vision_context("p1"))
    assert context is not None
    assert "current_room" not in context
    assert context["recently_seen_objects"][0]["label"] == "pills"  # most recent first


# --- planner integration ---------------------------------------------------------


def test_find_object_tool_uses_the_scene_graph() -> None:
    registry = discover_tools(services=ToolServices(spatial=seeded_spatial()))
    result = asyncio.run(registry.call("find_object", {"object_name": "pills"}, TURN))
    assert result.ok
    assert result.data["found"] is True
    assert result.data["location"] == {
        "room": "kitchen",
        "description": "on the counter, next to the kettle",
    }
    missing = asyncio.run(registry.call("find_object", {"object_name": "umbrella"}, TURN))
    assert missing.ok and missing.data["found"] is False


def test_find_object_tool_without_spatial_service_errors_cleanly() -> None:
    registry = discover_tools(services=ToolServices())
    result = asyncio.run(registry.call("find_object", {"object_name": "pills"}, TURN))
    assert not result.ok
    assert "spatial service" in (result.error or "")


def test_planner_answers_where_questions_from_scene_graph_data() -> None:
    spatial = seeded_spatial()
    client = FakeClient(
        [
            [types.Part.from_function_call(name="find_object", args={"object_name": "pills"})],
            [types.Part(text="Your pills are on the kitchen counter, next to the kettle.")],
        ]
    )
    asyncio.run(
        spatial.update_wearer_pose(
            "p1", CameraPose(position=Position(x=4.5, y=1.6, z=2.5), room="living room", ts=NOW)
        )
    )
    planner = Planner(
        client=cast(genai.Client, client),
        registry=discover_tools(services=ToolServices(spatial=spatial)),
        context_engine=ContextEngine(vision=spatial),
    )
    response = asyncio.run(planner.plan(message="Where are my pills?", patient_id="p1"))
    invocation = response.tools_called[0]
    assert invocation.tool == "find_object" and invocation.ok
    assert invocation.result is not None
    assert invocation.result["location"]["room"] == "kitchen"  # scene graph, not canned data
    assert response.response_text.startswith("Your pills are on the kitchen counter")
    # vision context was injected into the prompt automatically
    system = client.configs[0].system_instruction
    assert "living room" in system and "nearby_objects" in system
