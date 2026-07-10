"""escalate tool: caregiver escalation entry point."""

from uuid import uuid4

from pydantic import BaseModel, Field

from mira.planner.tools.base import Tool, ToolResult, TurnContext


class EscalateInput(BaseModel):
    reason: str = Field(description="Why the caregiver is being notified.")
    severity: str = Field(default="RED", description="RED (emergency) or ORANGE (needs attention).")


class EscalateTool(Tool):
    name = "escalate"
    description = (
        "Notify the wearer's caregiver immediately. Use for any sign of danger, distress, "
        "injury, or a request to get help from a person."
    )
    input_model = EscalateInput

    async def run(self, args: BaseModel, turn: TurnContext) -> ToolResult:
        assert isinstance(args, EscalateInput)
        # ponytail: mock — real notify + retry ladder lands with escalation/
        return ToolResult(
            data={
                "escalation_id": str(uuid4()),
                "status": "sent",
                "notified": ["primary caregiver"],
                "severity": args.severity,
            },
            follow_up_required=True,
        )
