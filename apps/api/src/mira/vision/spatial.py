"""Spatial Service: the vision module's facade (§5).

Every spatial query and update goes through the scene graph. Also implements
the Context Engine's VisionContextProvider, so the planner automatically knows
the wearer's current room and what is nearby.
"""

from datetime import datetime
from typing import Any

from mira.vision.localization import CameraPose
from mira.vision.repository import SceneGraphRepository
from mira.vision.scene_graph import Position, SceneGraph, SceneObject, WearerState

NEARBY_LIMIT = 5


class SpatialService:
    def __init__(self, repository: SceneGraphRepository) -> None:
        self._repository = repository

    async def find_object(self, patient_id: str, query: str) -> SceneObject | None:
        matches = (await self._graph(patient_id)).find(query)
        return matches[0] if matches else None

    async def find_nearest_object(
        self,
        patient_id: str,
        position: Position,
        *,
        query: str | None = None,
        exclude: frozenset[str] = frozenset(),
    ) -> SceneObject | None:
        return (await self._graph(patient_id)).nearest(position, query=query, exclude=exclude)

    async def find_objects_in_room(self, patient_id: str, room: str) -> list[SceneObject]:
        return (await self._graph(patient_id)).in_room(room)

    async def update_object_location(
        self,
        patient_id: str,
        *,
        position: Position,
        room: str,
        object_id: str | None = None,
        object_class: str = "",
        label: str = "",
        confidence: float = 1.0,
        ts: datetime | None = None,
        description: str = "",
        aliases: list[str] | None = None,
    ) -> SceneObject:
        graph = await self._graph(patient_id)
        scene_object = graph.record_sighting(
            position=position,
            room=room,
            object_id=object_id,
            object_class=object_class,
            label=label,
            confidence=confidence,
            ts=ts,
            description=description,
            aliases=aliases,
        )
        await self._repository.save(graph)
        return scene_object

    async def update_wearer_pose(self, patient_id: str, pose: CameraPose) -> None:
        graph = await self._graph(patient_id)
        graph.wearer = WearerState(room=pose.room, position=pose.position, ts=pose.ts)
        if pose.room:
            graph.add_room(pose.room)
        await self._repository.save(graph)

    # --- Context Engine provider (VisionContextProvider protocol) -----------

    async def get_vision_context(self, patient_id: str) -> dict[str, Any] | None:
        graph = await self._repository.load(patient_id)
        if graph is None or (not graph.objects and graph.wearer is None):
            return None
        context: dict[str, Any] = {}
        if graph.rooms:
            context["rooms"] = sorted(graph.rooms)
        objects = list(graph.objects.values())
        wearer = graph.wearer
        if wearer is not None and wearer.room:
            context["current_room"] = wearer.room
        if wearer is not None and wearer.position is not None and objects:
            wearer_position = wearer.position
            objects.sort(key=lambda obj: obj.position.distance_to(wearer_position))
            context["nearby_objects"] = [
                {
                    "label": obj.label,
                    "room": obj.room,
                    "distance_m": round(obj.position.distance_to(wearer_position), 1),
                }
                for obj in objects[:NEARBY_LIMIT]
            ]
        elif objects:
            objects.sort(key=lambda obj: obj.last_seen, reverse=True)
            context["recently_seen_objects"] = [
                {"label": obj.label, "room": obj.room} for obj in objects[:NEARBY_LIMIT]
            ]
        return context

    async def _graph(self, patient_id: str) -> SceneGraph:
        return await self._repository.load(patient_id) or SceneGraph(patient_id=patient_id)
