"""FastAPI dependency-injection seams. Add DB session/auth deps here as modules land."""

from typing import Annotated

from fastapi import Depends, Request

from mira.config import Settings, get_settings
from mira.planner.agent import Planner

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_planner(request: Request) -> Planner:
    planner: Planner = request.app.state.planner  # built in main.lifespan
    return planner


PlannerDep = Annotated[Planner, Depends(get_planner)]
