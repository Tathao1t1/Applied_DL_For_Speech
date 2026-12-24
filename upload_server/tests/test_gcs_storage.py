from __future__ import annotations

import io
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.core.errors import ConsentConflictError, StorageError
from app.storage.gcs import GCSResearchStorage


class PersistingWriter(io.BytesIO):
    def __init__(self, objects: dict[str, bytes], name: str) -> None:
        super().__init__()
        self.objects = objects
        self.name = name

    def close(self) -> None:
        if not self.closed:
            self.objects[self.name] = self.getvalue()
        super().close()


class FakeBlob:
    def __init__(self, bucket: FakeBucket, name: str) -> None:
        self.bucket = bucket
        self.name = name

    def open(self, mode: str, **kwargs: Any) -> PersistingWriter:
        assert mode == "wb"
        assert kwargs["if_generation_match"] == 0
        if self.name in self.bucket.objects:
            raise FileExistsError(self.name)
        return PersistingWriter(self.bucket.objects, self.name)

    def upload_from_string(self, value: bytes, **kwargs: Any) -> None:
        assert kwargs["if_generation_match"] == 0
        if self.name in self.bucket.objects:
            raise FileExistsError(self.name)
        self.bucket.objects[self.name] = bytes(value)

    def delete(self) -> None:
        self.bucket.objects.pop(self.name, None)

    def exists(self) -> bool:
        return self.name in self.bucket.objects


class FakeBucket:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail_copy_to: str | None = None

    def blob(self, name: str, **kwargs: Any) -> FakeBlob:
        del kwargs
        return FakeBlob(self, name)

    def copy_blob(
        self,
        source: FakeBlob,
        destination_bucket: FakeBucket,
        destination_name: str,
        **kwargs: Any,
    ) -> FakeBlob:
        assert destination_bucket is self
        assert kwargs["if_generation_match"] == 0
        if destination_name == self.fail_copy_to:
            raise OSError("simulated copy failure")
        if destination_name in self.objects:
            raise FileExistsError(destination_name)
        self.objects[destination_name] = self.objects[source.name]
        return FakeBlob(self, destination_name)


class FakeClient:
    def __init__(self, bucket: FakeBucket) -> None:
        self.test_bucket = bucket

    def bucket(self, name: str) -> FakeBucket:
        assert name == "private-test-bucket"
        return self.test_bucket


async def chunks() -> AsyncIterator[bytes]:
    yield b"research "
    yield b"master"


@pytest.mark.asyncio
async def test_gcs_stage_commit_and_idempotency_marker() -> None:
    bucket = FakeBucket()
    storage = GCSResearchStorage("private-test-bucket", client=FakeClient(bucket))
    recording_id = "550e8400-e29b-41d4-a716-446655440000"
    staged = await storage.stage_audio(recording_id, chunks())
    await storage.commit(staged, b"{}", "a" * 64)
    assert bucket.objects[f"RAW_MASTER/{recording_id}.wav"] == b"research master"
    assert bucket.objects[f"RAW_MASTER/{recording_id}.json"] == b"{}"
    assert await storage.idempotency_committed("a" * 64)
    assert not any(name.startswith("STAGING/") for name in bucket.objects)


@pytest.mark.asyncio
async def test_gcs_commit_removes_partial_final_objects() -> None:
    bucket = FakeBucket()
    storage = GCSResearchStorage("private-test-bucket", client=FakeClient(bucket))
    recording_id = "550e8400-e29b-41d4-a716-446655440000"
    bucket.fail_copy_to = f"RAW_MASTER/{recording_id}.json"
    staged = await storage.stage_audio(recording_id, chunks())
    with pytest.raises(StorageError):
        await storage.commit(staged, b"{}", None)
    assert not any(name.startswith("RAW_MASTER/") for name in bucket.objects)
    assert not any(name.startswith("STAGING/") for name in bucket.objects)


class TwoBucketClient:
    def __init__(self) -> None:
        self.buckets = {"private-test-bucket": FakeBucket(), "private-consent-bucket": FakeBucket()}

    def bucket(self, name: str) -> FakeBucket:
        return self.buckets[name]


@pytest.mark.asyncio
async def test_gcs_consent_goes_to_its_own_bucket_write_once() -> None:
    client = TwoBucketClient()
    storage = GCSResearchStorage(
        "private-test-bucket", client=client, consent_bucket_name="private-consent-bucket"
    )
    await storage.store_consent("SPK_001", "CNS_x", b"{}")
    assert client.buckets["private-consent-bucket"].objects == {"CONSENT/SPK_001/CNS_x.json": b"{}"}
    assert client.buckets["private-test-bucket"].objects == {}
    with pytest.raises((ConsentConflictError, StorageError)):
        await storage.store_consent("SPK_001", "CNS_x", b"{}")

