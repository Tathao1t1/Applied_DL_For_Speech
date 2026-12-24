from __future__ import annotations


class ProcessingError(Exception):
    code = "PROCESSING_ERROR"

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.code)


class ScientificProcessingError(ProcessingError):
    pass


class TransientProcessingError(ProcessingError):
    pass


class SourceNotFoundError(ScientificProcessingError):
    code = "SOURCE_NOT_FOUND"


class SourceHashMismatchError(ScientificProcessingError):
    code = "SOURCE_HASH_MISMATCH"


class SourceWavInvalidError(ScientificProcessingError):
    code = "SOURCE_WAV_INVALID"


class SourceNotMonoError(ScientificProcessingError):
    code = "SOURCE_NOT_MONO"


class SourceEncodingError(ScientificProcessingError):
    code = "SOURCE_ENCODING_UNSUPPORTED"


class SourceNonfiniteError(ScientificProcessingError):
    code = "SOURCE_NONFINITE_SAMPLE"


class OutputQcError(ScientificProcessingError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class ExistingDerivativeMismatchError(ScientificProcessingError):
    code = "EXISTING_DERIVATIVE_MISMATCH"


class TransientStorageError(TransientProcessingError):
    code = "STORAGE_TRANSIENT_FAILURE"


class PublicationPreconditionError(TransientProcessingError):
    code = "PUBLICATION_PRECONDITION_FAILED"
