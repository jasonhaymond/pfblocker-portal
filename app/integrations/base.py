"""Integration contracts for pfSense/pfBlockerNG synchronization."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(slots=True)
class DesiredState:
    allow_domains: list[str]
    block_domains: list[str]
    portal_url: str
    blacklist_feed_url: str
    checksum: str
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class IntegrationResult:
    success: bool
    target: str
    message: str
    compatibility_ok: bool = True
    applied_checksum: str | None = None
    details: dict[str, object] = field(default_factory=dict)


class PfSenseAdapter(Protocol):
    def probe(self) -> list[IntegrationResult]: ...

    def apply_state(self, state: DesiredState) -> list[IntegrationResult]: ...
