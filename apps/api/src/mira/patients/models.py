"""Domain models for long-term patient memory (ORM rows live in sql.py)."""

from pydantic import BaseModel


class PatientRecord(BaseModel):
    """Domain view of a patient row."""

    id: str
    display_name: str
    tz: str = "UTC"
