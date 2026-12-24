from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from app.core.config import RunMode
from app.core.errors import (
    PromptDisabledError,
    PromptNotFoundError,
    PromptRegistryInvalidError,
    PromptRegistryNotReadyError,
)
from app.prompts.schema import PromptEntry, PromptRegistryDocument


class PromptRegistry:
    def __init__(self, document: PromptRegistryDocument) -> None:
        identifiers = [prompt.prompt_id for prompt in document.prompts]
        if len(identifiers) != len(set(identifiers)):
            raise PromptRegistryInvalidError("Duplicate prompt_id")
        self.document = document
        self._by_id = {prompt.prompt_id: prompt for prompt in document.prompts}

    @classmethod
    def load(cls, path: Path) -> PromptRegistry:
        try:
            document = PromptRegistryDocument.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as exc:
            raise PromptRegistryInvalidError() from exc
        return cls(document)

    @property
    def version(self) -> str:
        return self.document.registry_version

    def require_ready(self, mode: RunMode, configured_ready: bool) -> None:
        if mode == "production":
            if not configured_ready or self.document.status != "READY":
                raise PromptRegistryNotReadyError()
        elif self.document.status not in {"TEST_ONLY", "DRAFT"}:
            raise PromptRegistryInvalidError("Development mode requires a non-production registry")

    def resolve(self, prompt_id: str) -> PromptEntry:
        prompt = self._by_id.get(prompt_id)
        if prompt is None:
            raise PromptNotFoundError(prompt_id)
        if not prompt.enabled:
            raise PromptDisabledError(prompt_id)
        return prompt

    def enabled_prompts(self) -> tuple[PromptEntry, ...]:
        return tuple(prompt for prompt in self.document.prompts if prompt.enabled)
