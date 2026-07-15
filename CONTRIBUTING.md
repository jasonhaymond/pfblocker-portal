# Contributing

1. Create a branch from `main`.
2. Keep integration-specific behavior behind the adapter interfaces.
3. Add or update tests for policy, validation, and synchronization behavior.
4. Run `pytest` and `ruff check app tests`.
5. Do not include deployment secrets, real domain requests, firewall exports, or private IP inventories in commits.

The project intentionally starts with one administrator role while preserving role fields and authorization boundaries for future approver and operator roles.
