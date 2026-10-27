import hmac
import hashlib
import time
import socket
import ipaddress
import urllib.parse
from typing import Optional, Set
import logging

logger = logging.getLogger(__name__)


class SSRFProtectionError(Exception):
    """Raised when an external target URL violates SSRF security policies."""
    pass


class SSRFValidator:
    """
    Validates external callback endpoints and outbound HTTP destinations to prevent Server-Side Request Forgery (SSRF).
    Blocks private IP ranges, loopback interfaces, multicast, broadcast, and cloud metadata endpoints (e.g. AWS/Azure/GCP 169.254.169.254).
    """

    # RFC 1918, RFC 3927 (link-local), RFC 5735, RFC 1112, etc.
    BLOCKED_NETWORKS = [
        ipaddress.ip_network("0.0.0.0/8"),          # Current network
        ipaddress.ip_network("10.0.0.0/8"),         # Private-use (Class A)
        ipaddress.ip_network("100.64.0.0/10"),      # Shared address space / Carrier-grade NAT
        ipaddress.ip_network("127.0.0.0/8"),        # Loopback
        ipaddress.ip_network("169.254.0.0/16"),     # Link-local / Cloud metadata (169.254.169.254)
        ipaddress.ip_network("172.16.0.0/12"),      # Private-use (Class B)
        ipaddress.ip_network("192.0.0.0/24"),       # IETF Protocol Assignments
        ipaddress.ip_network("192.0.2.0/24"),       # TEST-NET-1
        ipaddress.ip_network("192.88.99.0/24"),     # 6to4 Relay
        ipaddress.ip_network("192.168.0.0/16"),     # Private-use (Class C)
        ipaddress.ip_network("198.18.0.0/15"),      # Network benchmark tests
        ipaddress.ip_network("198.51.100.0/24"),    # TEST-NET-2
        ipaddress.ip_network("203.0.113.0/24"),     # TEST-NET-3
        ipaddress.ip_network("224.0.0.0/4"),        # Multicast
        ipaddress.ip_network("240.0.0.0/4"),        # Reserved
        ipaddress.ip_network("255.255.255.255/32"), # Broadcast
        # IPv6
        ipaddress.ip_network("::/128"),             # Unspecified
        ipaddress.ip_network("::1/128"),            # Loopback
        ipaddress.ip_network("fc00::/7"),           # Unique local
        ipaddress.ip_network("fe80::/10"),          # Link-local unicast
        ipaddress.ip_network("ff00::/8"),           # Multicast
    ]

    BLOCKED_HOSTNAMES: Set[str] = {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.internal",
        "instance-data",
    }

    @classmethod
    def validate_target_url(cls, url: str, allow_local_for_testing: bool = False) -> str:
        """
        Validates URL scheme, resolves hostname to IP addresses, and ensures all resolved
        addresses do not target internal, private, or cloud metadata endpoints.
        """
        if not url or not isinstance(url, str):
            raise SSRFProtectionError("URL must be a non-empty string.")

        parsed = urllib.parse.urlsplit(url.strip())

        # 1. Scheme validation
        if parsed.scheme.lower() not in ("http", "https"):
            raise SSRFProtectionError(f"Prohibited URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are permitted.")

        # 2. Hostname extraction
        hostname = parsed.hostname
        if not hostname:
            raise SSRFProtectionError("URL must contain a valid hostname or IP address.")

        hostname_lower = hostname.lower()
        if not allow_local_for_testing:
            if hostname_lower in cls.BLOCKED_HOSTNAMES:
                raise SSRFProtectionError(f"Target hostname '{hostname}' is restricted by SSRF protection policies.")

        # 3. DNS resolution & IP check
        try:
            addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise SSRFProtectionError(f"Unable to resolve hostname '{hostname}': {exc}")

        resolved_ips = {item[4][0] for item in addr_info}
        for ip_str in resolved_ips:
            try:
                ip_obj = ipaddress.ip_address(ip_str)
            except ValueError:
                raise SSRFProtectionError(f"Invalid resolved IP address: {ip_str}")

            if allow_local_for_testing:
                continue

            for blocked_net in cls.BLOCKED_NETWORKS:
                if ip_obj in blocked_net:
                    raise SSRFProtectionError(
                        f"Target destination resolves to forbidden network address {ip_str} in {blocked_net}."
                    )

        return url


class HMACSigner:
    """
    Cryptographic HMAC-SHA256 signature generator and verifier for webhook payloads.
    Includes timestamp drift checks to prevent replay attacks.
    """

    @staticmethod
    def sign_payload(secret_key: str, timestamp: int, payload_bytes: bytes) -> str:
        """
        Generates HMAC-SHA256 signature formatted over '{timestamp}.{payload}'.
        """
        signed_content = f"{timestamp}.".encode("utf-8") + payload_bytes
        return hmac.new(
            secret_key.encode("utf-8"),
            signed_content,
            hashlib.sha256,
        ).hexdigest()

    @staticmethod
    def verify_signature(
        secret_key: str,
        timestamp: int,
        payload_bytes: bytes,
        signature: str,
        max_drift_seconds: int = 300,
    ) -> bool:
        """
        Verifies signature using constant-time comparison and enforces timestamp tolerance window.
        """
        current_time = int(time.time())
        if abs(current_time - timestamp) > max_drift_seconds:
            logger.warning(
                f"Webhook timestamp skew {abs(current_time - timestamp)}s exceeds {max_drift_seconds}s limit."
            )
            return False

        expected_sig = HMACSigner.sign_payload(secret_key, timestamp, payload_bytes)
        return hmac.compare_digest(expected_sig, signature)


class ReplayProtection:
    """
    Sliding window replay defense caching seen signature identifiers.
    """
    def __init__(self, ttl_seconds: int = 300):
        self.ttl_seconds = ttl_seconds
        self._seen: dict[str, float] = {}

    def is_replayed(self, signature_or_id: str) -> bool:
        now = time.time()
        # Clean expired keys
        expired = [k for k, exp in self._seen.items() if now > exp]
        for k in expired:
            del self._seen[k]

        if signature_or_id in self._seen:
            return True

        self._seen[signature_or_id] = now + self.ttl_seconds
        return False


replay_guard = ReplayProtection()
