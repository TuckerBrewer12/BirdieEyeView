import logging

import pytest
import sentry_sdk
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

import api.main
from api.dependencies import get_db
from api.monitoring import MASKED_IP, init_monitoring, masked_ip_message
from tests.helpers import make_async_repo, make_mock_database

REQUEST_ID_HEADER = "X-Request-ID"

logger = logging.getLogger("tests.sentry_logs")
logger.setLevel(logging.INFO)


class CapturingTransport(Transport):
    def __init__(self):
        super().__init__()
        self.logs: list[dict] = []
        self.events: list[dict] = []

    def capture_envelope(self, envelope):
        for item in envelope.items:
            if item.type == "log":
                self.logs.extend(item.payload.json["items"])
            elif item.type == "event":
                self.events.append(item.payload.json)


@pytest.fixture
def sentry(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "https://key@example.ingest.sentry.io/1")
    transport = CapturingTransport()
    monkeypatch.setattr(api.main, "init_monitoring", lambda: init_monitoring(transport=transport))
    client = TestClient(api.main.create_app(), base_url="http://localhost", raise_server_exceptions=False)
    yield client, transport
    sentry_sdk.get_client().close()
    monkeypatch.delenv("SENTRY_DSN")
    sentry_sdk.init()


def sent_logs(transport):
    sentry_sdk.get_client().flush()
    return transport.logs


def attribute(log, name):
    return (log["attributes"].get(name) or {}).get("value")


@pytest.mark.parametrize(
    ("template", "params", "expected"),
    [
        ("login failed: ip=%s user_id=%s", ["203.0.113.9", 7], ([MASKED_IP, 7], f"login failed: ip={MASKED_IP} user_id=7")),
        ("from %s took 100%% of %s", ["2001:db8::1", "quota"], ([MASKED_IP, "quota"], f"from {MASKED_IP} took 100% of quota")),
        ("version %s of %d", ["1.2.3", 4], (["1.2.3", 4], None)),
        ("took %.1f ms over %s from %s", [1.5, [1, 2], None], ([1.5, [1, 2], None], None)),
    ],
)
def test_ip_address_parameters_are_masked(template, params, expected):
    assert masked_ip_message(template, params) == expected


def test_info_logs_reach_sentry_and_the_request_id_round_trips(sentry):
    client, transport = sentry

    @client.app.get("/api/test-log")
    async def logs_a_login():
        logger.info("Auth login success: user_id=%s ip=%s", "u-1", ".".join(["203", "0", "113", "9"]))
        return {}

    request_id = "0b1c2d3e4f5a46b7a8c9d0e1f2a3b4c5"
    response = client.get("/api/test-log", headers={"user-agent": "browser", REQUEST_ID_HEADER: request_id})

    assert response.headers[REQUEST_ID_HEADER] == request_id
    assert [log["body"] for log in sent_logs(transport) if "Auth login" in log["body"]] == [f"Auth login success: user_id=u-1 ip={MASKED_IP}"]
    assert "203.0.113.9" not in str(transport.logs)


def test_unusable_incoming_request_id_is_replaced(sentry):
    client, _ = sentry

    response = client.get("/", headers={"user-agent": "browser", REQUEST_ID_HEADER: "bad id;drop"})

    assert response.headers[REQUEST_ID_HEADER] != "bad id;drop"
    assert len(response.headers[REQUEST_ID_HEADER]) == 32


def test_logged_exception_becomes_an_issue_tagged_with_the_request_id(sentry):
    client, transport = sentry

    @client.app.get("/api/test-error-log")
    async def logs_a_caught_error():
        try:
            raise ConnectionError("smtp down")
        except ConnectionError:
            logger.exception("Email send failed: ip=%s", ".".join(["198", "51", "100", "4"]))
        logger.error("API error response: status=%d", 500)
        return {}

    response = client.get("/api/test-error-log", headers={"user-agent": "browser"})

    sentry_sdk.get_client().flush()
    [event] = transport.events
    assert event["logentry"]["formatted"] == f"Email send failed: ip={MASKED_IP}"
    assert "198.51.100.4" not in str(event)
    assert event["exception"]["values"][-1]["value"] == "smtp down"
    assert event["tags"]["transaction_id"] == response.headers[REQUEST_ID_HEADER]
    assert any(log["body"] == "API error response: status=500" for log in transport.logs)


def test_a_failed_account_lookup_after_the_reply_becomes_an_issue(sentry):
    client, transport = sentry
    users = make_async_repo(get_user_by_email=None)
    users.get_user_by_email.side_effect = ConnectionError("database down")
    client.app.dependency_overrides[get_db] = lambda: make_mock_database(users=users)

    response = client.post(
        "/api/auth/forgot-password", json={"email": "ada@example.com"}, headers={"user-agent": "browser"}
    )

    assert response.status_code == 200
    sentry_sdk.get_client().flush()
    [event] = transport.events
    assert event["exception"]["values"][-1]["value"] == "database down"
    assert event["tags"]["transaction_id"] == response.headers[REQUEST_ID_HEADER]
    assert "ada@example.com" not in str(event)


def test_access_and_outbound_http_logs_stay_out_of_sentry(sentry):
    _, transport = sentry
    for name in ("uvicorn.access", "httpx"):
        logging.getLogger(name).setLevel(logging.INFO)

    logger.info("Kept so the check below can't pass with logging off")
    logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d', "1.2.3.4", "GET", "/verify?token=x", "1.1", 200)
    logging.getLogger("httpx").info("HTTP Request: GET https://example.com/?key=secret")

    assert [log["body"] for log in sent_logs(transport)] == ["Kept so the check below can't pass with logging off"]
