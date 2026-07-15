"""Strict URL and hostname normalization utilities."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

_HOST_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class DomainValidationError(ValueError):
    pass


def normalize_hostname(raw: str) -> str:
    value = raw.strip()
    if not value:
        raise DomainValidationError("A website hostname or URL is required.")

    # urlsplit treats a bare hostname as a path. Prefix // so it is parsed as netloc.
    parsed = urlsplit(value if "://" in value else f"//{value}")
    if parsed.scheme and parsed.scheme.lower() not in {"http", "https"}:
        raise DomainValidationError("Only HTTP and HTTPS website URLs are supported.")
    if parsed.username or parsed.password:
        raise DomainValidationError("URLs containing embedded credentials are not accepted.")

    hostname = parsed.hostname
    if not hostname:
        raise DomainValidationError("The website hostname could not be determined.")

    hostname = hostname.rstrip(".").lower()
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise DomainValidationError("Raw IP addresses are not accepted in the domain workflow.")

    try:
        ascii_hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise DomainValidationError("The internationalized hostname is invalid.") from exc

    if len(ascii_hostname) > 253:
        raise DomainValidationError("The hostname is too long.")
    labels = ascii_hostname.split(".")
    if len(labels) < 2:
        raise DomainValidationError("A fully qualified public hostname is required.")
    if any(not _HOST_LABEL.fullmatch(label) for label in labels):
        raise DomainValidationError("The hostname contains an invalid label.")
    if ascii_hostname in {"localhost", "localhost.localdomain"}:
        raise DomainValidationError("Local management hostnames cannot be requested.")
    return ascii_hostname


def redact_url(raw: str | None) -> str | None:
    """Store a useful URL without preserving query strings, fragments, or credentials."""

    if not raw:
        return None
    value = raw.strip()
    parsed = urlsplit(value if "://" in value else f"https://{value}")
    if not parsed.hostname:
        return None
    scheme = parsed.scheme if parsed.scheme in {"http", "https"} else "https"
    path = parsed.path or "/"
    return f"{scheme}://{parsed.hostname}{path}"
