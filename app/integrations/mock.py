"""Safe integration used for development, demonstrations, and first launch."""

from __future__ import annotations

from app.integrations.base import DesiredState, IntegrationResult


class MockPfSenseAdapter:
    def probe(self) -> list[IntegrationResult]:
        return [
            IntegrationResult(
                success=True,
                target="mock",
                message="Mock integration is healthy; no firewall changes are being made.",
                compatibility_ok=True,
            )
        ]

    def apply_state(self, state: DesiredState) -> list[IntegrationResult]:
        return [
            IntegrationResult(
                success=True,
                target="mock",
                message=(
                    f"Mock-applied {len(state.allow_domains)} allow entries and "
                    f"{len(state.block_domains)} block entries."
                ),
                compatibility_ok=True,
                applied_checksum=state.checksum,
                details={"state": state.metadata},
            )
        ]
