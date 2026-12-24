from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from app.schemas.incoming import StrictModelConfig

Base64Text = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9+/]+={0,2}$")]


class ConsentEnvelope(BaseModel):
    """Hybrid ciphertext produced in the browser; the server never holds the private key."""

    model_config = StrictModelConfig

    alg: Literal["RSA-OAEP-256+A256GCM"]
    key_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{16}$")]
    wrapped_key: Annotated[Base64Text, Field(min_length=256, max_length=1_024)]
    iv: Annotated[Base64Text, Field(min_length=16, max_length=16)]
    ciphertext: Annotated[Base64Text, Field(min_length=24, max_length=4_000_000)]


class IncomingConsentRecord(BaseModel):
    model_config = StrictModelConfig

    schema_version: Literal["1.0"]
    consent_id: Annotated[str, StringConstraints(pattern=r"^CNS_[0-9a-f-]{36}$")]
    speaker_id: Annotated[str, StringConstraints(pattern=r"^SPK_[A-Za-z0-9_-]{3,64}$")]
    pathway: Literal["MINOR", "ADULT"]
    language: Literal["vi", "en"]
    form_version: Annotated[str, StringConstraints(pattern=r"^irb-[0-9-]{10}-[0-9a-f]{12}$")]
    signed_at: AwareDatetime
    envelope: ConsentEnvelope
