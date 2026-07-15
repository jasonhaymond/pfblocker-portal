# High-availability design and roadmap

The MVP accepts multiple comma-separated pfSense hosts. It sends the same desired-state payload to each and stores each result separately.

## Current behavior

- Probe every target independently.
- Apply every target independently.
- One target may succeed while another fails.
- The portal reports partial failure and retries on later synchronization.
- The helper state/checksum is local to each firewall.

## Deployment requirements

- Install helper and forced key on every node.
- Pin every host key in `pfsense_known_hosts`.
- Ensure the portal can reach each node’s management address.
- Configure the block page on both nodes.
- Confirm pfBlockerNG configuration synchronization behavior in your HA setup does not race with portal writes.

## Not yet implemented

- Two-phase prepare/commit.
- CARP-primary detection.
- Automatic apply-primary-then-sync-secondary logic.
- Rollback of a successful peer after another peer fails.
- Shared lock across firewalls.
- HA-aware feed URL health checks.

Until those exist, treat multi-host mode as synchronized best effort and monitor integration status. For a production HA pair, test failover while temporary and permanent grants exist.
