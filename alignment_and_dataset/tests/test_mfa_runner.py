from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.alignment.mfa_runner import MfaRunner
from app.core.config import Settings
from app.core.errors import (
    MfaAlignmentFailedError,
    MfaNotInstalledError,
    MfaOovFoundError,
    MfaValidationTimeoutError,
)
from app.storage.local import LocalPhase4Storage


def test_environment_check_uses_argument_array_and_no_shell(
    settings: Settings, storage: LocalPhase4Storage, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = MagicMock(return_value=subprocess.CompletedProcess([], 0, "3.3.1\n", ""))
    monkeypatch.setattr(subprocess, "run", run)
    assert MfaRunner(settings, storage).check_version() == "3.3.1"
    assert run.call_args.args[0] == ["mfa", "version"]
    assert run.call_args.kwargs["shell"] is False


def test_environment_check_fails_when_executable_missing(
    settings: Settings, storage: LocalPhase4Storage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(subprocess, "run", MagicMock(side_effect=FileNotFoundError))
    with pytest.raises(MfaNotInstalledError):
        MfaRunner(settings, storage).check_version()


def test_validate_command_captures_logs_and_configuration(
    tmp_path: Path,
    settings: Settings,
    storage: LocalPhase4Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus = tmp_path / "corpus" / "SPK"
    corpus.mkdir(parents=True)
    (corpus / "r.wav").write_bytes(b"fixture")
    (corpus / "r.lab").write_text("test")
    run = MagicMock(return_value=subprocess.CompletedProcess([], 0, "valid", "warning"))
    monkeypatch.setattr(subprocess, "run", run)
    result = MfaRunner(settings, storage).validate(
        batch_id="ALIGN_TEST",
        corpus_path=corpus.parent,
        validation_output=tmp_path / "validation",
        expected_files=1,
        speaker_count=1,
    )
    arguments = run.call_args.args[0]
    assert arguments == [
        "mfa",
        "validate",
        str(corpus.parent),
        "english_us_arpa",
        "english_us_arpa",
        "--output_directory",
        str(tmp_path / "validation"),
    ]
    assert run.call_args.kwargs["shell"] is False
    assert run.call_args.kwargs["timeout"] == settings.mfa_validate_timeout_seconds
    assert result.passed is True
    stdout_log = settings.alignment_storage_root / "ALIGN_TEST/validation/stdout.log"
    assert stdout_log.read_text() == "valid"


def test_validation_oov_blocks_alignment_gate(
    tmp_path: Path,
    settings: Settings,
    storage: LocalPhase4Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpus = tmp_path / "corpus" / "SPK"
    corpus.mkdir(parents=True)
    (corpus / "r.wav").write_bytes(b"fixture")
    (corpus / "r.lab").write_text("test")
    output = tmp_path / "validation"
    output.mkdir()
    (output / "oovs_found.txt").write_text("UNKNOWN\n")
    monkeypatch.setattr(
        subprocess, "run", MagicMock(return_value=subprocess.CompletedProcess([], 0, "", ""))
    )
    with pytest.raises(MfaOovFoundError):
        MfaRunner(settings, storage).validate(
            batch_id="B",
            corpus_path=corpus.parent,
            validation_output=output,
            expected_files=1,
            speaker_count=1,
        )


def test_validate_timeout_is_structured(
    tmp_path: Path,
    settings: Settings,
    storage: LocalPhase4Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        MagicMock(side_effect=subprocess.TimeoutExpired(["mfa"], timeout=1)),
    )
    with pytest.raises(MfaValidationTimeoutError):
        MfaRunner(settings, storage).validate(
            batch_id="B",
            corpus_path=tmp_path,
            validation_output=tmp_path / "v",
            expected_files=0,
            speaker_count=0,
        )


def test_alignment_nonzero_return_is_structured(
    tmp_path: Path,
    settings: Settings,
    storage: LocalPhase4Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        subprocess, "run", MagicMock(return_value=subprocess.CompletedProcess([], 2, "", "bad"))
    )
    with pytest.raises(MfaAlignmentFailedError):
        MfaRunner(settings, storage).align(
            batch_id="B", corpus_path=tmp_path / "corpus", alignment_output=tmp_path / "out"
        )
