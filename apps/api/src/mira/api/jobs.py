"""Pipelines callback: POST /v1/jobs/{job_id}/result — signed webhook, idempotent (§8-C)."""

from fastapi import APIRouter

router = APIRouter(prefix="/jobs", tags=["jobs"])
