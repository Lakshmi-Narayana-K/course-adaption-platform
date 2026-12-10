"""Symmetric encryption for secrets stored in the database (e.g. beta test credentials)."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

from adaptation.exceptions import DomainError


def _fernet() -> Fernet:
    key = settings.FIELD_ENCRYPTION_KEY or base64.urlsafe_b64encode(
        hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    ).decode()
    return Fernet(key)


def encrypt(plain_text: str) -> str:
    return _fernet().encrypt(plain_text.encode()).decode() if plain_text else ""


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as error:
        raise DomainError("The stored access details can't be decrypted with the current key.",
                          code="decryption_failed") from error
