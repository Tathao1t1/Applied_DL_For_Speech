from __future__ import annotations

from collections.abc import Iterable

from app.alignment.schema import ParsedAlignment, PhoneInterval, WordInterval
from app.core.errors import AlignmentQcError, BoundaryInvalidError


def _validate_tier(
    intervals: Iterable[WordInterval | PhoneInterval], audio_duration: float, tolerance: float
) -> None:
    previous_start = -1.0
    previous_end = -1.0
    for interval in intervals:
        if interval.start_seconds < -tolerance:
            raise BoundaryInvalidError("Negative interval start")
        if interval.end_seconds + tolerance < interval.start_seconds:
            raise BoundaryInvalidError("Interval end precedes start")
        if interval.end_seconds > audio_duration + tolerance:
            raise BoundaryInvalidError("Interval exceeds audio duration")
        if interval.start_seconds + tolerance < previous_start:
            raise BoundaryInvalidError("Intervals are not monotonically ordered")
        if interval.start_seconds + tolerance < previous_end:
            raise BoundaryInvalidError("Intervals overlap or reverse")
        if interval.duration_seconds < -tolerance:
            raise BoundaryInvalidError("Negative duration")
        previous_start = interval.start_seconds
        previous_end = interval.end_seconds


def validate_alignment(
    alignment: ParsedAlignment, *, audio_duration: float, tolerance: float
) -> None:
    if not alignment.words or not alignment.phones:
        raise AlignmentQcError("Alignment tiers contain no labeled intervals")
    _validate_tier(alignment.words, audio_duration, tolerance)
    _validate_tier(alignment.phones, audio_duration, tolerance)


def reconcile_counts(expected: int, aligned: int, needs_review: int) -> dict[str, int]:
    if expected != aligned + needs_review:
        raise AlignmentQcError("Corpus accounting mismatch")
    return {
        "expected_recordings": expected,
        "aligned_recordings": aligned,
        "needs_review": needs_review,
    }
