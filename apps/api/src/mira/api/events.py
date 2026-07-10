"""Dashboard REST: event spine reads — cursor-paginated, severity/type filters (§8-B)."""

from fastapi import APIRouter

router = APIRouter(prefix="/events", tags=["events"])
