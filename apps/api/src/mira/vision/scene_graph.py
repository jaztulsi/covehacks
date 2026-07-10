"""Persistent semantic scene graph of the home (unifies §9 scenes + object_state).

Rooms contain objects; objects carry identity, 3D position, and movement history.
Detectors and pose estimators write into it, the Spatial Service reads and writes
it, and the planner only ever sees answers derived from it.
"""

import re
import uuid
from datetime import UTC, datetime
from math import sqrt

from pydantic import BaseModel, ConfigDict, Field

MAX_HISTORY = 50  # ponytail: per-object sighting cap; archive to the event spine if more needed


def _tokens(text: str) -> set[str]:
    return {token.rstrip("s") or token for token in re.findall(r"[a-z0-9']+", text.lower())}


class Position(BaseModel):
    """Metres, in the home's coordinate frame (established by the mapping pipeline)."""

    x: float
    y: float
    z: float

    def distance_to(self, other: "Position") -> float:
        return sqrt((self.x - other.x) ** 2 + (self.y - other.y) ** 2 + (self.z - other.z) ** 2)


class ObjectSighting(BaseModel):
    """One movement-history entry."""

    ts: datetime
    room: str
    position: Position
    confidence: float = 1.0


class SceneObject(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    object_class: str = Field(alias="class")  # detector vocabulary, e.g. "pill bottle"
    label: str  # human name, e.g. "pills"
    confidence: float = 1.0
    position: Position
    room: str
    last_seen: datetime
    description: str = ""  # speakable anchor, e.g. "next to the kettle"
    aliases: list[str] = Field(default_factory=list)
    history: list[ObjectSighting] = Field(default_factory=list)

    def match_score(self, query: str) -> int:
        own = _tokens(self.label) | _tokens(self.object_class)
        for alias in self.aliases:
            own |= _tokens(alias)
        return len(_tokens(query) & own)


class Room(BaseModel):
    name: str
    description: str = ""


class WearerState(BaseModel):
    """Last known wearer location, from the localization pipeline."""

    room: str = ""
    position: Position | None = None
    ts: datetime


class SceneGraph(BaseModel):
    patient_id: str
    rooms: dict[str, Room] = Field(default_factory=dict)
    objects: dict[str, SceneObject] = Field(default_factory=dict)  # by object id
    wearer: WearerState | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def add_room(self, name: str, description: str = "") -> Room:
        room = self.rooms.get(name) or Room(name=name, description=description)
        self.rooms[name] = room
        return room

    def find(self, query: str) -> list[SceneObject]:
        """Objects matching the query by label/class/alias tokens, best first."""
        matches = [
            (score, obj) for obj in self.objects.values() if (score := obj.match_score(query)) > 0
        ]
        matches.sort(key=lambda pair: (pair[0], pair[1].last_seen), reverse=True)
        return [obj for _, obj in matches]

    def in_room(self, room: str) -> list[SceneObject]:
        found = [obj for obj in self.objects.values() if obj.room == room]
        found.sort(key=lambda obj: obj.last_seen, reverse=True)
        return found

    def nearest(
        self,
        position: Position,
        *,
        query: str | None = None,
        exclude: frozenset[str] = frozenset(),
    ) -> SceneObject | None:
        candidates = self.find(query) if query else list(self.objects.values())
        candidates = [obj for obj in candidates if obj.id not in exclude]
        return min(candidates, key=lambda obj: obj.position.distance_to(position), default=None)

    def record_sighting(
        self,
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
        """Upsert an object from a sighting: match by id, else by label/class, else create."""
        ts = ts or datetime.now(UTC)
        target = self.objects.get(object_id) if object_id else None
        if target is None and (label or object_class):
            matches = self.find(label or object_class)
            target = matches[0] if matches else None
        if target is None:
            if not (label or object_class):
                raise ValueError("record_sighting needs an object_id, label, or object_class")
            target = SceneObject(
                object_class=object_class or label,
                label=label or object_class,
                position=position,
                room=room,
                confidence=confidence,
                last_seen=ts,
                description=description,
                aliases=list(aliases or []),
            )
            self.objects[target.id] = target
        target.history.append(
            ObjectSighting(ts=ts, room=room, position=position, confidence=confidence)
        )
        del target.history[:-MAX_HISTORY]
        target.position = position
        target.room = room
        target.confidence = confidence
        target.last_seen = ts
        if description:
            target.description = description
        if aliases:
            target.aliases.extend(alias for alias in aliases if alias not in target.aliases)
        self.add_room(room)
        self.updated_at = ts
        return target
