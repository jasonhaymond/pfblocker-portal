# GitHub repository and release reference

> The exact first-repository commands are included in [DEPLOYMENT.md](../DEPLOYMENT.md). This page covers optional repository policy and release details.

## Create the public repository

Use the repository name `pfblocker-portal`. Do not initialize it with another README or license before pushing this codebase.

```bash
git init
git add .
git commit -m "Initial pfBlocker Portal import"
git branch -M main
git remote add origin git@github.com:OWNER/pfblocker-portal.git
git push -u origin main
```

## Before the first push

```bash
git status --ignored
```

Confirm these are not staged:

- `.env`,
- `data/`,
- `secrets/`,
- SSH keys,
- certificates,
- database files/backups,
- logs,
- real deployment configuration.

Run a secret scanner such as GitHub secret scanning, Gitleaks, or TruffleHog.

## Actions

Included workflows:

- `ci.yml`: tests and static checks on pull requests/pushes.
- `codeql.yml`: code scanning.
- `release.yml`: builds multi-architecture images and publishes GHCR tags on releases/tags.
- Dependabot: dependency and Actions updates.

Grant GitHub Actions package write permission where required:

- Repository Settings -> Actions -> General -> Workflow permissions.
- Use read/write permissions only where the release job requires package publishing.

## GHCR image

Expected image:

```text
ghcr.io/OWNER/pfblocker-portal
```

Update deployment `.env`:

```dotenv
PORTAL_IMAGE=ghcr.io/OWNER/pfblocker-portal:latest
```

For production, prefer a release tag or digest.

## Branch protection

Recommended `main` rules:

- require pull request,
- require CI checks,
- require conversation resolution,
- block force pushes and deletion,
- require signed commits if practical,
- require CodeQL/security review for sensitive changes.

## Releases

Version appears inside the codebase (`VERSION`, `pyproject.toml`, title, changelog), not in repository or ZIP names. Create a tag such as:

```bash
git tag -a v0.1.0 -m "pfBlocker Portal v0.1.0"
git push origin v0.1.0
```

The source archive GitHub creates may include the tag in its generated filename; the handoff ZIP from this build is intentionally named only `pfblocker-portal.zip`.
