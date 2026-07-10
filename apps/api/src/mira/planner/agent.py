"""Plan/act loop: Gemini + typed tools, max 3 tool rounds (§6).

Layer order per the architecture: safety pre-filter (no LLM) -> context assembly ->
de-identification -> tool loop -> structured response. The loop never hardcodes a
tool name: it only sees what the ToolRegistry declares.
"""

import logging
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from google import genai
from google.genai import types

from contracts.api import PlannerResponse, ToolInvocation
from mira.planner import deident, prompts, safety
from mira.planner.context import ContextEngine
from mira.planner.observability import PlannerObserver
from mira.planner.tools.base import TurnContext
from mira.planner.tools.registry import ToolRegistry

_log = logging.getLogger(__name__)

_FALLBACK_TEXT = "I'm having a little trouble right now. Let's try again in a moment."
_EMPTY_TEXT = "I'm not sure I caught that. Could you say it again?"


# --- streaming events ------------------------------------------------------


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCallStarted:
    tool: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolCallFinished:
    invocation: ToolInvocation


@dataclass(frozen=True)
class Completed:
    response: PlannerResponse


PlannerEvent = TextDelta | ToolCallStarted | ToolCallFinished | Completed


# --- planner ---------------------------------------------------------------


class Planner:
    def __init__(
        self,
        *,
        client: genai.Client | None,
        registry: ToolRegistry,
        context_engine: ContextEngine,
        observers: Sequence[PlannerObserver] = (),
        model: str = "gemini-2.5-flash",
        max_tool_rounds: int = 3,
    ) -> None:
        self._client = client
        self._registry = registry
        self._context_engine = context_engine
        self._observers = tuple(observers)
        self._model = model
        self._max_tool_rounds = max_tool_rounds

    async def plan(
        self, *, message: str, patient_id: str, session_id: str | None = None
    ) -> PlannerResponse:
        """Non-streaming turn: consume plan_stream() and return the final response."""
        async for event in self.plan_stream(
            message=message, patient_id=patient_id, session_id=session_id
        ):
            if isinstance(event, Completed):
                return event.response
        raise RuntimeError("planner stream ended without a Completed event")

    async def plan_stream(
        self, *, message: str, patient_id: str, session_id: str | None = None
    ) -> AsyncIterator[PlannerEvent]:
        """One planner turn as a stream: TextDelta / ToolCall* events, then Completed."""
        start = time.perf_counter()
        turn = TurnContext(patient_id=patient_id, session_id=session_id)
        self._emit(
            "on_turn_start",
            patient_id=patient_id,
            session_id=session_id,
            message_chars=len(message),
        )

        # [1] Safety pre-filter — deterministic, before any LLM. Escalation never waits.
        verdict = safety.check(message)
        if verdict.distress:
            self._emit(
                "on_decision",
                decision="safety_escalation",
                detail={"matched": verdict.matched},
            )
            args = safety.escalation_args(verdict)
            yield ToolCallStarted(tool=safety.ESCALATION_TOOL, arguments=args)
            invocation = await self._invoke_tool(safety.ESCALATION_TOOL, args, turn)
            yield ToolCallFinished(invocation)
            response = PlannerResponse(
                response_text=safety.REASSURANCE,
                tools_called=[invocation],
                confidence=1.0,
                reasoning_summary=(
                    f"Deterministic safety pre-filter matched {verdict.matched!r}; "
                    "escalated before any LLM call."
                ),
                follow_up_required=True,
                prompt_version=prompts.SYSTEM_PROMPT_VERSION,
            )
            yield Completed(self._finish(response, start))
            return

        if self._client is None:
            error = RuntimeError("Gemini client not configured (set MIRA_GEMINI_API_KEY)")
            self._emit("on_error", stage="llm", error=error)
            yield Completed(self._finish(self._fallback(str(error), []), start))
            return

        # [2] Context assembly + [de-identification chokepoint]
        context = deident.scrub(await self._context_engine.build(patient_id, message))
        system = prompts.load() + "\n\n# Current context\n" + context.render()

        # [3] Planner loop
        contents: list[types.Content] = [
            types.Content(role="user", parts=[types.Part(text=message)])
        ]
        invocations: list[ToolInvocation] = []
        thoughts: list[str] = []
        final_text = ""
        rounds_capped = False

        for round_index in range(self._max_tool_rounds + 1):
            allow_tools = round_index < self._max_tool_rounds
            round_started = time.perf_counter()
            round_parts: list[types.Part] = []
            function_calls: list[types.FunctionCall] = []
            text_buffer = ""

            try:
                stream = await self._client.aio.models.generate_content_stream(
                    model=self._model,
                    contents=contents,
                    config=self._config(system, allow_tools),
                )
                async for chunk in stream:
                    for part in _parts(chunk):
                        if part.function_call is not None:
                            round_parts.append(part)
                            function_calls.append(part.function_call)
                        elif part.text:
                            if part.thought:
                                thoughts.append(part.text)
                            else:
                                round_parts.append(part)
                                text_buffer += part.text
                                yield TextDelta(part.text)
            except Exception as exc:
                self._emit("on_error", stage="llm", error=exc)
                reason = f"LLM call failed: {type(exc).__name__}: {exc}"
                yield Completed(self._finish(self._fallback(reason, invocations), start))
                return

            self._emit(
                "on_llm_call",
                model=self._model,
                round_index=round_index,
                latency_ms=(time.perf_counter() - round_started) * 1000,
                function_calls=len(function_calls),
            )

            if not function_calls:
                final_text = text_buffer.strip()
                rounds_capped = not allow_tools
                break

            # [3b] Execute tool calls through the registry (typed, validated)
            contents.append(types.Content(role="model", parts=round_parts))
            response_parts: list[types.Part] = []
            for call in function_calls:
                name = call.name or ""
                arguments: dict[str, Any] = dict(call.args) if call.args else {}
                yield ToolCallStarted(tool=name, arguments=arguments)
                invocation = await self._invoke_tool(name, arguments, turn)
                invocations.append(invocation)
                yield ToolCallFinished(invocation)
                payload: dict[str, Any] = (
                    {"result": invocation.result} if invocation.ok else {"error": invocation.error}
                )
                response_parts.append(
                    types.Part.from_function_response(name=name, response=payload)
                )
            contents.append(types.Content(role="user", parts=response_parts))

        # [4]+[5] Structured response (speech shaping is enforced by the prompt)
        self._emit(
            "on_decision",
            decision="answer",
            detail={"tools": [i.tool for i in invocations], "rounds_capped": rounds_capped},
        )
        response = PlannerResponse(
            response_text=final_text or _EMPTY_TEXT,
            tools_called=invocations,
            confidence=_confidence(invocations, rounds_capped, bool(final_text)),
            reasoning_summary=_reasoning(thoughts, invocations),
            follow_up_required=any(i.follow_up_required for i in invocations),
            prompt_version=prompts.SYSTEM_PROMPT_VERSION,
        )
        yield Completed(self._finish(response, start))

    # --- internals ---------------------------------------------------------

    def _config(self, system: str, allow_tools: bool) -> types.GenerateContentConfig:
        tools: types.ToolListUnion | None = None
        if allow_tools and (declarations := self._registry.declarations()):
            tools = [types.Tool(function_declarations=declarations)]
        return types.GenerateContentConfig(
            system_instruction=system,
            tools=tools,
            thinking_config=types.ThinkingConfig(include_thoughts=True),
            temperature=0.4,
        )

    async def _invoke_tool(
        self, name: str, arguments: dict[str, Any], turn: TurnContext
    ) -> ToolInvocation:
        started = time.perf_counter()
        result = await self._registry.call(name, arguments, turn)
        invocation = ToolInvocation(
            tool=name,
            arguments=arguments,
            ok=result.ok,
            result=result.data if result.ok else None,
            error=result.error,
            follow_up_required=result.follow_up_required,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
        self._emit("on_tool_call", invocation=invocation)
        return invocation

    def _fallback(self, reason: str, invocations: list[ToolInvocation]) -> PlannerResponse:
        return PlannerResponse(
            response_text=_FALLBACK_TEXT,
            tools_called=invocations,
            confidence=0.1,
            reasoning_summary=reason,
            follow_up_required=True,
            prompt_version=prompts.SYSTEM_PROMPT_VERSION,
        )

    def _finish(self, response: PlannerResponse, start: float) -> PlannerResponse:
        self._emit(
            "on_turn_end", response=response, latency_ms=(time.perf_counter() - start) * 1000
        )
        return response

    def _emit(self, method: str, **kwargs: Any) -> None:
        for observer in self._observers:
            try:
                getattr(observer, method)(**kwargs)
            except Exception:  # observers must never break a turn
                _log.exception("observer hook %s failed", method)


# --- helpers ---------------------------------------------------------------


def _parts(chunk: Any) -> list[types.Part]:
    candidates = getattr(chunk, "candidates", None)
    if not candidates:
        return []
    content = candidates[0].content
    return list(content.parts) if content is not None and content.parts else []


def _confidence(invocations: list[ToolInvocation], rounds_capped: bool, has_text: bool) -> float:
    # ponytail: trace-derived heuristic; upgrade path is model self-assessment
    # via a terminal `answer` tool if this proves too coarse.
    score = 0.85
    if any(i.ok for i in invocations):
        score += 0.10
    score -= 0.25 * sum(1 for i in invocations if not i.ok)
    if rounds_capped:
        score -= 0.20
    if not has_text:
        score -= 0.30
    return round(max(0.1, min(score, 0.99)), 2)


def _reasoning(thoughts: list[str], invocations: list[ToolInvocation]) -> str:
    if thoughts:
        return " ".join(t.strip() for t in thoughts)[:600]
    if invocations:
        tools = ", ".join(dict.fromkeys(i.tool for i in invocations))
        return f"Used tools: {tools}; answered from their results."
    return "Answered directly from context; no tools required."


# Composition (client, repos, context providers) lives in mira.bootstrap.
