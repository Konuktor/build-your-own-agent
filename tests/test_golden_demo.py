"""The golden demo must stay deterministic and actually fix the project."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

DEMO_DIR = Path(__file__).resolve().parents[1] / "examples" / "golden_demo"
sys.path.insert(0, str(DEMO_DIR))

from run_demo import main  # noqa: E402


def test_golden_demo_fixes_the_bug_and_completes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main()
    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "[plan]" in captured
    assert "[verify] PASS" in captured
    assert "DENIED" not in captured, "demo policy should allow the planned work"
    assert 'raise ValueError("division by zero")' in captured


def test_expected_output_file_covers_key_beats() -> None:
    expected = (DEMO_DIR / "EXPECTED_OUTPUT.txt").read_text(encoding="utf-8")
    for marker in (
        "GOLDEN DEMO",
        "[plan] inspect calculator implementation",
        "[search] grep 'def divide'",
        "[verify] PASS (exit 0)",
        'raise ValueError("division by zero")',
        "Task completed in",
    ):
        assert marker in expected, f"EXPECTED_OUTPUT.txt stale: missing {marker!r}"
