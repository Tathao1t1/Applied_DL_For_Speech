from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import soundfile as sf

from app.alignment.mfa_runner import CommandResult, ValidationResult


def _command(arguments: tuple[str, ...]) -> CommandResult:
    now = datetime.now(timezone.utc).isoformat()
    return CommandResult(arguments, 0, "synthetic fixture", "", now, now, 0.0)


def _textgrid(duration: float, text: str) -> str:
    safe_text = text.replace('"', '""')
    return f'''File type = "ooTextFile"
Object class = "TextGrid"

xmin = 0
xmax = {duration:.9f}
tiers? <exists>
size = 2
item []:
    item [1]:
        class = "IntervalTier"
        name = "words"
        xmin = 0
        xmax = {duration:.9f}
        intervals: size = 1
        intervals [1]:
            xmin = 0
            xmax = {duration:.9f}
            text = "{safe_text}"
    item [2]:
        class = "IntervalTier"
        name = "phones"
        xmin = 0
        xmax = {duration:.9f}
        intervals: size = 1
        intervals [1]:
            xmin = 0
            xmax = {duration:.9f}
            text = "AH0"
'''


class DevelopmentFixtureMfaRunner:
    """Generates parser fixtures only; it does not perform forced alignment."""

    def check_version(self) -> str:
        return "DEVELOPMENT_FIXTURE_NOT_MFA"

    def validate(
        self,
        *,
        batch_id: str,
        corpus_path: Path,
        validation_output: Path,
        expected_files: int,
        speaker_count: int,
    ) -> ValidationResult:
        del batch_id
        validation_output.mkdir(parents=True, exist_ok=True)
        return ValidationResult(
            command=_command(("fixture-mfa", "validate", str(corpus_path))),
            expected_files=expected_files,
            wav_files=len(tuple(corpus_path.glob("*/*.wav"))),
            lab_files=len(tuple(corpus_path.glob("*/*.lab"))),
            speaker_count=speaker_count,
            oov_words=(),
        )

    def align(self, *, batch_id: str, corpus_path: Path, alignment_output: Path) -> CommandResult:
        del batch_id
        for wav_path in corpus_path.glob("*/*.wav"):
            speaker_dir = alignment_output / wav_path.parent.name
            speaker_dir.mkdir(parents=True, exist_ok=True)
            text = wav_path.with_suffix(".lab").read_text(encoding="utf-8")
            duration = float(sf.info(wav_path).duration)
            (speaker_dir / f"{wav_path.stem}.TextGrid").write_text(
                _textgrid(duration, text), encoding="utf-8"
            )
        return _command(("fixture-mfa", "align", str(corpus_path)))
