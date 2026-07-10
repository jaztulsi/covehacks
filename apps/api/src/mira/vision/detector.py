"""Object detection interface: Grounding DINO in production, mock for tests/dev (§10).

Models do 2D perception; our code does the 3D math. Depth Anything + camera pose
turn boxes into 3D positions later — Detection.position stays None until then.
"""

import asyncio
from datetime import datetime
from typing import Any, Protocol

from pydantic import BaseModel, Field

from mira.vision.scene_graph import Position


class Frame(BaseModel):
    image: bytes = Field(repr=False)
    ts: datetime
    source: str = "glasses"


class BoundingBox(BaseModel):
    """Normalized [0, 1] image coordinates."""

    x_min: float
    y_min: float
    x_max: float
    y_max: float


class Detection(BaseModel):
    object_class: str
    confidence: float
    box: BoundingBox
    position: Position | None = None  # filled once depth estimation + pose land


class ObjectDetector(Protocol):
    async def detect(self, frame: Frame, queries: list[str]) -> list[Detection]: ...


class MockDetector:
    """Scripted detector for tests and offline dev."""

    def __init__(self, detections: dict[str, list[Detection]] | None = None) -> None:
        self._detections = detections or {}
        self.calls: list[list[str]] = []

    async def detect(self, frame: Frame, queries: list[str]) -> list[Detection]:
        self.calls.append(list(queries))
        return [d for query in queries for d in self._detections.get(query, [])]


class GroundingDinoDetector:
    """Open-vocabulary detection via HF transformers (install with: uv sync --extra vision).

    # ponytail: runs in-process for v0; moves behind a pipelines/ Modal job at
    # scale — the ObjectDetector protocol is the seam either way.
    """

    def __init__(
        self,
        model_id: str = "IDEA-Research/grounding-dino-base",
        device: str = "cpu",
        box_threshold: float = 0.35,
        text_threshold: float = 0.25,
    ) -> None:
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        self._processor = AutoProcessor.from_pretrained(model_id)
        self._model = AutoModelForZeroShotObjectDetection.from_pretrained(model_id).to(device)
        self._device = device
        self._box_threshold = box_threshold
        self._text_threshold = text_threshold

    async def detect(self, frame: Frame, queries: list[str]) -> list[Detection]:
        return await asyncio.to_thread(self._detect_sync, frame, queries)

    def _detect_sync(self, frame: Frame, queries: list[str]) -> list[Detection]:
        import io

        import torch
        from PIL import Image

        image = Image.open(io.BytesIO(frame.image)).convert("RGB")
        text = ". ".join(query.lower().strip() for query in queries) + "."
        inputs = self._processor(images=image, text=text, return_tensors="pt").to(self._device)
        with torch.no_grad():
            outputs = self._model(**inputs)
        results: dict[str, Any] = self._processor.post_process_grounded_object_detection(
            outputs,
            inputs.input_ids,
            threshold=self._box_threshold,
            text_threshold=self._text_threshold,
            target_sizes=[image.size[::-1]],
        )[0]
        width, height = image.size
        labels = results.get("text_labels") or results.get("labels") or []
        detections: list[Detection] = []
        for score, box, label in zip(results["scores"], results["boxes"], labels, strict=True):
            x_min, y_min, x_max, y_max = (float(v) for v in box)
            detections.append(
                Detection(
                    object_class=str(label),
                    confidence=float(score),
                    box=BoundingBox(
                        x_min=x_min / width,
                        y_min=y_min / height,
                        x_max=x_max / width,
                        y_max=y_max / height,
                    ),
                )
            )
        return detections
