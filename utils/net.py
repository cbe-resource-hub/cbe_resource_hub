"""Network helpers that avoid trusting client-supplied forwarding headers."""

from __future__ import annotations

import ipaddress

from django.conf import settings

_DEFAULT_PROXIES = (
    "127.0.0.0/8",
    "::1/128",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "fc00::/7",
)


def _parse_ip(value: str | None):
    if not value:
        return None
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _trusted_proxy_networks():
    networks = []
    for value in _DEFAULT_PROXIES:
        networks.append(ipaddress.ip_network(value))
    for value in getattr(settings, "TRUSTED_PROXY_IPS", []):
        try:
            networks.append(ipaddress.ip_network(value, strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted_proxy(ip) -> bool:
    if ip is None:
        return False
    return any(ip in network for network in _trusted_proxy_networks())


def get_client_ip(request) -> str:
    """Return the client IP, only honouring forwarding headers from proxies."""
    remote = _parse_ip(request.META.get("REMOTE_ADDR"))
    if not _is_trusted_proxy(remote):
        return str(remote) if remote else "0.0.0.0"

    if getattr(settings, "TRUST_CF_CONNECTING_IP", False):
        cf_ip = _parse_ip(request.META.get("HTTP_CF_CONNECTING_IP"))
        if cf_ip:
            return str(cf_ip)

    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        hops = [_parse_ip(part) for part in forwarded.split(",")]
        for hop in reversed(hops):
            if hop and not _is_trusted_proxy(hop):
                return str(hop)
        # All hops are in trusted/private ranges; the left-most entry is the
        # client address asserted by the first proxy.
        for hop in hops:
            if hop:
                return str(hop)

    real_ip = _parse_ip(request.META.get("HTTP_X_REAL_IP"))
    if real_ip and not _is_trusted_proxy(real_ip):
        return str(real_ip)

    return str(remote) if remote else "0.0.0.0"
