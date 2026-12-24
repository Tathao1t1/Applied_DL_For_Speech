from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class UploadPrincipal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    speaker_id: Annotated[str, Field(pattern=r"^SPK_[A-Za-z0-9_-]{3,64}$")]
