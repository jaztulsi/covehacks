"""find_object tool: answers from the live scene graph via the Spatial Service."""

from pydantic import BaseModel, Field

from mira.planner.tools.base import Tool, ToolResult, TurnContext


class FindObjectInput(BaseModel):
    object_name: str = Field(description="The everyday object to locate, e.g. 'pills' or 'keys'.")


class FindObjectTool(Tool):
    name = "find_object"
    description = (
        "Locate an everyday object in the wearer's home using spatial memory. "
        "Use for any 'where is/are my ...' question. Never guess a location yourself."
    )
    input_model = FindObjectInput

    async def run(self, args: BaseModel, turn: TurnContext) -> ToolResult:
        assert isinstance(args, FindObjectInput)
        spatial = self.services.spatial
        if spatial is None:
            return ToolResult(ok=False, error="spatial service is not available")
        found = await spatial.find_object(turn.patient_id, args.object_name)
        if found is None:
            # ponytail: cache miss ends here for now; kicking a perception job and
            # answering in two phases (§6) lands with the pipelines integration.
            return ToolResult(data={"found": False, "object": args.object_name})
        location: dict[str, str] = {"room": found.room}
        if found.description:
            location["description"] = found.description
        return ToolResult(
            data={
                "found": True,
                "object": found.label,
                "location": location,
                "confidence": round(found.confidence, 2),
                "last_seen": found.last_seen.isoformat(timespec="minutes"),
            }
        )
