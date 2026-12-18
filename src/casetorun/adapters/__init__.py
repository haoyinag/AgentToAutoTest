"""Test execution adapters (SPI + Maestro + Fake)."""

from casetorun.adapters.base import TestAdapter
from casetorun.adapters.fake import FakeAdapter
from casetorun.adapters.maestro import MaestroAdapter


def get_adapter(name: str) -> TestAdapter:
    normalized = name.strip().lower()
    if normalized == "maestro":
        return MaestroAdapter()
    if normalized == "fake":
        return FakeAdapter()
    raise ValueError(f"Unknown adapter '{name}'. Supported in v0.1: maestro, fake")


__all__ = ["FakeAdapter", "MaestroAdapter", "TestAdapter", "get_adapter"]
