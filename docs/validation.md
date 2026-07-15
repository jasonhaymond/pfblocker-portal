# Build validation record

The source handoff was validated before packaging with:

- 27 pytest tests passing.
- 70% measured application statement coverage in the local test environment.
- Ruff lint checks passing for `app`, `tests`, and `scripts`.
- Mypy checks passing for the application package.
- Python bytecode compilation passing.
- Alembic upgrade to the initial schema passing on a clean SQLite database.
- Python package wheel build/install passing.
- PHP syntax checks passing for the pfSense helper and block page.
- Jinja parsing passing for all templates.
- TOML and YAML parsing passing for project, Compose, and GitHub workflow files.
- POSIX shell syntax checks passing.
- Local Markdown link validation passing.
- No generated `.env`, database, private key, certificate, or deployment-secret files included.

## Environment limitations

The build environment did not provide a Docker daemon or a live pfSense/pfBlockerNG firewall. Therefore:

- the Dockerfile and Compose files were statically validated and are exercised by the included GitHub Actions Docker build job, but a local image was not built in this handoff environment;
- the restricted helper was syntax-checked and based on the pfSense/pfBlockerNG configuration interfaces documented in the source tree, but its live compatibility probe and write/reload behavior must be tested against the deployment firewall before switching from `mock` to `ssh` mode.

The application deliberately defaults to mock integration and refuses unverified live writes unless compatibility checks pass.
