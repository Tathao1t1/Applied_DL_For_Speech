from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.errors import (
    PromptDisabledError,
    PromptNotFoundError,
    PromptRegistryInvalidError,
    PromptRegistryNotReadyError,
)
from app.prompts.registry import PromptRegistry


def _write(path: Path, payload: dict[str, object]) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_valid_test_registry_loads(registry: PromptRegistry) -> None:
    assert registry.version == "TEST_ONLY"
    assert registry.resolve("TEST_001").canonical_text == "This is a test."


@pytest.mark.parametrize(
    "payload",
    [
        {"status": "READY", "prompts": []},
        {"registry_version": "v1", "status": "READY", "prompts": []},
        {
            "registry_version": "v1",
            "status": "READY",
            "prompts": [{"prompt_id": "P", "canonical_text": " ", "enabled": True}],
        },
        {
            "registry_version": "v1",
            "status": "READY",
            "prompts": [{"prompt_id": "P", "canonical_text": "text", "enabled": "true"}],
        },
        {
            "registry_version": "v1",
            "status": "READY",
            "prompts": [
                {"prompt_id": "P", "canonical_text": "one", "enabled": True},
                {"prompt_id": "P", "canonical_text": "two", "enabled": True},
            ],
        },
    ],
)
def test_invalid_registries_fail(payload: dict[str, object], tmp_path: Path) -> None:
    with pytest.raises(PromptRegistryInvalidError):
        PromptRegistry.load(_write(tmp_path / "registry.json", payload))


def test_missing_and_disabled_prompt_errors(registry: PromptRegistry) -> None:
    with pytest.raises(PromptNotFoundError):
        registry.resolve("MISSING")
    with pytest.raises(PromptDisabledError):
        registry.resolve("TEST_DISABLED")


def test_production_gate_fails_before_any_alignment(registry: PromptRegistry) -> None:
    with pytest.raises(PromptRegistryNotReadyError):
        registry.require_ready("production", configured_ready=False)
    with pytest.raises(PromptRegistryNotReadyError):
        registry.require_ready("production", configured_ready=True)


def test_ready_registry_requires_explicit_config_flag(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "ready.json",
        {
            "registry_version": "research-v1",
            "status": "READY",
            "prompts": [{"prompt_id": "P1", "canonical_text": "Approved.", "enabled": True}],
        },
    )
    ready = PromptRegistry.load(path)
    with pytest.raises(PromptRegistryNotReadyError):
        ready.require_ready("production", configured_ready=False)
    ready.require_ready("production", configured_ready=True)


def test_registry_accepts_source_document_provenance(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "source.json",
        {
            "registry_version": "research-v1",
            "status": "DRAFT",
            "source_document": "reference.docx",
            "source_sha256": "a" * 64,
            "prompts": [{"prompt_id": "P1", "canonical_text": "Approved.", "enabled": True}],
        },
    )
    document = PromptRegistry.load(path).document
    assert document.source_document == "reference.docx"
    assert document.source_sha256 == "a" * 64
