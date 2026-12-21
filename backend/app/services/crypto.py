"""Application-level encryption at rest for restricted datasets.

Files of datasets whose access mode is *restricted* are encrypted with Fernet (AES-128-CBC with an HMAC-SHA256
authentication tag) before they are written to HDFS, and stored in the ``secure`` zone instead of ``raw``.
The key (DATA_ENCRYPTION_KEY in backend/.env) never leaves the application server: HDFS administrators and
anyone copying the blocks see only ciphertext. Restricted datasets are therefore not readable by Hadoop
MapReduce jobs, which process the plaintext ``raw`` zone only."""
from __future__ import annotations

import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from ..core.config import get_settings

SUFFIX = ".enc"


@lru_cache
def _fernet() -> Fernet | None:
    key = get_settings().data_encryption_key
    return Fernet(key.encode()) if key else None


def enabled() -> bool:
    return _fernet() is not None


def encrypt(data: bytes) -> bytes:
    f = _fernet()
    if f is None:
        raise RuntimeError("DATA_ENCRYPTION_KEY is not configured")
    return f.encrypt(data)


def decrypt(data: bytes) -> bytes:
    f = _fernet()
    if f is None:
        raise RuntimeError("DATA_ENCRYPTION_KEY is not configured")
    try:
        return f.decrypt(data)
    except InvalidToken as e:
        raise ValueError("Encrypted file failed authentication (wrong key or tampered data)") from e


def read_plain(storage, path: str) -> bytes:
    """Read a stored file, decrypting it when it lives encrypted at rest."""
    data = storage.read_bytes(path)
    return decrypt(data) if path.endswith(SUFFIX) else data


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
