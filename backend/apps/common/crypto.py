"""AES-256-GCM encryption for files at rest (attachments, archives, official reports)."""
import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

_MAGIC = b"JCA1"


def _key() -> bytes:
    key = base64.b64decode(settings.FILE_ENCRYPTION_KEY)
    if len(key) != 32:
        raise ValueError("JCA_FILE_ENCRYPTION_KEY must decode to 32 bytes (AES-256)")
    return key


def encrypt(data: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    return _MAGIC + nonce + AESGCM(_key()).encrypt(nonce, data, aad or None)


def decrypt(blob: bytes, aad: bytes = b"") -> bytes:
    if not blob.startswith(_MAGIC):
        raise ValueError("Not an encrypted JCA blob")
    nonce, ct = blob[4:16], blob[16:]
    return AESGCM(_key()).decrypt(nonce, ct, aad or None)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
