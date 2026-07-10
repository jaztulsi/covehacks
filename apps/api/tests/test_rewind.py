import asyncio
import math
from datetime import UTC, datetime, timedelta

import pytest

from mira.rewind.embeddings import EMBEDDING_DIM, HashingEmbedder
from mira.rewind.ingest import RewindIngestor
from mira.rewind.query import RewindQueryService, parse_time_window
from mira.rewind.repository import InMemoryRewindRepository, _cosine

NOW = datetime(2026, 7, 9, 10, 0, tzinfo=UTC)  # fixed clock: 10:00 UTC


def embed(text: str) -> list[float]:
    return asyncio.run(HashingEmbedder().embed([text]))[0]


# --- embeddings --------------------------------------------------------------


def test_hashing_embedder_is_deterministic_and_normalized() -> None:
    first, second = embed("taking the morning pills"), embed("taking the morning pills")
    assert first == second
    assert len(first) == EMBEDDING_DIM
    assert math.isclose(math.sqrt(sum(v * v for v in first)), 1.0, rel_tol=1e-9)


def test_hashing_embedder_scores_related_text_higher() -> None:
    query = embed("Did I take my pills?")
    related = embed("taking morning pills from the pill organizer")
    unrelated = embed("watering the garden roses")
    assert _cosine(query, related) > _cosine(query, unrelated)


def test_hashing_embedder_folds_plurals() -> None:
    assert _cosine(embed("pills"), embed("pill")) > 0.99


# --- time windows -------------------------------------------------------------


def test_parse_time_window_cases() -> None:
    day = NOW.replace(hour=0, minute=0)
    assert parse_time_window("Who visited me yesterday?", NOW) == (day - timedelta(days=1), day)
    assert parse_time_window("Did I take my pills this morning?", NOW) == (
        day,
        day + timedelta(hours=12),
    )
    assert parse_time_window("what did I do today", NOW) == (day, None)
    assert parse_time_window("did I lock the door last night", NOW) == (
        day - timedelta(hours=6),
        day + timedelta(hours=6),
    )
    assert parse_time_window("Where did I leave my glasses?", NOW) == (None, None)


# --- ingest + recall ----------------------------------------------------------


def make_rewind() -> tuple[RewindIngestor, RewindQueryService]:
    repository = InMemoryRewindRepository()
    embedder = HashingEmbedder()
    ingestor = RewindIngestor(repository, embedder)
    query = RewindQueryService(repository, embedder, clock=lambda: NOW)
    return ingestor, query


def seed(ingestor: RewindIngestor) -> None:
    async def run() -> None:
        await ingestor.record(
            "p1",
            caption="taking morning pills from the blue pill organizer at the kitchen sink",
            ts=NOW.replace(hour=8, minute=15),
            location={"room": "kitchen"},
        )
        await ingestor.record(
            "p1",
            caption="putting reading glasses down on the side table",
            kind="frame",
            ts=NOW - timedelta(minutes=40),
            location={"room": "living room"},
        )
        await ingestor.record(
            "p1",
            caption="Sarah visited and had tea in the afternoon",
            ts=NOW - timedelta(days=1, hours=-5),  # yesterday 15:00
            location={"room": "living room"},
        )

    asyncio.run(run())


def test_did_i_take_my_pills() -> None:
    ingestor, query = make_rewind()
    seed(ingestor)
    results = asyncio.run(query.recall("p1", "Did I take my pills this morning?"))
    assert results
    assert "pill" in results[0]["caption"]
    assert results[0]["time"].startswith("2026-07-09T08:15")
    assert results[0]["location"] == {"room": "kitchen"}
    # 'this morning' window excludes yesterday's visit
    assert all("visited" not in r.get("caption", "") for r in results)


def test_where_did_i_leave_my_glasses() -> None:
    ingestor, query = make_rewind()
    seed(ingestor)
    results = asyncio.run(query.recall("p1", "Where did I leave my glasses?"))
    assert "glasses" in results[0]["caption"]
    assert results[0]["location"] == {"room": "living room"}


def test_who_visited_me_yesterday() -> None:
    ingestor, query = make_rewind()
    seed(ingestor)
    results = asyncio.run(query.recall("p1", "Who visited me yesterday?"))
    assert len(results) == 1  # time window keeps only yesterday's moments
    assert "Sarah visited" in results[0]["caption"]


def test_results_are_ranked_by_similarity() -> None:
    ingestor, query = make_rewind()
    seed(ingestor)
    results = asyncio.run(query.recall("p1", "reading glasses side table"))
    similarities = [r["similarity"] for r in results]
    assert similarities == sorted(similarities, reverse=True)
    assert "glasses" in results[0]["caption"]


def test_moments_are_isolated_per_patient() -> None:
    ingestor, query = make_rewind()
    seed(ingestor)
    assert asyncio.run(query.recall("p2", "Did I take my pills?")) == []


def test_record_requires_text() -> None:
    ingestor, _ = make_rewind()
    with pytest.raises(ValueError, match="caption or a transcript"):
        asyncio.run(ingestor.record("p1"))


def test_record_stores_transcript_moments() -> None:
    ingestor, query = make_rewind()

    async def run() -> list[dict[str, object]]:
        await ingestor.record(
            "p1",
            transcript="I already fed the cat this morning",
            kind="utterance",
            ts=NOW.replace(hour=9, minute=0),
        )
        return await query.recall("p1", "did I feed the cat")

    results = asyncio.run(run())
    assert results[0]["transcript"] == "I already fed the cat this morning"
    assert results[0]["kind"] == "utterance"
