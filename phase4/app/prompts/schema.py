from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RegistryStatus = Literal["DRAFT", "READY", "TEST_ONLY"]


class PromptEntry(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True, strict=True)

    prompt_id: str = Field(min_length=1, max_length=128)
    canonical_text: str = Field(min_length=1)
    enabled: bool

    @field_validator("prompt_id", "canonical_text")
    @classmethod
    def must_not_be_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value cannot be blank")
        return value


class PromptRegistryDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    registry_version: str = Field(min_length=1)
    status: RegistryStatus
    source_document: str | None = Field(default=None, min_length=1)
    source_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    prompts: tuple[PromptEntry, ...] = Field(min_length=1)

    @field_validator("registry_version")
    @classmethod
    def version_must_not_be_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("registry version cannot be blank")
        return value
