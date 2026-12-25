import json
import logging
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

from api import auth_http
from api import main as api_main
from api.dependencies import get_db
from api.routers import auth
from config import env_int
from services import auth_service
from models import User
from tests.helpers import make_async_repo, make_http_request, make_mock_database


def make_auth_database(user: User | None = None):
    return make_mock_database(
        users=make_async_repo(
            get_user_by_email=None,
            create_user=user,
            create_auth_token=None,
            consume_auth_token=None,
            mark_email_verified=None,
            has_recent_auth_token=False,
            get_auth_user_by_email=None,
            set_password_hash=None,
        ),
        courses=make_async_repo(get_course=object()),
    )


@pytest.mark.parametrize(
    ("environment_name", "builder", "expected_path"),
    [
        ("AUTH_VERIFY_URL_BASE", auth_http.verification_link, "/verify?token=token"),
        (
            "AUTH_PASSWORD_RESET_URL_BASE",
            auth_http.password_reset_link,
            "/reset?token=token",
        ),
    ],
)
def test_auth_url_uses_configured_base(monkeypatch, environment_name, builder, expected_path):
    monkeypatch.setenv(environment_name, f"https://app.test{expected_path.split('?')[0]}/")

    assert builder(make_http_request(), "token") == f"https://app.test{expected_path}"


def test_auth_urls_use_frontend_fallback(monkeypatch):
    monkeypatch.delenv("AUTH_VERIFY_URL_BASE", raising=False)
    monkeypatch.delenv("AUTH_PASSWORD_RESET_URL_BASE", raising=False)
    monkeypatch.setenv("FRONTEND_URL", "https://frontend.test/")

    assert auth_http.verification_link(make_http_request(), "token").endswith("/verify-email?token=token")
    assert auth_http.password_reset_link(make_http_request(), "token").endswith("/reset-password?token=token")


def test_auth_urls_use_api_fallback(monkeypatch):
    for name in ("AUTH_VERIFY_URL_BASE", "AUTH_PASSWORD_RESET_URL_BASE", "FRONTEND_URL"):
        monkeypatch.delenv(name, raising=False)

    assert "api/auth/verify-email" in auth_http.verification_link(make_http_request(), "token")
    assert "reset-password" in auth_http.password_reset_link(make_http_request(), "token")


def test_auth_helper_fingerprints_email():
    assert len(auth_http.email_fingerprint("ada@example.com")) == 12


@pytest.mark.parametrize(
    ("environment_name", "default", "expected"),
    [("DOES_NOT_EXIST", 7, 7), ("BAD_INT", 8, 8)],
)
def test_auth_integer_environment_uses_default(monkeypatch, environment_name, default, expected):
    if environment_name == "BAD_INT":
        monkeypatch.setenv(environment_name, "bad")
    else:
        monkeypatch.delenv(environment_name, raising=False)

    assert env_int(environment_name, default) == expected


@pytest.mark.asyncio
async def test_invalid_reset_token_is_refused_before_hashing(monkeypatch):
    db = make_auth_database()
    db.users.auth_token_user = AsyncMock(return_value=None)
    hashing = AsyncMock()
    monkeypatch.setattr(auth_service, "hash_password_async", hashing)

    assert await auth_service.reset_password(db, "x" * 32, "a brand new password") is None
    hashing.assert_not_awaited()


LINK_ROUTES = [
    ("register", {"name": "Ada", "password": "correct horse battery"}, 201, None),
    ("resend-verification", {}, 200, User(id="u-1", name="Ada", email="ada@example.com", email_verified=False)),
    ("forgot-password", {}, 200, User(id="u-1", name="Ada", email="ada@example.com", email_verified=True)),
]


async def post_recording_steps(app, path: str, body: dict, steps: list) -> None:
    payload = json.dumps(body).encode()
    scope = make_http_request(
        f"/api/auth/{path}", method="POST", app=app,
        headers=[(b"host", b"localhost"), (b"user-agent", b"browser"), (b"content-type", b"application/json")],
    ).scope
    requests = [{"type": "http.request", "body": payload, "more_body": False}]

    async def receive():
        return requests.pop() if requests else {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            steps.append(message["status"])
        elif message.get("body"):
            steps.append("reply")

    await app(scope, receive, send)


@pytest_asyncio.fixture
async def auth_app(monkeypatch):
    for limiter in (auth.register_rate_limiter, auth.auth_request_rate_limiter):
        empty = limiter._buckets.copy()
        empty.clear()
        monkeypatch.setattr(limiter, "_buckets", empty)
    db = make_auth_database(User(id="u-1", name="Ada", email="ada@example.com"))
    app = api_main.create_app()
    app.dependency_overrides[get_db] = lambda: db
    return app, db


def senders(monkeypatch, side_effect) -> None:
    for name in ("send_verification_email", "send_password_reset_email"):
        monkeypatch.setattr(auth, name, AsyncMock(side_effect=side_effect))


@pytest.mark.asyncio
@pytest.mark.parametrize(("path", "extra", "status", "found"), LINK_ROUTES)
async def test_the_reply_goes_out_before_the_email(auth_app, monkeypatch, path, extra, status, found):
    app, db = auth_app
    steps = []
    db.users.get_user_by_email.return_value = found
    db.users.create_auth_token.side_effect = lambda **_: steps.append("token")
    senders(monkeypatch, lambda *_: steps.append("email"))

    await post_recording_steps(app, path, {"email": "ada@example.com", **extra}, steps)

    before, after = (["token"], []) if path == "register" else ([], ["token"])
    assert steps == [*before, status, "reply", *after, "email"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("path", "extra", "status", "found"), LINK_ROUTES)
async def test_a_failed_send_is_logged_after_a_normal_reply(auth_app, monkeypatch, caplog, path, extra, status, found):
    app, db = auth_app
    steps = []
    db.users.get_user_by_email.return_value = found
    senders(monkeypatch, RuntimeError("email provider down"))

    await post_recording_steps(app, path, {"email": "ada@example.com", **extra}, steps)

    assert steps == [status, "reply"]
    [record] = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert record.getMessage().endswith("email send failed: user_id=u-1")
    assert str(record.exc_info[1]) == "email provider down"


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["resend-verification", "forgot-password"])
@pytest.mark.parametrize("broken", ["get_user_by_email", "has_recent_auth_token", "create_auth_token"])
async def test_a_database_failure_after_the_reply_is_logged(auth_app, monkeypatch, caplog, path, broken):
    app, db = auth_app
    steps = []
    db.users.get_user_by_email.return_value = next(found for route, _, _, found in LINK_ROUTES if route == path)
    getattr(db.users, broken).side_effect = ConnectionError("database down")
    senders(monkeypatch, lambda *_: steps.append("email"))

    await post_recording_steps(app, path, {"email": "ada@example.com"}, steps)

    assert steps == [200, "reply"]
    [record] = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert record.getMessage().startswith(f"Auth {path} failed: email_fp=")
    assert str(record.exc_info[1]) == "database down"
