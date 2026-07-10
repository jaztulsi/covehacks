"""Dashboard REST: patients, cards, timeline, objects, scene, messages (§8-B)."""

from fastapi import APIRouter

router = APIRouter(prefix="/patients", tags=["patients"])
