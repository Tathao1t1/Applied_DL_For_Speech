from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from google.api_core.exceptions import PreconditionFailed

from app.core.exceptions import PublicationPreconditionError, SourceNotFoundError
from app.storage.gcs import GCSResearchStorage
from app.storage.local import LocalResearchStorage


def test_local_source_locator_cannot_escape_raw_master(tmp_path: Path) -> None:
    storage = LocalResearchStorage(tmp_path / "raw", tmp_path / "derived")
    with pytest.raises(SourceNotFoundError):
        storage.fetch_raw_master("../private.wav", tmp_path / "copy.wav")


def test_local_publication_uses_unique_temps_and_final_convention(tmp_path: Path) -> None:
    storage = LocalResearchStorage(tmp_path / "raw", tmp_path / "derived")
    first = storage.create_derivative_temp("abc")
    second = storage.create_derivative_temp("abc")
    assert first != second
    first.write_bytes(b"wav")
    locator = storage.publish_derived("abc", first)
    assert Path(locator).name == "abc_16k.wav"
    assert Path(locator).read_bytes() == b"wav"
    assert not first.exists()
    storage.discard_temp(second)


def test_gcs_publication_uses_create_precondition(tmp_path: Path) -> None:
    client = MagicMock()
    raw_bucket = MagicMock(name="raw")
    derived_bucket = MagicMock(name="derived")
    derived_bucket.name = "derived-bucket"
    client.bucket.side_effect = [raw_bucket, derived_bucket]
    blob = derived_bucket.blob.return_value
    source = tmp_path / "output.wav"
    source.write_bytes(b"wav")
    storage = GCSResearchStorage("raw-bucket", "derived-bucket", client=client)
    locator = storage.publish_derived("abc", source)
    blob.upload_from_filename.assert_called_once_with(
        str(source), if_generation_match=0, content_type="audio/wav"
    )
    assert locator == "gs://derived-bucket/derived-16k/abc.wav"


def test_gcs_precondition_is_reconciliation_signal(tmp_path: Path) -> None:
    client = MagicMock()
    raw_bucket = MagicMock()
    derived_bucket = MagicMock()
    client.bucket.side_effect = [raw_bucket, derived_bucket]
    error = PreconditionFailed("already exists")  # type: ignore[no-untyped-call]
    derived_bucket.blob.return_value.upload_from_filename.side_effect = error
    path = tmp_path / "output.wav"
    path.write_bytes(b"wav")
    storage = GCSResearchStorage("raw", "derived", client=client)
    with pytest.raises(PublicationPreconditionError):
        storage.publish_derived("abc", path)
