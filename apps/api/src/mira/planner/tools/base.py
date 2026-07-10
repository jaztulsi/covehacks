"""Tool base: typed Pydantic I/O contracts (§6 — the loop rejects malformed calls)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar

from google.genai import types
from pydantic import BaseModel, Field

from mira.vision.spatial import SpatialService


@dataclass(frozen=True)
class TurnContext:
    """Caller identity for a tool call.

    Comes from the authenticated session — NEVER from model-generated arguments,
    so the model can't be talked into querying another patient's data.
    """

    patient_id: str
    session_id: str | None = None


@dataclass(frozen=True)
class ToolServices:
    """Backend service facades tools may use; grows as modules land (rewind, patients, ...)."""

    spatial: SpatialService | None = None


class ToolResult(BaseModel):
    ok: bool = True
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    follow_up_required: bool = False
    """True when the tool answers in two phases (e.g. a perception job was kicked off)."""


class Tool(ABC):
    """A planner tool. Subclasses in this package are auto-discovered by the registry."""

    name: ClassVar[str]
    description: ClassVar[str]
    input_model: ClassVar[type[BaseModel]]

    def __init__(self, services: ToolServices | None = None) -> None:
        self.services = services or ToolServices()

    @abstractmethod
    async def run(self, args: BaseModel, turn: TurnContext) -> ToolResult: ...

    def declaration(self) -> types.FunctionDeclaration:
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema=self.input_model.model_json_schema(),
        )
