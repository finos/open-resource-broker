"""Admin credential for local browser login: generation, storage and verification.

One admin password per install.  Only an scrypt hash is stored, in
``<config dir>/admin_credential.json`` (mode 0600) next to a ``session_key`` that
signs login sessions.  Changing the password replaces both, which ends every
existing session at once.

Login is served by processes other than the one that generated the credential
(embedded, dev and split UI children, uvicorn workers).  When the credential
cannot live in a file, the parent hands the hash and key to its children through
the environment (never the password); :func:`load_credential` is the single reader.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import stat
import tempfile
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from orb.config.platform_dirs import get_config_location, get_work_location
from orb.domain.base.exceptions import ConfigurationError
from orb.infrastructure.logging.logger import get_logger

CREDENTIAL_FILE = "admin_credential.json"
HANDOFF_FILE_NAME = "admin_password.txt"
HANDOFF_ENV = "ORB_ADMIN_CREDENTIAL_HANDOFF"

_SCRYPT_N = 2**15
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_MAXMEM = 64 * 1024 * 1024
_SALT_BYTES = 16
_KEY_BYTES = 32
_PASSWORD_BYTES = 18
_MAX_CONCURRENT_VERIFICATIONS = 4
_ACQUIRE_TIMEOUT_SECONDS = 2.0

_logger = get_logger(__name__)


class LoginBusy(Exception):
    """Too many password verifications are running to start another."""


@dataclass(frozen=True)
class Credential:
    """The stored admin credential."""

    password_hash: str
    session_key: bytes


# Used when the credential cannot be written to a file; set by ensure_admin_credential.
_holder: Optional[Credential] = None


def hash_password(password: str) -> str:
    """Return ``scrypt$n$r$p$salt$hash`` for *password* with a fresh random salt."""
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        maxmem=_SCRYPT_MAXMEM,
        dklen=_KEY_BYTES,
    )
    return "$".join(
        [
            "scrypt",
            str(_SCRYPT_N),
            str(_SCRYPT_R),
            str(_SCRYPT_P),
            base64.b64encode(salt).decode(),
            base64.b64encode(digest).decode(),
        ]
    )


def verify_password(password: str, stored: str) -> bool:
    """Return True when *password* matches *stored*; a malformed *stored* never matches."""
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest_b64, validate=True)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=base64.b64decode(salt_b64, validate=True),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=_SCRYPT_MAXMEM,
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


_semaphores: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
    weakref.WeakKeyDictionary()
)


async def verify_password_async(password: str, stored: str) -> bool:
    """Verify off the event loop, with at most four verifications at a time.

    Each verification costs about 32 MiB, so the bound keeps memory fixed however
    many callers arrive.

    Raises:
        LoginBusy: No slot became free within the acquire timeout.
    """
    loop = asyncio.get_running_loop()
    semaphore = _semaphores.setdefault(loop, asyncio.Semaphore(_MAX_CONCURRENT_VERIFICATIONS))
    try:
        await asyncio.wait_for(semaphore.acquire(), _ACQUIRE_TIMEOUT_SECONDS)
    except asyncio.TimeoutError as exc:
        raise LoginBusy("login is busy") from exc
    try:
        return await asyncio.to_thread(verify_password, password, stored)
    finally:
        semaphore.release()


def credential_path() -> Path:
    """Return where the credential file lives."""
    return get_config_location() / CREDENTIAL_FILE


def _encode(credential: Credential) -> dict[str, str]:
    return {
        "password_hash": credential.password_hash,
        "session_key": base64.b64encode(credential.session_key).decode(),
    }


def _decode(data: Any) -> Credential:
    if not isinstance(data, dict):
        raise ValueError("not an object")
    password_hash = data["password_hash"]
    session_key = base64.b64decode(data["session_key"], validate=True)
    if not isinstance(password_hash, str) or len(session_key) < _KEY_BYTES:
        raise ValueError("unusable credential")
    return Credential(password_hash=password_hash, session_key=session_key)


def _read_file(path: Path) -> Credential:
    """Read the credential file, refusing one that other users can read or that is malformed."""
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        _logger.error(
            "Admin login file %s is readable by other users; run `chmod 600 %s`. "
            "Local login is unavailable until then.",
            path,
            path,
        )
        raise ConfigurationError(
            f"Admin credential file {path} must not be group or world readable"
        )
    try:
        return _decode(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, KeyError, TypeError) as exc:
        _logger.error("Admin login file %s is not valid", path)
        raise ConfigurationError(f"Admin credential file {path} is not valid") from exc


def load_credential() -> Optional[Credential]:
    """Return the admin credential, or None when none exists.

    Order: the file, then ``ORB_ADMIN_CREDENTIAL_HANDOFF``, then the in-process
    holder.  A file that exists but is unusable raises instead of falling through,
    so a damaged credential is never silently replaced by another one.

    Raises:
        ConfigurationError: The file is readable by other users or malformed.
    """
    path = credential_path()
    if path.exists():
        return _read_file(path)
    handed_off = os.environ.get(HANDOFF_ENV)
    if handed_off:
        try:
            return _decode(json.loads(handed_off))
        except (ValueError, KeyError, TypeError):
            _logger.error("%s does not hold a valid credential", HANDOFF_ENV)
            return None
    return _holder


def write_credential(password_hash: str) -> Credential:
    """Store *password_hash* with a new session key, replacing any existing credential.

    The file is created with mode 0600 from the start and moved into place atomically.

    Raises:
        ConfigurationError: The file cannot be written.
    """
    credential = Credential(
        password_hash=password_hash, session_key=secrets.token_bytes(_KEY_BYTES)
    )
    path = credential_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".admin_credential.")
        _write_private_file(fd, temp_name, path, json.dumps(_encode(credential)))
    except OSError as exc:
        raise ConfigurationError(f"Cannot write the admin credential to {path}: {exc}") from exc
    return credential


def _write_private_file(fd: int, temp_name: str, target: Path, content: str) -> None:
    """Write *content* to the open temp file as mode 0600 and move it onto *target*.

    The temp file is removed unless the move completed, including on KeyboardInterrupt.
    """
    done = False
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temp_name, target)
        done = True
    finally:
        if not done:
            Path(temp_name).unlink(missing_ok=True)


def password_handoff_path() -> Path:
    """Return where the generated admin password file goes, creating its directory.

    The file goes next to the credential, or in the work directory when the config
    directory is not writable.

    Raises:
        ConfigurationError: Neither directory is writable.
    """
    for directory in (get_config_location(), get_work_location()):
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        if os.access(directory, os.W_OK):
            return directory / HANDOFF_FILE_NAME
    raise ConfigurationError("Cannot write the generated admin password: no writable directory")


def write_password_handoff(generated: str) -> Path:
    """Write a generated admin password to a mode 0600 file and return its path.

    The file is at :func:`password_handoff_path` and replaces any earlier hand-over
    file.  Delete it once the password is saved or changed with ``orb auth set-password``.

    Raises:
        ConfigurationError: The directory is not writable.
    """
    target = password_handoff_path()
    try:
        fd, temp_name = tempfile.mkstemp(dir=target.parent, prefix=".admin_password.")
        _write_private_file(fd, temp_name, target, generated + "\n")
    except OSError as exc:
        raise ConfigurationError(f"Cannot write the generated admin password: {exc}") from exc
    return target


def ensure_admin_credential(local_login: Any) -> Optional[str]:
    """Create the admin credential on first start and return the password, once.

    Does nothing unless ``local_login.enabled``.  An existing credential is never
    replaced, whatever its state; a damaged one raises from :func:`load_credential`.
    When the file cannot be written, or ``persist_credential`` is false, the hash
    and key are kept for this process and handed to its children (see
    :func:`handoff_env`).

    Returns:
        The generated password, or None when nothing was generated.
    """
    global _holder
    if local_login.enabled is not True:
        return None
    if load_credential() is not None:
        return None
    password = secrets.token_urlsafe(_PASSWORD_BYTES)
    password_hash = hash_password(password)
    if local_login.persist_credential:
        try:
            write_credential(password_hash)
            return password
        except ConfigurationError as exc:
            _logger.warning("%s; keeping the credential in memory for this run", exc)
    _holder = Credential(password_hash=password_hash, session_key=secrets.token_bytes(_KEY_BYTES))
    return password


def handoff_env() -> dict[str, str]:
    """Return the environment a child process needs to log in with the in-memory credential.

    Carries the hash and session key, never the password.  Empty when the credential
    is in a file.  The variable stays set in the child so uvicorn workers started
    from it inherit it; it is readable by the same user through ``/proc``, who can
    already read the credential file and the process memory.
    """
    if _holder is None:
        return {}
    return {HANDOFF_ENV: json.dumps(_encode(_holder))}
