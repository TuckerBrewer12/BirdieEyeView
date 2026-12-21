import logging

import pytest
import sentry_sdk
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

import api.main
from api.monitoring import REDACTED, init_monitoring, redact_parameters
from api.request_context import REQUEST_ID_HEADER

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
        ("login failed: ip=%s user_id=%s", ["1.2.3.4", 7], [REDACTED, 7]),
        ("rate limit: path=%s retry_after=%d ua=%s", ["/api", 5, "Mozilla/5.0 (X)"], ["/api", 5, REDACTED]),
        ("upload filename=%s took 100%% of %s", ["Tiger Woods.png", "quota"], [REDACTED, "quota"]),
        ("strip=%s", ["1.2.3.4"], ["1.2.3.4"]),
    ],
)
def test_personal_log_fields_are_redacted_by_position(template, params, expected):
    assert redact_parameters(template, params)[0] == expected


def test_info_logs_reach_sentry_with_personal_fields_redacted_and_the_request_id(sentry):
    client, transport = sentry

    @client.app.get("/api/test-log")
    async def logs_a_login():
        logger.info("Auth login success: user_id=%s ip=%s", "u-1", "203.0.113.9")
        return {}

    response = client.get("/api/test-log", headers={"user-agent": "browser", REQUEST_ID_HEADER: "abc12345-req"})

    assert response.headers[REQUEST_ID_HEADER] == "abc12345-req"
    [log] = [log for log in sent_logs(transport) if "Auth login success" in log["body"]]
    assert log["body"] == f"Auth login success: user_id=u-1 ip={REDACTED}"
    assert attribute(log, "sentry.message.parameter.1") == REDACTED
    assert attribute(log, "request_id") == "abc12345-req"
    assert "203.0.113.9" not in str(transport.logs)


def test_unusable_incoming_request_id_is_replaced(sentry):
    client, _ = sentry

    response = client.get("/", headers={"user-agent": "browser", REQUEST_ID_HEADER: "bad id;drop"})

    assert response.headers[REQUEST_ID_HEADER] != "bad id;drop"
    assert len(response.headers[REQUEST_ID_HEADER]) == 32


def test_logged_exception_becomes_a_redacted_issue_tagged_with_the_request_id(sentry):
    client, transport = sentry

    address = ".".join(["198", "51", "100", "4"])

    @client.app.get("/api/test-error-log")
    async def logs_a_caught_error():
        try:
            raise ConnectionError("smtp down")
        except ConnectionError:
            logger.exception("Email send failed: ip=%s", address)
        logger.error("API error response: ip=%s status=%d", address, 500)
        return {}

    response = client.get("/api/test-error-log", headers={"user-agent": "browser"})

    sentry_sdk.get_client().flush()
    [event] = transport.events
    assert event["logentry"]["formatted"] == f"Email send failed: ip={REDACTED}"
    assert event["exception"]["values"][-1]["value"] == "smtp down"
    assert event["tags"]["request_id"] == response.headers[REQUEST_ID_HEADER]
    assert address not in str(event)
    assert any(log["body"] == f"API error response: ip={REDACTED} status=500" for log in transport.logs)


def test_access_and_outbound_http_logs_stay_out_of_sentry(sentry):
    _, transport = sentry
    for name in ("uvicorn.access", "httpx"):
        logging.getLogger(name).setLevel(logging.INFO)

    logger.info("Kept so the check below can't pass with logging off")
    logging.getLogger("uvicorn.access").info('%s - "%s %s HTTP/%s" %d', "1.2.3.4", "GET", "/verify?token=x", "1.1", 200)
    logging.getLogger("httpx").info("HTTP Request: GET https://example.com/?key=secret")

    assert [log["body"] for log in sent_logs(transport)] == ["Kept so the check below can't pass with logging off"]
