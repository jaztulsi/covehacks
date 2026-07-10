"""REST request/response models — shared source of truth for API consumers."""

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, description="The wearer's utterance or typed message.")
    patient_id: str = "demo-patient"
    session_id: str | None = None


class ToolInvocation(BaseModel):
    """One tool call made during a planner turn, with its outcome."""

    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    ok: bool = True
    result: dict[str, Any] | None = None
    error: str | None = None
    follow_up_required: bool = False
    latency_ms: float = 0.0


class PlannerResponse(BaseModel):
    """Structured result of one planner turn."""

    response_text: str
    tools_called: list[ToolInvocation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning_summary: str = ""
    follow_up_required: bool = False
    prompt_version: str = ""
