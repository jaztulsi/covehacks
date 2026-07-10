"""Observability hooks: latency, planner decisions, tool usage, errors.

Observers are sync and must be fast (counters/logs); the planner shields
itself from observer exceptions. PHI rule: log lengths and ids, never content.
"""

import logging
from typing import Any, Protocol

from contracts.api import PlannerResponse, ToolInvocation

_log = logging.getLogger("mira.planner")


class PlannerObserver(Protocol):
    def on_turn_start(
        self, *, patient_id: str, session_id: str | None, message_chars: int
    ) -> None: ...
    def on_decision(self, *, decision: str, detail: dict[str, Any]) -> None: ...
    def on_llm_call(
        self, *, model: str, round_index: int, latency_ms: float, function_calls: int
    ) -> None: ...
    def on_tool_call(self, *, invocation: ToolInvocation) -> None: ...
    def on_error(self, *, stage: str, error: BaseException) -> None: ...
    def on_turn_end(self, *, response: PlannerResponse, latency_ms: float) -> None: ...


class LoggingObserver:
    """Default observer: structured logs. Swap in metrics/Sentry observers alongside it."""

    def on_turn_start(self, *, patient_id: str, session_id: str | None, message_chars: int) -> None:
        _log.info(
            "planner.turn_start patient=%s session=%s message_chars=%d",
            patient_id,
            session_id,
            message_chars,
        )

    def on_decision(self, *, decision: str, detail: dict[str, Any]) -> None:
        _log.info("planner.decision decision=%s detail=%s", decision, detail)

    def on_llm_call(
        self, *, model: str, round_index: int, latency_ms: float, function_calls: int
    ) -> None:
        _log.info(
            "planner.llm_call model=%s round=%d latency_ms=%.0f function_calls=%d",
            model,
            round_index,
            latency_ms,
            function_calls,
        )

    def on_tool_call(self, *, invocation: ToolInvocation) -> None:
        _log.info(
            "planner.tool_call tool=%s ok=%s latency_ms=%.0f error=%s",
            invocation.tool,
            invocation.ok,
            invocation.latency_ms,
            invocation.error,
        )

    def on_error(self, *, stage: str, error: BaseException) -> None:
        _log.error("planner.error stage=%s error=%s: %s", stage, type(error).__name__, error)

    def on_turn_end(self, *, response: PlannerResponse, latency_ms: float) -> None:
        _log.info(
            "planner.turn_end latency_ms=%.0f confidence=%.2f tools=%d follow_up=%s",
            latency_ms,
            response.confidence,
            len(response.tools_called),
            response.follow_up_required,
        )
