from datetime import UTC, datetime, timedelta

import pytest

from mira.vision.scene_graph import MAX_HISTORY, Position, SceneGraph

NOW = datetime(2026, 7, 9, 10, 0, tzinfo=UTC)


def seeded_graph() -> SceneGraph:
    graph = SceneGraph(patient_id="p1")
    graph.record_sighting(
        object_class="pill bottle",
        label="pills",
        aliases=["medication", "meds"],
        position=Position(x=2.0, y=0.9, z=1.0),
        room="kitchen",
        confidence=0.95,
        ts=NOW - timedelta(minutes=25),
        description="next to the kettle",
    )
    graph.record_sighting(
        object_class="glasses",
        label="reading glasses",
        aliases=["spectacles"],
        position=Position(x=5.0, y=0.5, z=3.0),
        room="living room",
        ts=NOW - timedelta(minutes=40),
    )
    graph.record_sighting(
        object_class="keys",
        label="house keys",
        position=Position(x=8.0, y=1.0, z=0.5),
        room="hallway",
        ts=NOW - timedelta(hours=3),
    )
    return graph


def test_find_matches_label_alias_class_and_plurals() -> None:
    graph = seeded_graph()
    assert graph.find("pills")[0].label == "pills"
    assert graph.find("pill")[0].label == "pills"  # plural fold
    assert graph.find("my medication")[0].label == "pills"  # alias
    assert graph.find("spectacles")[0].label == "reading glasses"
    assert graph.find("keys")[0].label == "house keys"
    assert graph.find("umbrella") == []


def test_find_ranks_stronger_token_overlap_first() -> None:
    graph = seeded_graph()
    graph.record_sighting(
        object_class="bottle",
        label="water bottle",
        position=Position(x=1.0, y=1.0, z=1.0),
        room="kitchen",
        ts=NOW,
    )
    # "pill bottle" overlaps 2 tokens with pills (class) vs 1 with water bottle
    assert graph.find("pill bottle")[0].label == "pills"


def test_rooms_contain_objects() -> None:
    graph = seeded_graph()
    assert set(graph.rooms) == {"kitchen", "living room", "hallway"}
    assert [obj.label for obj in graph.in_room("kitchen")] == ["pills"]
    assert graph.in_room("bedroom") == []


def test_record_sighting_moves_object_and_keeps_history() -> None:
    graph = seeded_graph()
    moved = graph.record_sighting(
        label="pills",
        position=Position(x=6.0, y=0.5, z=3.2),
        room="living room",
        confidence=0.8,
        ts=NOW,
    )
    assert moved.room == "living room"
    assert moved.last_seen == NOW
    assert len(moved.history) == 2
    assert moved.history[0].room == "kitchen"  # where it used to be
    assert moved.history[1].room == "living room"
    assert graph.in_room("kitchen") == []
    assert moved.description == "next to the kettle"  # sticky until re-described
    assert len(graph.find("pills")) == 1  # updated, not duplicated


def test_record_sighting_by_object_id() -> None:
    graph = seeded_graph()
    keys = graph.find("keys")[0]
    updated = graph.record_sighting(
        object_id=keys.id, position=Position(x=2.5, y=0.9, z=1.1), room="kitchen", ts=NOW
    )
    assert updated.id == keys.id
    assert updated.room == "kitchen"


def test_history_is_capped() -> None:
    graph = seeded_graph()
    for i in range(MAX_HISTORY + 10):
        graph.record_sighting(
            label="pills",
            position=Position(x=float(i), y=0.0, z=0.0),
            room="kitchen",
            ts=NOW + timedelta(minutes=i),
        )
    assert len(graph.find("pills")[0].history) == MAX_HISTORY


def test_record_sighting_requires_an_identity() -> None:
    with pytest.raises(ValueError, match="object_id, label, or object_class"):
        SceneGraph(patient_id="p1").record_sighting(
            position=Position(x=0, y=0, z=0), room="kitchen"
        )


def test_nearest_object_with_and_without_query() -> None:
    graph = seeded_graph()
    by_the_couch = Position(x=4.8, y=0.6, z=2.8)
    nearest = graph.nearest(by_the_couch)
    assert nearest is not None and nearest.label == "reading glasses"
    nearest_pills = graph.nearest(by_the_couch, query="pills")
    assert nearest_pills is not None and nearest_pills.label == "pills"
    glasses = graph.find("glasses")[0]
    second = graph.nearest(by_the_couch, exclude=frozenset({glasses.id}))
    assert second is not None and second.label == "pills"
    assert SceneGraph(patient_id="p1").nearest(by_the_couch) is None


def test_json_roundtrip_uses_class_alias() -> None:
    graph = seeded_graph()
    payload = graph.model_dump(mode="json", by_alias=True)
    first_object = next(iter(payload["objects"].values()))
    assert "class" in first_object and "object_class" not in first_object
    restored = SceneGraph.model_validate(payload)
    assert restored == graph
