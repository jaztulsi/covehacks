"""Camera pose estimation interfaces (§10).

HLoc (per-frame relocalization against the scene map) and DPVO (continuous
tracking) implement PoseEstimator later. Coarse room-level labels are enough
for v2 speech answers — the glasses have no display to overlay onto.
"""

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel

from mira.vision.detector import Frame
from mira.vision.scene_graph import Position


class CameraPose(BaseModel):
    position: Position
    rotation: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)  # quaternion xyzw
    room: str = ""
    confidence: float = 1.0
    ts: datetime


class PoseEstimator(Protocol):
    async def estimate(self, frame: Frame) -> CameraPose | None: ...


class MockPoseEstimator:
    """Scripted poses for tests and offline dev; falls back to a fixed default."""

    def __init__(
        self,
        poses: list[CameraPose | None] | None = None,
        default: CameraPose | None = None,
    ) -> None:
        self._poses = list(poses or [])
        self._default = default

    async def estimate(self, frame: Frame) -> CameraPose | None:
        return self._poses.pop(0) if self._poses else self._default
