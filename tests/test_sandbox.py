"""Section 17: LocalSubprocessSandbox — env hygiene, timeouts, POSIX rlimits,
and the honest allow-list-vs-sandbox boundary."""

from __future__ import annotations

import sys

import pytest

from byoa.security.sandbox import (
    LocalSubprocessSandbox,
    detect_strong_sandbox,
)


@pytest.fixture()
def sandbox() -> LocalSubprocessSandbox:
    return LocalSubprocessSandbox(cpu_seconds=5, memory_mb=2048, file_write_mb=8)


class TestLocalSubprocessSandbox:
    def test_basic_execution_and_env_sanitization(self, sandbox: LocalSubprocessSandbox) -> None:
        import os

        os.environ["BYOA_API_KEY"] = "secret-value-xyz"
        try:
            probe = (
                f'"{sys.executable}" -c "import os; '
                "print('LEAK' if 'BYOA_API_KEY' in os.environ else 'clean')\""
            )
            result = sandbox.run(probe)
            assert result.exit_code == 0
            assert "clean" in result.stdout
            assert "secret-value-xyz" not in result.stdout
        finally:
            os.environ.pop("BYOA_API_KEY", None)

    def test_timeout_reported(self, sandbox: LocalSubprocessSandbox) -> None:
        busy = f'"{sys.executable}" -c "import time; time.sleep(30)"'
        result = sandbox.run(busy, timeout_s=1.0)
        assert result.timed_out and result.exit_code is None

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX rlimits")
    def test_memory_rlimit_kills_huge_allocation(self) -> None:
        sandbox = LocalSubprocessSandbox(memory_mb=512, cpu_seconds=10)
        hog = f'"{sys.executable}" -c "x = bytearray(2 * 1024 * 1024 * 1024)"'
        result = sandbox.run(hog, timeout_s=20)
        assert result.exit_code not in (0, None)
        assert result.stdout == "" or "MemoryError" in result.stderr

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX rlimits")
    def test_fsize_rlimit_blocks_big_writes(self) -> None:
        sandbox = LocalSubprocessSandbox(file_write_mb=1, cpu_seconds=10)
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            writer = (
                f'"{sys.executable}" -c "open(\'big.bin\',\'wb\')'
                ".write(b'x' * (3 * 1024 * 1024))\""
            )
            result = sandbox.run(writer, cwd=tmp)
            big = Path(tmp) / "big.bin"
            if big.exists():
                assert big.stat().st_size <= 2 * 1024 * 1024
            else:
                assert result.exit_code != 0

    def test_output_cap(self, sandbox: LocalSubprocessSandbox) -> None:
        noisy = f'"{sys.executable}" -c "print(\'x\' * 100000)"'
        result = sandbox.run(noisy, max_output_chars=500)
        assert len(result.stdout) <= 500


class TestHonestBoundary:
    def test_detect_strong_sandbox_returns_none_or_name(self) -> None:
        # Either answer is honest; the function must not raise.
        assert detect_strong_sandbox() in {None, "bwrap", "nsjail", "docker"}

    def test_documented_boundary_string_exists_in_source(self) -> None:
        source = __import__("inspect").getsource(
            __import__("byoa.security.sandbox", fromlist=["x"])
        )
        assert "allow-list" in source.lower() or "POLICY gate" in source
