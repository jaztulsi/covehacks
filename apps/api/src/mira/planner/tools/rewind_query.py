"""rewind_query tool: natural-language recall over moments."""

from pydantic import BaseModel, Field

from mira.planner.tools.base import Tool, ToolResult, TurnContext


class RewindQueryInput(BaseModel):
    question: str = Field(
        description="What the wearer wants to recall, e.g. 'did I take my pill this morning?'"
    )
    time_window: str = Field(
        default="today", description="Rough window to search, e.g. 'today' or 'this morning'."
    )


class RewindQueryTool(Tool):
    name = "rewind_query"
    description = (
        "Search the wearer's passive first-person memory log to answer questions about "
        "what they did or saw ('did I ...', 'have I already ...', 'who visited ...')."
    )
    input_model = RewindQueryInput

    async def run(self, args: BaseModel, turn: TurnContext) -> ToolResult:
        assert isinstance(args, RewindQueryInput)
        # ponytail: mock — real pgvector recall lands with rewind/
        return ToolResult(
            data={
                "matches": [
                    {
                        "time": "8:15 this morning",
                        "caption": "standing at the kitchen sink holding the blue pill organizer",
                        "confidence": 0.88,
                    }
                ]
            }
        )
