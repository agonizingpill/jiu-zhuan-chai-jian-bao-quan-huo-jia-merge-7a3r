from typing import Annotated

from pydantic import BaseModel, ConfigDict, FiniteFloat, StringConstraints

str_id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class RegisterMeasure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str_id
    label: str_id


class FlagMeasure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measure: str_id


class CalibrationSample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measured: FiniteFloat
    standard: FiniteFloat


class CalibrateMeasure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str_id
    measure: str_id
    samples: list[CalibrationSample]
