"""patient_info tool: de-identified patient card lookup."""

from pydantic import BaseModel, Field

from mira.planner.tools.base import Tool, ToolResult, TurnContext


class PatientInfoInput(BaseModel):
    topic: str = Field(
        default="general",
        description="What to look up: 'medications', 'family', 'routines', or 'general'.",
    )


class PatientInfoTool(Tool):
    name = "patient_info"
    description = (
        "Look up the wearer's de-identified care card: medications, routines, and the "
        "people in their life. Use before answering questions about their family or meds."
    )
    input_model = PatientInfoInput

    async def run(self, args: BaseModel, turn: TurnContext) -> ToolResult:
        assert isinstance(args, PatientInfoInput)
        # ponytail: mock — real card lookup lands with patients/; stays de-identified (§6)
        return ToolResult(
            data={
                "first_name": "Margaret",
                "age_range": "70s",
                "conditions": ["early-stage Alzheimer's disease"],
                "medications": [{"name": "morning pills", "when": "with breakfast"}],
                "family": [
                    {"name": "Sarah", "relation": "daughter", "note": "adult, lives nearby"}
                ],
            }
        )
