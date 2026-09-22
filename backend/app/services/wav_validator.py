from __future__ import annotations

import struct
from dataclasses import dataclass

from app.core.errors import AudioValidationError


@dataclass(frozen=True, slots=True)
class WavInfo:
    audio_format: int
    channels: int
    sample_rate: int
    byte_rate: int
    block_align: int
    bits_per_sample: int
    data_bytes: int
    duration_ms: float


class StreamingWavValidator:
    """Incremental RIFF scanner that never retains the audio data chunk."""

    _MAX_FMT_BYTES = 1_024

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._state = "riff"
        self._current_chunk_id: bytes | None = None
        self._payload_remaining = 0
        self._padding_remaining = 0
        self._fmt_payload = bytearray()
        self._fmt_values: tuple[int, int, int, int, int, int] | None = None
        self._data_bytes: int | None = None
        self._riff_total_bytes: int | None = None
        self._declared_cursor = 0
        self.total_received = 0

    def feed(self, chunk: bytes) -> None:
        if not chunk:
            return
        self.total_received += len(chunk)
        if self._riff_total_bytes is not None and self.total_received > self._riff_total_bytes:
            raise AudioValidationError("Bytes exist beyond the declared RIFF container")
        self._buffer.extend(chunk)
        self._process_buffer()

    def finalize(self) -> WavInfo:
        self._process_buffer()
        if self._riff_total_bytes is None:
            raise AudioValidationError("Missing RIFF header")
        if self.total_received != self._riff_total_bytes:
            raise AudioValidationError("RIFF size does not match the uploaded file")
        if self._state != "chunk_header" or self._buffer:
            raise AudioValidationError("Truncated WAV chunk")
        if self._declared_cursor != self._riff_total_bytes:
            raise AudioValidationError("Malformed RIFF chunk sizes")
        if self._fmt_values is None:
            raise AudioValidationError("Missing fmt chunk")
        if self._data_bytes is None or self._data_bytes <= 0:
            raise AudioValidationError("Missing or empty data chunk")

        audio_format, channels, sample_rate, byte_rate, block_align, bits = self._fmt_values
        if audio_format != 3:
            raise AudioValidationError("WAV must use IEEE Float format code 3")
        if channels != 1:
            raise AudioValidationError("WAV must be mono")
        if bits != 32:
            raise AudioValidationError("WAV must contain 32-bit samples")
        if not 8_000 <= sample_rate <= 192_000:
            raise AudioValidationError("WAV sample rate is outside the supported range")
        expected_block_align = channels * bits // 8
        expected_byte_rate = sample_rate * expected_block_align
        if block_align != expected_block_align or byte_rate != expected_byte_rate:
            raise AudioValidationError("WAV rate/alignment fields are inconsistent")
        if self._data_bytes % block_align != 0:
            raise AudioValidationError("WAV data length is not sample-aligned")

        duration_ms = self._data_bytes / byte_rate * 1_000
        return WavInfo(
            audio_format=audio_format,
            channels=channels,
            sample_rate=sample_rate,
            byte_rate=byte_rate,
            block_align=block_align,
            bits_per_sample=bits,
            data_bytes=self._data_bytes,
            duration_ms=duration_ms,
        )

    def _process_buffer(self) -> None:
        while True:
            if self._state == "riff":
                if len(self._buffer) < 12:
                    return
                header = bytes(self._buffer[:12])
                del self._buffer[:12]
                if header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                    raise AudioValidationError("Invalid RIFF/WAVE signature")
                riff_size = struct.unpack_from("<I", header, 4)[0]
                self._riff_total_bytes = riff_size + 8
                if self._riff_total_bytes < 12:
                    raise AudioValidationError("Invalid RIFF size")
                if self.total_received > self._riff_total_bytes:
                    raise AudioValidationError("Bytes exist beyond the declared RIFF container")
                self._declared_cursor = 12
                self._state = "chunk_header"
                continue

            if self._state == "chunk_header":
                if len(self._buffer) < 8:
                    return
                chunk_id, chunk_size = struct.unpack_from("<4sI", self._buffer, 0)
                del self._buffer[:8]
                self._declared_cursor += 8 + chunk_size + (chunk_size & 1)
                if (
                    self._riff_total_bytes is not None
                    and self._declared_cursor > self._riff_total_bytes
                ):
                    raise AudioValidationError("A WAV chunk exceeds the RIFF boundary")
                if chunk_id == b"fmt ":
                    if self._fmt_values is not None or self._current_chunk_id == b"fmt ":
                        raise AudioValidationError("Duplicate fmt chunk")
                    if chunk_size < 16 or chunk_size > self._MAX_FMT_BYTES:
                        raise AudioValidationError("Invalid fmt chunk size")
                    self._fmt_payload.clear()
                elif chunk_id == b"data":
                    if self._data_bytes is not None:
                        raise AudioValidationError("Duplicate data chunk")
                    self._data_bytes = chunk_size
                self._current_chunk_id = chunk_id
                self._payload_remaining = chunk_size
                self._padding_remaining = chunk_size & 1
                self._state = "chunk_payload"
                continue

            if self._state == "chunk_payload":
                if self._payload_remaining:
                    available = min(len(self._buffer), self._payload_remaining)
                    if available == 0:
                        return
                    if self._current_chunk_id == b"fmt ":
                        self._fmt_payload.extend(self._buffer[:available])
                    del self._buffer[:available]
                    self._payload_remaining -= available
                    if self._payload_remaining:
                        return
                if self._current_chunk_id == b"fmt ":
                    self._fmt_values = struct.unpack_from("<HHIIHH", self._fmt_payload, 0)
                self._state = "chunk_padding"
                continue

            if self._state == "chunk_padding":
                if self._padding_remaining:
                    if not self._buffer:
                        return
                    del self._buffer[0]
                    self._padding_remaining = 0
                self._current_chunk_id = None
                self._state = "chunk_header"
                continue

            raise AudioValidationError("Invalid WAV parser state")
