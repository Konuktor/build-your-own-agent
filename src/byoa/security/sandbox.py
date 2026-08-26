"""Sandbox protocol + the strongest honest baseline.

THE key teaching statement:

    An allow-list is a POLICY gate. A sandbox is ISOLATION. They are not
    interchangeable.

`LocalSubprocessSandbox` provides process-level hygiene — sanitized env,
cwd pinning, timeouts, output caps, and (POSIX) CPU/memory/file-size rlimits
applied via preexec_fn. It does NOT provide kernel isolation: a determined
program can still touch anything its OS user can. Strong isolation requires
containers/VMs; `detect_strong_sandbox()` reports what this machine offers
and `StrongSandboxUnavailable` documents why we do not fake it.
"""

from __future__ import annotations

import os
import resource
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

_SAFE_ENV_KEYS = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "COMSPEC")


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    killed_by_rlimit: bool = False


class Sandbox(Protocol):
    name: str

    def run(
        self,
        command: str,
        *,
        cwd: str | None = None,
        timeout_s: float = 30.0,
        max_output_chars: int = 8000,
    ) -> SandboxResult: ...


def _posix_limits(cpu_s: int, mem_mb: int, file_mb: int) -> Callable[[], None]:
    def apply() -> None:
        try:
            cpu = int(os.environ.get("BYOA_RLIMIT_CPU", str(cpu_s)))
            mem = int(os.environ.get("BYOA_RLIMIT_MEM_MB", str(mem_mb)))
            fsize_mb = int(os.environ.get("BYOA_RLIMIT_FSIZE_MB", str(file_mb)))
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
            resource.setrlimit(
                resource.RLIMIT_AS, (mem * 1024 * 1024, mem * 1024 * 1024)
            )
            resource.setrlimit(
                resource.RLIMIT_FSIZE, (fsize_mb * 1024 * 1024,) * 2
            )
            # NOTE: RLIMIT_NPROC is deliberately NOT set — it is per-user,
            # not per-sandbox, and breaks unrelated processes on shared
            # machines. Process-count isolation needs real containers.
        except (ValueError, OSError):
            pass

    return apply


def _noop() -> None:
    return None


class LocalSubprocessSandbox:
    """Process-hygiene sandbox. POSIX rlimits applied where available."""

    name = "local-subprocess"

    def __init__(
        self,
        *,
        cpu_seconds: int = 10,
        memory_mb: int = 512,
        file_write_mb: int = 16,
        extra_env: dict[str, str] | None = None,
    ) -> None:
        self.cpu_seconds = cpu_seconds
        self.memory_mb = memory_mb
        self.file_write_mb = file_write_mb
        self.extra_env = extra_env or {}

    def _env(self) -> dict[str, str]:
        env = {k: os.environ[k] for k in _SAFE_ENV_KEYS if k in os.environ}
        env.update(self.extra_env)
        return env

    def _preexec(self) -> Callable[[], None] | None:
        if sys.platform == "win32":
            return None

        def inner() -> None:
            limits = _posix_limits(self.cpu_seconds, self.memory_mb, self.file_write_mb)
            limits()

        return inner

    def run(
        self,
        command: str,
        *,
        cwd: str | None = None,
        timeout_s: float = 30.0,
        max_output_chars: int = 8000,
    ) -> SandboxResult:
        preexec = self._preexec() if sys.platform != "win32" else None
        try:
            completed = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                env=self._env(),
                preexec_fn=preexec,
            )
        except subprocess.TimeoutExpired:
            return SandboxResult(None, "", "", timed_out=True)
        return SandboxResult(
            exit_code=completed.returncode,
            stdout=completed.stdout[:max_output_chars],
            stderr=completed.stderr[:max_output_chars],
            timed_out=False,
        )


class StrongSandboxUnavailable(RuntimeError):
    """Raised when a caller demands strong isolation none is available."""


def detect_strong_sandbox() -> str | None:
    """Return the name of a stronger backend if installed on this machine."""
    for candidate in ("bwrap", "nsjail", "docker"):
        if shutil.which(candidate):
            return candidate
    return None


__all__ = [
    "LocalSubprocessSandbox",
    "Sandbox",
    "SandboxResult",
    "StrongSandboxUnavailable",
    "detect_strong_sandbox",
]
