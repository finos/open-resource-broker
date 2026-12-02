"""OCI-only command execution with structured errors and private JSON input."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from orb.providers.oci.oci_cli_auth import build_oci_cli_env, build_oci_cli_extra_args


class OCICommandError(RuntimeError):
    """Safe diagnostics plus machine-readable failure classification."""

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status: int | None = None,
        reason: str = "service",
        message_capacity: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.reason = reason
        # True when a status 500 response said "Out of host capacity". The
        # message text itself is never stored.
        self.message_capacity = message_capacity

    @property
    def ambiguous(self) -> bool:
        return self.reason in {"timeout", "transport", "invalid_response"} or (
            self.status is not None and self.status >= 500
        )


def _is_host_capacity_message(value: object) -> bool:
    return (
        type(value) is str
        and len(value) <= 200
        and value.strip().rstrip(".").casefold() == "out of host capacity"
    )


def service_error_details(
    stderr: str, status: int | None = None
) -> tuple[str | None, int | None, bool]:
    """Return (code, status, message_capacity); the message text is never returned.

    ``status`` overrides the status in the body (raw-request responses carry it
    in the outer HTTP envelope instead).
    """
    raw = stderr.strip().removeprefix("ServiceError:").strip()
    try:
        error = json.loads(raw)
    except (ValueError, TypeError):
        return None, None, False
    if not isinstance(error, dict):
        return None, None, False
    code = error.get("code")
    if status is None:
        status = error.get("status")
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,79}", code):
        code = None
    if type(status) is not int or not 100 <= status <= 599:
        status = None
    return code, status, status == 500 and _is_host_capacity_message(error.get("message"))


def service_error_summary(stderr: str) -> str:
    code, status, _ = service_error_details(stderr)
    parts = ([f"code={code}"] if code else []) + ([f"status={status}"] if status else [])
    return ": " + ", ".join(parts) if parts else ""


def _restrict_windows_file(path: str) -> None:
    """Replace inherited permissions with a protected, owner-only DACL."""
    import ctypes.wintypes

    # getattr: WinDLL is exposed only on Windows; this helper is called only there.
    load_library = getattr(ctypes, "WinDLL")
    security = load_library("advapi32", use_last_error=True)
    kernel = load_library("kernel32", use_last_error=True)
    convert = security.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [
        ctypes.wintypes.LPCWSTR,
        ctypes.wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
    ]
    convert.restype = ctypes.wintypes.BOOL
    set_security = security.SetFileSecurityW
    set_security.argtypes = [ctypes.wintypes.LPCWSTR, ctypes.wintypes.DWORD, ctypes.c_void_p]
    set_security.restype = ctypes.wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    descriptor = ctypes.c_void_p()
    if not convert("D:P(A;;FA;;;OW)", 1, ctypes.byref(descriptor), None):
        raise OSError("Could not create private OCI input permissions")
    try:
        if not set_security(path, 4, descriptor):  # DACL_SECURITY_INFORMATION
            raise OSError("Could not protect OCI command input")
    finally:
        kernel.LocalFree(descriptor)


@contextmanager
def private_json_input(payload: dict[str, Any]):
    # mkstemp creates a 0600 file on POSIX. On Windows apply an owner-only
    # DACL before writing any content; chmod alone does not restrict its ACL.
    fd, path = tempfile.mkstemp(prefix="orb-oci-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            if os.name == "nt":
                _restrict_windows_file(path)
            json.dump(payload, stream)
        yield path
    finally:
        Path(path).unlink(missing_ok=True)


def run_oci(
    args: list[str],
    *,
    region: str,
    profile: str | None = None,
    credential_source: str | None = None,
    auth_config: dict[str, Any] | None = None,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    payload: dict[str, Any] | None = None,
    payload_argument: str = "--from-json",
) -> dict[str, Any]:
    executable = shutil.which("oci")
    if executable is None and runner is None:
        raise OCICommandError(
            "OCI CLI is unavailable; install oci-cli and add oci to PATH", reason="unavailable"
        )
    cmd = [executable or "oci", *args, "--region", region, "--output", "json"]
    cmd.extend(build_oci_cli_extra_args(profile=profile, credential_source=credential_source))
    operation = " ".join(
        args[: next((i for i, arg in enumerate(args) if arg.startswith("--")), len(args))]
    )

    def execute(command: list[str]) -> dict[str, Any]:
        try:
            completed = (runner or subprocess.run)(
                command,
                capture_output=True,
                text=True,
                check=False,
                env=build_oci_cli_env(auth_config or {}),
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            raise OCICommandError(
                f"OCI CLI timed out during {operation} (120 seconds)", reason="timeout"
            ) from None
        except (OSError, subprocess.SubprocessError):
            raise OCICommandError(
                f"OCI CLI could not execute {operation}", reason="transport"
            ) from None
        if completed.returncode != 0:
            code, status, message_capacity = service_error_details(completed.stderr)
            raise OCICommandError(
                f"OCI CLI command failed ({completed.returncode}) during {operation}{service_error_summary(completed.stderr)}",
                code=code,
                status=status,
                reason="service" if code or status else "transport",
                message_capacity=message_capacity,
            )
        try:
            parsed = json.loads(completed.stdout) if completed.stdout.strip() else {}
            if not isinstance(parsed, dict):
                raise ValueError
            if args and args[0] == "raw-request":
                status_match = re.match(r"^(\d{3})\b", str(parsed.get("status", "")))
                if not status_match:
                    raise ValueError
                status = int(status_match[1])
                if not 200 <= status < 300:
                    data = parsed.get("data")
                    code, _, message_capacity = service_error_details(
                        json.dumps(data), status=status
                    )
                    raise OCICommandError(
                        f"OCI launch failed: status={status}" + (f", code={code}" if code else ""),
                        code=code,
                        status=status,
                        message_capacity=message_capacity,
                    )
            return parsed
        except (ValueError, TypeError):
            raise OCICommandError(
                f"OCI CLI returned invalid JSON during {operation}", reason="invalid_response"
            ) from None

    if payload_argument not in {"--from-json", "--request-body"}:
        raise ValueError("Unsupported OCI payload argument")
    if payload is None:
        return execute(cmd)
    try:
        with private_json_input(payload) as path:
            return execute([*cmd, payload_argument, "file://" + path])
    except OSError:
        raise OCICommandError(
            "Could not create or remove private OCI command input", reason="input"
        ) from None
