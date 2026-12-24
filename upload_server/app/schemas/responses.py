from typing import Literal

from pydantic import BaseModel, ConfigDict


class AcceptedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["accepted"] = "accepted"


class HealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: Literal["ok"] = "ok"


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    error: str
    message: str
