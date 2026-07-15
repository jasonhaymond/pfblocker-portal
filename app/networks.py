"""Client-address extraction and subnet authorization."""

from __future__ import annotations

import ipaddress
from functools import lru_cache

from fastapi import Request

from app.config import bootstrap
from app.models import NetworkClass


@lru_cache(maxsize=64)
def _network(value: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network:
    return ipaddress.ip_network(value, strict=False)


def get_client_ip(request: Request) -> str:
    direct_ip = request.client.host if request.client else "0.0.0.0"
    if not bootstrap.trust_proxy_headers:
        return direct_ip

    try:
        remote = ipaddress.ip_address(direct_ip)
    except ValueError:
        return direct_ip
    trusted = any(remote in _network(item) for item in bootstrap.trusted_proxy_subnets)
    if not trusted:
        return direct_ip

    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    try:
        return str(ipaddress.ip_address(forwarded)) if forwarded else direct_ip
    except ValueError:
        return direct_ip


def classify_ip(
    ip_text: str, staff_subnets: tuple[str, ...], guest_subnets: tuple[str, ...]
) -> NetworkClass:
    try:
        address = ipaddress.ip_address(ip_text)
    except ValueError:
        return NetworkClass.UNKNOWN
    if any(address in _network(item) for item in staff_subnets):
        return NetworkClass.STAFF
    if any(address in _network(item) for item in guest_subnets):
        return NetworkClass.GUEST
    return NetworkClass.UNKNOWN
