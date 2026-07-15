"""Restricted SSH adapter.

The remote account must be limited to the supplied forced-command helper. No user input
is interpolated into a shell command. Desired state is sent as JSON over standard input,
and the helper performs its own strict validation before touching pfSense configuration.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from app.config import bootstrap
from app.integrations.base import DesiredState, IntegrationResult


class SshPfSenseAdapter:
    def __init__(self, hosts: list[str]) -> None:
        self.hosts = hosts

    def _command(self, host: str, action: str) -> list[str]:
        key_path = Path(bootstrap.pfsense_ssh_key_file)
        known_hosts = Path(bootstrap.pfsense_known_hosts_file)
        if not key_path.exists():
            raise FileNotFoundError(f"SSH private key not found: {key_path}")
        if not known_hosts.exists():
            raise FileNotFoundError(f"SSH known-hosts file not found: {known_hosts}")
        return [
            "ssh",
            "-T",
            "-p",
            str(bootstrap.pfsense_ssh_port),
            "-i",
            str(key_path),
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            f"ConnectTimeout={bootstrap.pfsense_connect_timeout_seconds}",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={known_hosts}",
            f"{bootstrap.pfsense_ssh_user}@{host}",
            action,
        ]

    def _run(
        self, host: str, action: str, payload: dict[str, object] | None = None
    ) -> IntegrationResult:
        try:
            completed = subprocess.run(
                self._command(host, action),
                input=json.dumps(payload or {}, separators=(",", ":")),
                text=True,
                capture_output=True,
                timeout=bootstrap.pfsense_command_timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return IntegrationResult(False, host, f"SSH invocation failed: {exc}", False)

        stdout = completed.stdout.strip()
        stderr = completed.stderr.strip()
        if completed.returncode != 0:
            return IntegrationResult(
                False,
                host,
                stderr or stdout or f"Remote helper exited with {completed.returncode}.",
                False,
            )
        try:
            response = json.loads(stdout)
        except json.JSONDecodeError:
            return IntegrationResult(False, host, "Remote helper returned invalid JSON.", False)
        return IntegrationResult(
            success=bool(response.get("success")),
            target=host,
            message=str(response.get("message", "No helper message returned.")),
            compatibility_ok=bool(response.get("compatibility_ok", False)),
            applied_checksum=response.get("applied_checksum"),
            details=response,
        )

    def probe(self) -> list[IntegrationResult]:
        return [self._run(host, "probe") for host in self.hosts]

    def apply_state(self, state: DesiredState) -> list[IntegrationResult]:
        payload: dict[str, object] = {
            "schema_version": 1,
            "allow_domains": state.allow_domains,
            "block_domains": state.block_domains,
            "portal_url": state.portal_url,
            "blacklist_feed_url": state.blacklist_feed_url,
            "checksum": state.checksum,
            "metadata": state.metadata,
        }
        return [self._run(host, "apply-state", payload) for host in self.hosts]
