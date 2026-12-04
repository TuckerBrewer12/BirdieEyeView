import pytest

from api.dependencies import client_ip
from tests.helpers import make_http_request


def _request_with_client(*, peer_host: str, x_forwarded_for: str | None = None):
    headers = [] if x_forwarded_for is None else [
        (b"x-forwarded-for", x_forwarded_for.encode("utf-8"))
    ]
    return make_http_request(headers=headers, client=(peer_host, 12345))


def test_client_ip_uses_peer_by_default(monkeypatch):
    monkeypatch.delenv("TRUST_PROXY_HEADERS", raising=False)
    monkeypatch.delenv("TRUSTED_PROXY_CIDRS", raising=False)
    request = _request_with_client(peer_host="198.51.100.9", x_forwarded_for="203.0.113.10")
    assert client_ip(request) == "198.51.100.9"


def test_client_ip_trusts_forwarded_header_only_from_trusted_proxy(monkeypatch):
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "10.0.0.0/8")
    request = _request_with_client(peer_host="10.1.2.3", x_forwarded_for="203.0.113.10, 10.1.2.3")
    assert client_ip(request) == "203.0.113.10"


def test_client_ip_ignores_forwarded_header_from_untrusted_peer(monkeypatch):
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "10.0.0.0/8")
    request = _request_with_client(peer_host="198.51.100.9", x_forwarded_for="203.0.113.10")
    assert client_ip(request) == "198.51.100.9"


@pytest.mark.parametrize(
    ("forwarded_for", "expected"),
    [
        ("1.2.3.4, 203.0.113.9", "203.0.113.9"),
        ("9.9.9.9, 1.2.3.4, 203.0.113.9", "203.0.113.9"),
        ("198.51.100.7, 10.0.0.5, 10.1.2.3", "198.51.100.7"),
        ("10.0.0.5, 10.1.2.3", "10.0.0.5"),
        ("203.0.113.9, not-an-ip", "10.1.2.3"),
        ("2001:db8::1, 10.1.2.3", "2001:db8::1"),
    ],
)
def test_client_ip_reads_the_forwarded_chain_from_the_right(monkeypatch, forwarded_for, expected):
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "true")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "10.0.0.0/8")
    request = _request_with_client(peer_host="10.1.2.3", x_forwarded_for=forwarded_for)
    assert client_ip(request) == expected
