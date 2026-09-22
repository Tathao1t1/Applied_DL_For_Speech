from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.schemas.principal import UploadPrincipal


@dataclass(frozen=True, slots=True)
class VerifiedToken:
    subject: str
    scopes: frozenset[str]


class TokenVerifier(Protocol):
    async def verify(self, token: str) -> VerifiedToken: ...


class RejectingTokenVerifier:
    """Secure default until a deployment injects its institutional verifier."""

    async def verify(self, token: str) -> VerifiedToken:
        del token
        raise UnauthorizedError("No production token verifier is configured")


async def authorize_upload(
    *,
    settings: Settings,
    authorization: str | None,
    debug_speaker_id: str | None,
    token_verifier: TokenVerifier,
) -> UploadPrincipal:
    if settings.environment in {"local", "test"} and debug_speaker_id:
        try:
            return UploadPrincipal(speaker_id=debug_speaker_id)
        except ValidationError as exc:
            raise UnauthorizedError("Invalid debug speaker identifier") from exc

    if not authorization:
        raise UnauthorizedError()
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise UnauthorizedError("Malformed bearer authorization")

    verified = await token_verifier.verify(token.strip())
    if "recording:upload" not in verified.scopes:
        raise ForbiddenError()
    try:
        return UploadPrincipal(speaker_id=verified.subject)
    except ValidationError as exc:
        raise UnauthorizedError("Token subject is not a valid speaker identifier") from exc
