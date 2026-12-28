"""Data model for temperature logger readings."""
import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from .config import UNIT_IDS

# Cold boxes in transit report under their shipment id, e.g. shp-ambon-tual-20261026.
SHIPMENT_ID = re.compile(r"^shp-[a-z]+-[a-z]+-\d{8}$")


class ReadingIn(BaseModel):
    """One temperature from the logger in a fridge, cold room or cold box."""

    unit_id: str = Field(..., description="Fridge or cold room id, or a shipment id for a cold box")
    timestamp: datetime | None = Field(None, description="Measurement time; defaults to now (UTC)")
    temperature: float = Field(..., ge=-40, le=60, description="Temperature inside the unit, °C")

    @field_validator("unit_id")
    @classmethod
    def known_unit(cls, v: str) -> str:
        if v not in UNIT_IDS and not SHIPMENT_ID.match(v):
            raise ValueError(f"unknown unit '{v}'")
        return v


class Reading(ReadingIn):
    timestamp: datetime
