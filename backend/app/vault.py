"""Vault crypto + per-session DEK cache.

M2: AES-256-GCM with a master-password-derived MK, wrapping a random DEK
that lives in process memory keyed by session id. Site login password and
vault master password are separate credentials (M1 + M2 layered).

Threat model: stolen DB / backup leaks reveal only ciphertext. Process
memory is trusted (not E2EE). Master password is never stored; verifier is
HMAC-SHA256(MK, "inbox-vault-v1") so a timing-safe compare is possible.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
from hashlib import sha256
from typing import Optional

from argon2.low_level import Type, hash_secret
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy.orm import Session

from .models import Session as SessionModel, Setting

# ---- Tunables (see design v2 §6.1) ----
VAULT_KDF_TIME_COST = 3
VAULT_KDF_MEMORY_COST = 64 * 1024  # 64 MiB
VAULT_KDF_PARALLELISM = 2
VAULT_KEY_LEN = 32  # 256-bit; used for both MK and DEK
VAULT_SALT_LEN = 16
VAULT_IV_LEN = 12   # AES-GCM standard

SETTING_VAULT_SALT = "vault_salt"
SETTING_VAULT_VERIFIER = "vault_verifier"
SETTING_VAULT_ENCRYPTED_DEK = "vault_encrypted_dek"
SETTING_VAULT_KDF_PARAMS = "vault_kdf_params"

ALL_VAULT_KEYS = (
    SETTING_VAULT_SALT,
    SETTING_VAULT_VERIFIER,
    SETTING_VAULT_ENCRYPTED_DEK,
    SETTING_VAULT_KDF_PARAMS,
)

VERIFIER_LABEL = b"inbox-vault-v1"
MIN_MASTER_PASSWORD = 8

# Per-session DEK cache. Process-local; gone on restart.
_DEK_CACHE: dict[str, bytes] = {}


def _default_kdf_params() -> dict:
    return {
        "time_cost": VAULT_KDF_TIME_COST,
        "memory_cost": VAULT_KDF_MEMORY_COST,
        "parallelism": VAULT_KDF_PARALLELISM,
    }


def _derive_mk(password: str, salt: bytes, params: dict) -> bytes:
    """Argon2id raw 32-byte key.

    argon2-cffi's hash_secret only returns the encoded PHC string; we
    need raw 32 bytes for symmetric use, so call the C API directly with
    encoded=NULL and a hash buffer of exactly VAULT_KEY_LEN bytes.
    """
    from argon2.low_level import lib as _argon2_lib
    from argon2.low_level import ffi as _argon2_ffi
    secret = password.encode("utf-8")
    hash_buf = _argon2_ffi.new("uint8_t[]", VAULT_KEY_LEN)
    rv = _argon2_lib.argon2_hash(
        params["time_cost"],
        params["memory_cost"],
        params["parallelism"],
        _argon2_ffi.new("uint8_t[]", secret), len(secret),
        _argon2_ffi.new("uint8_t[]", salt), len(salt),
        hash_buf, VAULT_KEY_LEN,
        _argon2_ffi.NULL, 0,
        Type.ID.value,
        19,
    )
    if rv != _argon2_lib.ARGON2_OK:
        from argon2.exceptions import HashingError
        raise HashingError("argon2_hash failed: rc=" + str(rv))
    return bytes(_argon2_ffi.buffer(hash_buf, VAULT_KEY_LEN))


def _make_verifier(mk: bytes) -> bytes:
    return hmac.new(mk, VERIFIER_LABEL, sha256).digest()


def _encrypt_with_key(key: bytes, plaintext: bytes) -> bytes:
    """AES-256-GCM. Output: iv(12) || ciphertext || tag(16)."""
    iv = secrets.token_bytes(VAULT_IV_LEN)
    return iv + AESGCM(key).encrypt(iv, plaintext, None)


def _decrypt_with_key(key: bytes, blob: bytes) -> bytes:
    if len(blob) < VAULT_IV_LEN + 16:
        raise ValueError("ciphertext too short")
    iv = blob[:VAULT_IV_LEN]
    ct = blob[VAULT_IV_LEN:]
    return AESGCM(key).decrypt(iv, ct, None)


def _get_settings(db: Session, keys: tuple) -> dict:
    rows = db.query(Setting).filter(Setting.key.in_(keys)).all()
    return {r.key: bytes(r.value) for r in rows}


def is_vault_setup(db: Session) -> bool:
    rows = db.query(Setting).filter(Setting.key.in_(ALL_VAULT_KEYS)).count()
    return rows == len(ALL_VAULT_KEYS)


def setup_vault(db: Session, password: str) -> None:
    """Initialize vault. Raises ValueError on bad input or double-setup."""
    if is_vault_setup(db):
        raise ValueError("vault already set up")
    if len(password) < MIN_MASTER_PASSWORD:
        raise ValueError("master password too short (min " + str(MIN_MASTER_PASSWORD) + ")")
    salt = secrets.token_bytes(VAULT_SALT_LEN)
    params = _default_kdf_params()
    mk = _derive_mk(password, salt, params)
    dek = secrets.token_bytes(VAULT_KEY_LEN)
    encrypted_dek = _encrypt_with_key(mk, dek)
    verifier = _make_verifier(mk)

    db.add(Setting(key=SETTING_VAULT_SALT, value=salt))
    db.add(Setting(key=SETTING_VAULT_VERIFIER, value=verifier))
    db.add(Setting(key=SETTING_VAULT_ENCRYPTED_DEK, value=encrypted_dek))
    db.add(Setting(
        key=SETTING_VAULT_KDF_PARAMS,
        value=json.dumps(params, sort_keys=True).encode("utf-8"),
    ))
    db.commit()
    # Wipe the MK; only DEK and verifier matter from here on.
    # (Python does not let us zero bytes reliably; rely on short lifetime.)


def unlock_vault(db: Session, session_id: str, password: str) -> bool:
    """Try to unlock. On success, caches the DEK for this session and
    returns True. On wrong password, returns False."""
    if not is_vault_setup(db):
        return False
    settings = _get_settings(db, ALL_VAULT_KEYS)
    try:
        params = json.loads(settings[SETTING_VAULT_KDF_PARAMS].decode("utf-8"))
    except Exception:
        return False
    mk = _derive_mk(password, settings[SETTING_VAULT_SALT], params)
    expected = settings[SETTING_VAULT_VERIFIER]
    got = _make_verifier(mk)
    if not hmac.compare_digest(expected, got):
        return False
    try:
        dek = _decrypt_with_key(mk, settings[SETTING_VAULT_ENCRYPTED_DEK])
    except Exception:
        return False
    _DEK_CACHE[session_id] = dek
    return True


def lock_vault(session_id: str) -> None:
    _DEK_CACHE.pop(session_id, None)


def get_dek(session_id: str) -> Optional[bytes]:
    return _DEK_CACHE.get(session_id)


def encrypt_text(dek: bytes, plaintext: str) -> bytes:
    return _encrypt_with_key(dek, plaintext.encode("utf-8"))


def decrypt_text(dek: bytes, blob: bytes) -> str:
    return _decrypt_with_key(dek, blob).decode("utf-8")


def active_session_ids(db: Session) -> set:
    """Snapshot of valid session ids, used to garbage-collect stale DEKs."""
    return {row[0] for row in db.query(SessionModel.id).all()}


def gc_dek_cache(db: Session) -> int:
    """Drop DEK entries whose session is gone. Returns count purged."""
    alive = active_session_ids(db)
    stale = [sid for sid in _DEK_CACHE if sid not in alive]
    for sid in stale:
        _DEK_CACHE.pop(sid, None)
    return len(stale)

