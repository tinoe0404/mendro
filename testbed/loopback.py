"""Shared loopback URL validation for testbed HTTP clients."""

from __future__ import annotations

import urllib.parse

ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def validate_loopback_url(base_url: str) -> str:
    """Validate that base_url uses http:// and targets a loopback address.

    Uses urllib.parse.urlparse to avoid string-matching bypasses like
    ``http://127.0.0.1@evil.example``.
    """
    parsed = urllib.parse.urlparse(base_url)

    if parsed.scheme != "http":
        raise ValueError(f"Only http:// scheme is allowed, got {parsed.scheme!r}")

    hostname = parsed.hostname
    if hostname is None or hostname not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(
            f"Only loopback hosts ({', '.join(sorted(ALLOWED_LOOPBACK_HOSTS))}) "
            f"are allowed, got hostname {hostname!r} from URL {base_url!r}"
        )

    return base_url
