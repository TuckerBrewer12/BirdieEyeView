import time

import pytest
from fastapi.testclient import TestClient

import api.main as api_main
from api.auth_utils import get_access_token_cookie_name
from api.security import SlidingWindowRateLimiter
from services.auth_tokens import create_access_token


def test_sliding_window_rate_limiter_blocks_after_limit():
    limiter = SlidingWindowRateLimiter()
    key = "ip:127.0.0.1"

    allowed_1, retry_1 = limiter.check(key, limit=2, window_seconds=1)
    allowed_2, retry_2 = limiter.check(key, limit=2, window_seconds=1)
    allowed_3, retry_3 = limiter.check(key, limit=2, window_seconds=1)

    assert allowed_1 is True and retry_1 == 0
    assert allowed_2 is True and retry_2 == 0
    assert allowed_3 is False
    assert retry_3 >= 1


def test_sliding_window_rate_limiter_recovers_after_window():
    limiter = SlidingWindowRateLimiter()
    key = "ip:127.0.0.1"

    limiter.check(key, limit=1, window_seconds=1)
    allowed_blocked, _ = limiter.check(key, limit=1, window_seconds=1)
    assert allowed_blocked is False

    time.sleep(1.05)
    allowed_after, retry_after = limiter.check(key, limit=1, window_seconds=1)
    assert allowed_after is True
    assert retry_after == 0


def test_sliding_window_rate_limiter_isolated_keys():
    limiter = SlidingWindowRateLimiter()

    allowed_a, _ = limiter.check("key:a", limit=1, window_seconds=60)
    blocked_a, _ = limiter.check("key:a", limit=1, window_seconds=60)
    allowed_b, _ = limiter.check("key:b", limit=1, window_seconds=60)

    assert allowed_a is True
    assert blocked_a is False
    assert allowed_b is True



BROWSER = {"user-agent": "browser"}


@pytest.fixture
def make_limited_client(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-jwt-at-least-32-bytes")

    def make(**limits):
        for name, value in limits.items():
            monkeypatch.setenv(name, str(value))
        return TestClient(api_main.create_app(), base_url="http://localhost")

    return make


def signed_in(golfer: str = "golfer") -> dict[str, str]:
    return {**BROWSER, "authorization": f"Bearer {create_access_token(golfer).token}"}


def statuses(client, path: str, *callers: dict[str, str]) -> list[int]:
    return [client.get(path, headers=caller).status_code for caller in callers]


@pytest.mark.parametrize(("path", "limit"), [
    ("/api/not-found", "API_RATE_LIMIT_MAX_REQUESTS"),
    ("/api/stats/not-found", "API_SCRAPE_LIMIT_MAX_REQUESTS"),
])
def test_golfers_on_one_address_have_their_own_limits(make_limited_client, path, limit):
    client = make_limited_client(**{limit: 1})
    ann, ben = signed_in("ann"), signed_in("ben")

    assert statuses(client, path, ann, ben, ann, ben) == [404, 404, 429, 429]


def test_session_cookie_has_its_own_limit(make_limited_client):
    client = make_limited_client(API_RATE_LIMIT_MAX_REQUESTS=1)
    client.cookies.set(get_access_token_cookie_name(), create_access_token("ann").token)

    assert statuses(client, "/api/not-found", BROWSER, signed_in("ben"), BROWSER) == [404, 404, 429]


def test_another_token_of_the_same_golfer_does_not_use_up_their_limit(make_limited_client):
    client = make_limited_client(API_RATE_LIMIT_MAX_REQUESTS=1)
    stolen, own = signed_in("ann"), signed_in("ann")

    assert statuses(client, "/api/not-found", stolen, stolen, own) == [404, 429, 404]


def test_signed_in_requests_from_one_address_are_capped_together(make_limited_client):
    client = make_limited_client(API_RATE_LIMIT_MAX_ADDRESS_REQUESTS=2)
    callers = [signed_in(golfer) for golfer in ("ann", "ben", "cat")]

    assert statuses(client, "/api/not-found", *callers, BROWSER) == [404, 404, 429, 404]


def test_made_up_and_expired_tokens_share_the_signed_out_limit(make_limited_client, monkeypatch):
    client = make_limited_client(API_RATE_LIMIT_MAX_UNAUTH_REQUESTS=2)
    monkeypatch.setattr("services.auth_tokens.get_access_token_expiry_seconds", lambda: -60)
    made_up = [{**BROWSER, "authorization": f"Bearer made-up-{i}"} for i in range(2)]

    assert statuses(client, "/api/not-found", *made_up, signed_in(), BROWSER) == [404, 404, 429, 429]
