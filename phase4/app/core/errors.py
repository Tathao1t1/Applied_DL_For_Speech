from __future__ import annotations


class Phase4Error(Exception):
    code = "PHASE4_ERROR"

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.code)


class PromptRegistryNotReadyError(Phase4Error):
    code = "PROMPT_REGISTRY_NOT_READY"


class PromptRegistryInvalidError(Phase4Error):
    code = "PROMPT_REGISTRY_INVALID"


class PromptNotFoundError(Phase4Error):
    code = "PROMPT_NOT_FOUND"


class PromptDisabledError(Phase4Error):
    code = "PROMPT_DISABLED"


class ManifestError(Phase4Error):
    code = "MANIFEST_INVALID"


class DerivedNotReadyError(Phase4Error):
    code = "DERIVED_NOT_READY"


class DerivedAudioMissingError(Phase4Error):
    code = "DERIVED_AUDIO_MISSING"


class DerivedHashMismatchError(Phase4Error):
    code = "DERIVED_HASH_MISMATCH"


class MfaNotInstalledError(Phase4Error):
    code = "MFA_NOT_INSTALLED"


class MfaCorpusBuildError(Phase4Error):
    code = "MFA_CORPUS_BUILD_FAILED"


class MfaValidationFailedError(Phase4Error):
    code = "MFA_VALIDATION_FAILED"


class MfaValidationTimeoutError(Phase4Error):
    code = "MFA_VALIDATION_TIMEOUT"


class MfaOovFoundError(Phase4Error):
    code = "MFA_OOV_FOUND"


class MfaAlignmentFailedError(Phase4Error):
    code = "MFA_ALIGNMENT_FAILED"


class MfaAlignmentTimeoutError(Phase4Error):
    code = "MFA_ALIGNMENT_TIMEOUT"


class TextGridMissingError(Phase4Error):
    code = "TEXTGRID_MISSING"


class TextGridParseError(Phase4Error):
    code = "TEXTGRID_PARSE_FAILED"


class WordTierMissingError(Phase4Error):
    code = "WORD_TIER_MISSING"


class PhoneTierMissingError(Phase4Error):
    code = "PHONE_TIER_MISSING"


class BoundaryInvalidError(Phase4Error):
    code = "BOUNDARY_INVALID"


class AlignmentQcError(Phase4Error):
    code = "ALIGNMENT_QC_FAILED"


class DatasetBuildError(Phase4Error):
    code = "DATASET_BUILD_FAILED"
