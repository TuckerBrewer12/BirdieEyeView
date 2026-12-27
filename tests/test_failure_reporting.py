import logging
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
import sentry_sdk
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from pydantic import BaseModel

import api.main
from api import monitoring
from api.dependencies import get_db, get_optional_current_user
from api.routers import scan, scan_reports
from models import User
from services import golfcourse_api_service
from services.scan_report_sanitizer import ReportSanitizationError
from tests.test_scan_report_routes import image_bytes, send_report
from tests.test_sentry_logs import sentry, sent_logs

BROWSER = {"user-agent": "browser"}
SECRET = "Secret Golfer"


class Hole(BaseModel):
    par: int


class Tee(BaseModel):
    yardages: dict[int, int]


class SlowDict(dict):
    def get(self, key, default=None):
        found = super().get(key, default)
        sleep(0.02)
        return found


class FailingStore:
    def __init__(self, error):
        self.error = error

    async def save(self, report):
        raise self.error


def sent_events(transport):
    sentry_sdk.get_client().flush()
    return transport.events


def causes(transport):
    return [event["exception"]["values"][-1]["value"] for event in sent_events(transport)]


def test_a_failed_scan_is_reported_once_with_its_cause(sentry, monkeypatch):
    client, transport = sentry

    async def provider_down(*_args):
        raise RuntimeError("Mistral OCR failed: 503")

    monkeypatch.setattr(scan, "read_scorecard", provider_down)
    client.app.dependency_overrides[get_db] = lambda: SimpleNamespace(rounds=None)
    client.app.dependency_overrides[get_optional_current_user] = lambda: None
    response = client.post(
        "/api/scan/extract", files={"file": ("card.png", image_bytes(), "image/png")}, headers=BROWSER,
    )

    assert response.status_code == 500
    assert causes(transport) == ["Mistral OCR failed: 503"]


def test_a_database_that_is_down_at_startup_is_reported_once_with_its_cause(sentry, monkeypatch):
    client, transport = sentry

    async def refuse(**_options):
        raise ConnectionRefusedError("database refused the connection")

    monkeypatch.setattr(api.main.db, "initialize", refuse)
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/nowhere")
    with TestClient(client.app, base_url="http://localhost") as started:
        statuses = [started.get("/api/courses", headers=BROWSER).status_code for _ in range(3)]

    assert statuses == [503, 503, 503]
    assert causes(transport) == ["database refused the connection"]


@pytest.mark.parametrize(
    ("error", "reported"),
    [
        (ClientError({"Error": {"Code": "AccessDenied", "Message": SECRET}}, "PutObject"), ["ClientError AccessDenied"]),
        (ConnectionError(SECRET), ["ConnectionError"]),
        (ReportSanitizationError(SECRET), []),
    ],
)
def test_a_lost_scan_report_is_reported_without_its_contents(sentry, error, reported):
    client, transport = sentry
    client.app.dependency_overrides[scan_reports.get_scan_report_store] = lambda: FailingStore(error)

    response = send_report(client, headers=BROWSER)

    assert (response.status_code, response.json()["code"]) == (503, "report_not_saved")
    assert [event["tags"]["scan_report.error"] for event in sent_events(transport)] == reported
    assert SECRET not in str(transport.events) and "private-user" not in str(transport.events)


@pytest.fixture
def course_search(sentry, monkeypatch):
    client, transport = sentry
    monkeypatch.setattr(monitoring, "_last_outage_report", {})
    monkeypatch.setenv("GOLFCOURSE_API_KEY", "provider-key")
    answers = SimpleNamespace(status=200)
    connect = httpx.AsyncClient
    provider = httpx.MockTransport(lambda _request: httpx.Response(answers.status, json={"courses": []}))
    monkeypatch.setattr(
        golfcourse_api_service.httpx, "AsyncClient", lambda **options: connect(transport=provider, **options)
    )

    async def nothing_local(*_args, **_options):
        return []

    client.app.dependency_overrides[get_db] = lambda: SimpleNamespace(
        courses=SimpleNamespace(search_course_summaries=nothing_local)
    )
    client.app.dependency_overrides[get_optional_current_user] = lambda: User(
        id=str(uuid4()), name="Ada", email="ada@example.com"
    )

    def search(status):
        answers.status = status
        return client.get("/api/courses/search?q=secretlinks&include_external=true", headers=BROWSER)

    return search, transport


