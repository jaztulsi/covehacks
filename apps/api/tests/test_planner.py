import asyncio
from types import SimpleNamespace
from typing import Any, cast

from google import genai
from google.genai import types

from mira.planner import safety
from mira.planner.agent import Completed, Planner, PlannerEvent, TextDelta
from mira.planner.context import ContextEngine
from mira.planner.tools.base import ToolServices, TurnContext
from mira.planner.tools.registry import discover_tools
from mira.vision.repository import InMemorySceneGraphRepository
from mira.vision.spatial import SpatialService

MOCK_TOOLS = {"escalate", "find_object", "patient_info", "reality_check", "rewind_query"}

TURN = TurnContext(patient_id="p1")


def make_services() -> ToolServices:
    return ToolServices(spatial=SpatialService(InMemorySceneGraphRepository()))


class FakeClient:
    """Duck-types genai.Client: plays back one list of Parts per LLM round."""

    def __init__(self, rounds: list[list[types.Part]], fail: bool = False) -> None:
        self.rounds = list(rounds)
        self.fail = fail
        self.calls = 0
        self.configs: list[Any] = []
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content_stream=self._stream))

    async def _stream(self, *, model: str, contents: Any, config: Any) -> Any:
        self.calls += 1
        self.configs.append(config)
        if self.fail:
            raise RuntimeError("LLM should not have been called")
        parts = self.rounds.pop(0)

        async def gen() -> Any:
            for part in parts:
                yield SimpleNamespace(
                    candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))]
                )

        return gen()


def make_planner(rounds: list[list[types.Part]], fail: bool = False) -> tuple[Planner, FakeClient]:
    client = FakeClient(rounds, fail=fail)
    planner = Planner(
        client=cast(genai.Client, client),
        registry=discover_tools(services=make_services()),
        context_engine=ContextEngine(),
    )
    return planner, client


def collect(planner: Planner, message: str) -> list[PlannerEvent]:
    async def run() -> list[PlannerEvent]:
        return [e async for e in planner.plan_stream(message=message, patient_id="p1")]

    return asyncio.run(run())


# --- registry ---------------------------------------------------------------


def test_registry_discovers_mock_tools() -> None:
    registry = discover_tools()
    assert set(registry.names()) >= MOCK_TOOLS
    assert len(registry.declarations()) == len(registry.names())


def test_registry_rejects_malformed_arguments() -> None:
    registry = discover_tools()
    result = asyncio.run(registry.call("find_object", {"wrong_field": 1}, TURN))
    assert not result.ok
    assert "Invalid arguments" in (result.error or "")


def test_registry_rejects_unknown_tool() -> None:
    result = asyncio.run(discover_tools().call("does_not_exist", {}, TURN))
    assert not result.ok
    assert "Unknown tool" in (result.error or "")


# --- safety pre-filter ------------------------------------------------------


def test_safety_matches_distress_but_not_find_requests() -> None:
    assert safety.check("Help, I've fallen in the bathroom").distress
    assert safety.check("my chest hurts").distress
    assert not safety.check("can you help me find my glasses").distress
    assert not safety.check("where are my pills").distress


def test_safety_fast_path_escalates_without_llm() -> None:
    planner, client = make_planner([], fail=True)
    response = asyncio.run(planner.plan(message="Help, I have fallen", patient_id="p1"))
    assert client.calls == 0
    assert response.follow_up_required
    assert response.confidence == 1.0
    assert response.tools_called[0].tool == "escalate"
    assert response.tools_called[0].ok
    assert response.response_text == safety.REASSURANCE


# --- planner loop -----------------------------------------------------------


def test_tool_round_then_answer() -> None:
    rounds = [
        [types.Part.from_function_call(name="find_object", args={"object_name": "pills"})],
        [types.Part(text="Your pills are on the kitchen counter, next to the kettle.")],
    ]
    planner, client = make_planner(rounds)
    response = asyncio.run(planner.plan(message="Where are my pills?", patient_id="p1"))
    assert client.calls == 2
    assert response.response_text == "Your pills are on the kitchen counter, next to the kettle."
    assert [t.tool for t in response.tools_called] == ["find_object"]
    assert response.tools_called[0].ok
    assert response.tools_called[0].result is not None
    assert 0.1 <= response.confidence <= 0.99
    assert not response.follow_up_required
    assert response.prompt_version == "system_v1"
    assert response.reasoning_summary


def test_streaming_yields_text_deltas() -> None:
    planner, _ = make_planner([[types.Part(text="Hello "), types.Part(text="Margaret.")]])
    events = collect(planner, "Good morning")
    deltas = [e.text for e in events if isinstance(e, TextDelta)]
    assert deltas == ["Hello ", "Margaret."]
    completed = [e for e in events if isinstance(e, Completed)]
    assert len(completed) == 1
    assert completed[0].response.response_text == "Hello Margaret."
    assert completed[0].response.tools_called == []


def test_no_client_returns_fallback() -> None:
    planner = Planner(client=None, registry=discover_tools(), context_engine=ContextEngine())
    response = asyncio.run(planner.plan(message="Where are my keys?", patient_id="p1"))
    assert response.confidence == 0.1
    assert response.follow_up_required
    assert "not configured" in response.reasoning_summary
