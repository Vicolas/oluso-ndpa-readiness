"""Pilot Mode holds a real organisation's answers, so only this machine may open it."""

from __future__ import annotations

from pathlib import Path

MAKEFILE = Path(__file__).resolve().parents[1] / "Makefile"


def test_pilot_mode_listens_on_this_machine_only() -> None:
    commands = [
        line
        for line in MAKEFILE.read_text(encoding="utf-8").splitlines()
        if "OLUSO_MODE=pilot" in line
    ]
    assert commands
    assert all("--server.address 127.0.0.1" in line for line in commands)
