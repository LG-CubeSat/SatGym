"""Building blocks shared by the scenario models."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Vec3 = Annotated[list[float], Field(min_length=3, max_length=3)]
Fraction = Annotated[float, Field(ge=0, le=1)]
NonNegative = Annotated[float, Field(ge=0)]
Positive = Annotated[float, Field(gt=0)]

# Marks a value that physically changes during a mission, such as a temperature. Only these may
# appear under ``within_episode``; everything else is drawn once per episode.
VARIES = Field(json_schema_extra={"varies_within_episode": True})


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
