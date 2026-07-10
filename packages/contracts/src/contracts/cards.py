"""Long-term patient memory card (FHIR-lite, versioned — §9 patient_cards).

This is durable knowledge about the person, NOT conversation history.
Stored append-only as JSON; the latest card wins.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CARD_SCHEMA_VERSION = 1

AlzheimersStage = Literal["early", "middle", "late"]


class FamilyMember(BaseModel):
    name: str
    relation: str
    details: str = ""  # e.g. "adult, lives nearby, visits on Sundays"


class Medication(BaseModel):
    name: str
    dosage: str = ""
    schedule: str = ""  # e.g. "with breakfast"
    notes: str = ""


class Routine(BaseModel):
    name: str
    time_of_day: str = ""  # "08:00" or "morning"
    description: str = ""


class LifeEvent(BaseModel):
    title: str  # e.g. "worked as a primary school teacher"
    period: str = ""  # e.g. "1968-1998"
    details: str = ""


class CaregiverNote(BaseModel):
    text: str
    author: str = ""
    created_at: datetime


class PatientCard(BaseModel):
    first_name: str
    age_range: str = ""  # "70s" — de-identification-friendly by construction
    alzheimers_stage: AlzheimersStage | None = None
    conditions: list[str] = Field(default_factory=list)
    family_members: list[FamilyMember] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)
    routines: list[Routine] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)
    life_events: list[LifeEvent] = Field(default_factory=list)
    caregiver_notes: list[CaregiverNote] = Field(default_factory=list)
