"""Auth: Supabase JWT verification (caregivers), device token issuance (glasses)."""

from fastapi import APIRouter

router = APIRouter(prefix="/auth", tags=["auth"])
