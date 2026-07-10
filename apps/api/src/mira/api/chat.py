"""POST /v1/chat — one planner turn for a typed message (dev + dashboard surface)."""

from fastapi import APIRouter

from contracts.api import ChatRequest, PlannerResponse
from mira.deps import PlannerDep

router = APIRouter(tags=["chat"])


@router.post("/chat")
async def chat(body: ChatRequest, planner: PlannerDep) -> PlannerResponse:
    return await planner.plan(
        message=body.message, patient_id=body.patient_id, session_id=body.session_id
    )
