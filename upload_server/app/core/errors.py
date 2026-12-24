from __future__ import annotations


class IngestionError(Exception):
    status_code = 500
    error_code = "internal_error"
    public_message = "The recording could not be accepted."

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.public_message)
        self.detail = detail


class UnauthorizedError(IngestionError):
    status_code = 401
    error_code = "unauthorized"
    public_message = "Upload authorization is required."


class ForbiddenError(IngestionError):
    status_code = 403
    error_code = "forbidden"
    public_message = "This authorization cannot upload recordings."


class PayloadTooLargeError(IngestionError):
    status_code = 413
    error_code = "payload_too_large"
    public_message = "The recording is too large."


class MetadataValidationError(IngestionError):
    status_code = 422
    error_code = "invalid_metadata"
    public_message = "The recording metadata is invalid."


class AudioValidationError(IngestionError):
    status_code = 422
    error_code = "invalid_audio"
    public_message = "The audio file is not a valid research recording."


class MultipartValidationError(IngestionError):
    status_code = 422
    error_code = "invalid_multipart"
    public_message = "The upload must contain one audio_file and one metadata field."


class IdempotencyKeyError(IngestionError):
    status_code = 422
    error_code = "invalid_idempotency_key"
    public_message = "The idempotency key is invalid."


class ConsentValidationError(IngestionError):
    status_code = 422
    error_code = "invalid_consent"
    public_message = "The consent record is invalid."


class ConsentConflictError(IngestionError):
    status_code = 409
    error_code = "consent_exists"
    public_message = "This consent record has already been saved."


class StorageError(IngestionError):
    status_code = 500
    error_code = "storage_error"
    public_message = "The recording could not be saved."
