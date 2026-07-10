"""Tool registry: auto-discovers Tool subclasses in this package.

Nothing upstream hardcodes tool names — the planner only sees what the registry
declares, and adding a tool is just dropping a module in this package.
"""

import importlib
import inspect
import pkgutil
from typing import Any

from google.genai import types
from pydantic import ValidationError

from mira.planner.tools.base import Tool, ToolResult, ToolServices, TurnContext


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"duplicate tool name: {tool.name!r}")
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def declarations(self) -> list[types.FunctionDeclaration]:
        return [self._tools[name].declaration() for name in self.names()]

    async def call(self, name: str, arguments: dict[str, Any], turn: TurnContext) -> ToolResult:
        """Validate against the tool's input model and run it. Malformed calls are
        rejected with a structured error the model can self-correct from (§6)."""
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(ok=False, error=f"Unknown tool: {name!r}")
        try:
            args = tool.input_model.model_validate(arguments)
        except ValidationError as exc:
            return ToolResult(ok=False, error=f"Invalid arguments for {name!r}: {exc}"[:500])
        try:
            return await tool.run(args, turn)
        except Exception as exc:  # tool bugs must not kill the voice turn
            return ToolResult(ok=False, error=f"{type(exc).__name__}: {exc}"[:500])


def discover_tools(
    package: str = __package__ or "mira.planner.tools",
    services: ToolServices | None = None,
) -> ToolRegistry:
    """Import every module in `package` and register each concrete Tool subclass."""
    services = services or ToolServices()
    registry = ToolRegistry()
    root = importlib.import_module(package)
    for info in pkgutil.iter_modules(root.__path__):
        module = importlib.import_module(f"{package}.{info.name}")
        for obj in vars(module).values():
            if (
                inspect.isclass(obj)
                and issubclass(obj, Tool)
                and not inspect.isabstract(obj)
                and obj.__module__ == module.__name__
            ):
                registry.register(obj(services))
    return registry