def test_a_course_provider_outage_is_reported_once_an_hour_without_the_search(course_search, monkeypatch):
    search, transport = course_search
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(monitoring, "monotonic", lambda: clock.now)

    outage = [search(401), search(401)]
    during = len(sent_events(transport))
    clock.now += monitoring.OUTAGE_REPORT_SECONDS
    search(401)

    assert [(response.status_code, response.json()) for response in outage] == [(200, [])] * 2
    assert (during, len(sent_events(transport))) == (1, 2)
    assert "401 Unauthorized" in causes(transport)[0]
    warnings = [log["body"] for log in sent_logs(transport) if "GolfCourseAPI" in log["body"]]
    assert len(warnings) == 3
    assert "secretlinks" not in str(transport.events) + str(transport.logs)
    assert "provider-key" not in str(transport.events) + str(transport.logs)


def test_a_search_that_finds_nothing_is_not_an_outage(course_search):
    search, transport = course_search
    assert search(200).json() == []
    assert sent_events(transport) == []


def test_error_text_reaches_sentry_without_the_values_it_quotes(sentry):
    client, transport = sentry

    @client.app.get("/api/test-model")
    async def rejects_a_stored_value():
        Hole(par=f"{SECRET}, input_type=x")

    @client.app.get("/api/test-response", response_model=Hole)
    async def answers_with_a_bad_value():
        return {"par": SECRET}

    @client.app.get("/api/test-key")
    async def rejects_a_key():
        Tee(yardages={f"{SECRET}\npar": 99})

    @client.app.get("/api/test-wrapped")
    async def wraps_the_text():
        try:
            Tee(yardages={SECRET: 99})
        except ValueError as error:
            raise RuntimeError(f"Could not read: {error}") from None

    @client.app.get("/api/test-row")
    async def breaks_a_constraint():
        raise RuntimeError(f'violates check constraint "par_check"\nDETAIL:  Failing row contains (9, {SECRET}).')

    @client.app.get("/api/test-argument")
    async def sends_a_bad_argument():
        raise ValueError(f"invalid input for query argument $1: '{SECRET}' (an integer is required)")

    @client.app.get("/api/test-url")
    async def calls_a_provider():
        raise RuntimeError("Client error '401' for url 'https://example.com/v1/search?q=secret-golfer&limit=1'")

    for name in ("model", "response", "key", "wrapped", "row", "argument", "url"):
        assert client.get(f"/api/test-{name}", headers=BROWSER).status_code == 500

    model, response, key, wrapped, row, argument, url = causes(transport)
    assert model == "validation error: par (int_parsing)"
    assert response == "validation error: response.par (int_parsing)"
    assert key == "validation error: yardages (int_parsing)"
    assert wrapped == monitoring.VALIDATION_REMOVED
    assert row == 'violates check constraint "par_check"'
    assert argument == "invalid input for query argument $1: [removed]"
    assert url == "Client error '401' for url 'https://example.com/v1/search'"
    values = str([event["exception"]["values"][-1]["value"] for event in transport.events])
    assert SECRET not in values and "secret-golfer" not in values


def test_an_outage_seen_by_many_threads_at_once_is_reported_once(sentry, monkeypatch):
    _client, transport = sentry
    monkeypatch.setattr(monitoring, "_last_outage_report", SlowDict())
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: monitoring.report_outage("provider", RuntimeError("down")), range(8)))
    assert len(sent_events(transport)) == 1


def test_ordinary_refusals_send_no_events(sentry):
    client, transport = sentry
    client.app.dependency_overrides[get_db] = lambda: SimpleNamespace(rounds=None)
    client.app.dependency_overrides[get_optional_current_user] = lambda: None

    unreadable = client.post(
        "/api/scan/extract", data={"ocr_text": "No legible score rows"},
        files={"file": ("card.png", image_bytes(), "image/png")}, headers=BROWSER,
    )
    refusals = [
        unreadable,
        client.get("/api/courses/search", headers=BROWSER),
        client.get("/api/users/me/friends", headers=BROWSER),
        client.get("/api/nowhere", headers=BROWSER),
    ]

    assert [response.status_code for response in refusals] == [422, 422, 401, 404]
    logging.getLogger("tests.refusals").warning("Kept so the check below can't pass with monitoring off")
    assert any("monitoring off" in log["body"] for log in sent_logs(transport))
    assert transport.events == []
