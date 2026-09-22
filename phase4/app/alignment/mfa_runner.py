from __future__ import annotations

import subprocess
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.errors import (
    MfaAlignmentFailedError,
    MfaAlignmentTimeoutError,
    MfaNotInstalledError,
    MfaOovFoundError,
    MfaValidationFailedError,
    MfaValidationTimeoutError,
)
from app.storage.base import Phase4Storage


@dataclass(frozen=True, slots=True)
class CommandResult:
    arguments: tuple[str, ...]
    return_code: int
    stdout: str
    stderr: str
    started_at: str
    ended_at: str
    duration_seconds: float

    def summary(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("stdout")
        payload.pop("stderr")
        return payload


@dataclass(frozen=True, slots=True)
class ValidationResult:
    command: CommandResult
    expected_files: int
    wav_files: int
    lab_files: int
    speaker_count: int
    oov_words: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return (
            self.command.return_code == 0
            and self.wav_files == self.expected_files
            and self.lab_files == self.expected_files
            and not self.oov_words
        )

    def summary(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "expected_files": self.expected_files,
            "wav_files": self.wav_files,
            "lab_files": self.lab_files,
            "speaker_count": self.speaker_count,
            "oov_count": len(self.oov_words),
            "oov_words": list(self.oov_words),
            "command": self.command.summary(),
        }


class MfaRunner:
    def __init__(self, settings: Settings, storage: Phase4Storage) -> None:
        self.settings = settings
        self.storage = storage

    def check_version(self) -> str:
        try:
            result = subprocess.run(  # noqa: S603 - admin-configured executable, no shell
                [self.settings.mfa_executable, "version"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
                shell=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise MfaNotInstalledError() from exc
        if result.returncode != 0:
            raise MfaNotInstalledError()
        return (result.stdout or result.stderr).strip()

    def validate(
        self,
        *,
        batch_id: str,
        corpus_path: Path,
        validation_output: Path,
        expected_files: int,
        speaker_count: int,
    ) -> ValidationResult:
        validation_output.mkdir(parents=True, exist_ok=True)
        arguments = [
            self.settings.mfa_executable,
            "validate",
            str(corpus_path),
            self.settings.mfa_dictionary,
            self.settings.mfa_acoustic_model,
            "--output_directory",
            str(validation_output),
            *self._config_arguments(),
        ]
        command = self._execute(
            arguments,
            self.settings.mfa_validate_timeout_seconds,
            MfaValidationTimeoutError,
        )
        self._persist_command(batch_id, "validation", command)
        oov_file = validation_output / "oovs_found.txt"
        oov_words = self._read_oovs(oov_file)
        result = ValidationResult(
            command=command,
            expected_files=expected_files,
            wav_files=len(tuple(corpus_path.glob("*/*.wav"))),
            lab_files=len(tuple(corpus_path.glob("*/*.lab"))),
            speaker_count=speaker_count,
            oov_words=oov_words,
        )
        self.storage.store_json(batch_id, "validation/summary.json", result.summary())
        if oov_words:
            raise MfaOovFoundError(",".join(oov_words))
        if not result.passed:
            raise MfaValidationFailedError()
        return result

    def align(
        self,
        *,
        batch_id: str,
        corpus_path: Path,
        alignment_output: Path,
    ) -> CommandResult:
        alignment_output.mkdir(parents=True, exist_ok=True)
        arguments = [
            self.settings.mfa_executable,
            "align",
            str(corpus_path),
            self.settings.mfa_dictionary,
            self.settings.mfa_acoustic_model,
            str(alignment_output),
            "--clean",
            *self._config_arguments(),
        ]
        command = self._execute(
            arguments,
            self.settings.mfa_align_timeout_seconds,
            MfaAlignmentTimeoutError,
        )
        self._persist_command(batch_id, "alignment", command)
        self.storage.store_json(batch_id, "alignment/summary.json", command.summary())
        if command.return_code != 0:
            raise MfaAlignmentFailedError()
        return command

    def _config_arguments(self) -> list[str]:
        if self.settings.mfa_config_path is None:
            return []
        return ["--config_path", str(self.settings.mfa_config_path)]

    @staticmethod
    def _execute(
        arguments: list[str], timeout: int, timeout_error: type[Exception]
    ) -> CommandResult:
        started = datetime.now(timezone.utc)
        clock = time.perf_counter()
        try:
            result = subprocess.run(  # noqa: S603 - admin-configured arguments, no shell
                arguments,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise timeout_error() from exc
        ended = datetime.now(timezone.utc)
        return CommandResult(
            arguments=tuple(arguments),
            return_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
            started_at=started.isoformat(),
            ended_at=ended.isoformat(),
            duration_seconds=time.perf_counter() - clock,
        )

    def _persist_command(self, batch_id: str, stage: str, command: CommandResult) -> None:
        self.storage.store_text(batch_id, f"{stage}/stdout.log", command.stdout)
        self.storage.store_text(batch_id, f"{stage}/stderr.log", command.stderr)

    @staticmethod
    def _read_oovs(path: Path) -> tuple[str, ...]:
        if not path.exists():
            return ()
        return tuple(
            sorted({line.strip() for line in path.read_text().splitlines() if line.strip()})
        )
