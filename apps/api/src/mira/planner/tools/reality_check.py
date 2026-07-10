"""reality_check tool: grounding facts + redirect strategy (redirect, don't correct)."""

from pydantic import BaseModel, Field

from mira.planner.tools.base import Tool, ToolResult, TurnContext


class RealityCheckInput(BaseModel):
    concern: str = Field(
        description="What the wearer seems confused about, e.g. 'thinks she must pick up her kids'."
    )


class RealityCheckTool(Tool):
    name = "reality_check"
    description = (
        "Get grounding facts and a gentle redirect strategy when the wearer seems confused "
        "about time, place, or people. Never argue or correct directly — use this tool."
    )
    input_model = RealityCheckInput

    async def run(self, args: BaseModel, turn: TurnContext) -> ToolResult:
        assert isinstance(args, RealityCheckInput)
        # ponytail: mock — real grounding from patient card + clock lands with patients/
        return ToolResult(
            data={
                "strategy": "redirect-dont-correct",
                "grounding_facts": [
                    "Her children are adults and safe; Sarah visits on Sundays.",
                    "She is at home, where she has lived for 12 years.",
                ],
                "suggested_redirect": "Offer a comforting activity, e.g. tea or looking at photos.",
            }
        )
