import logging
from types import SimpleNamespace

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

import api.main
from api.dependencies import get_db, get_optional_current_user
from api.monitoring import SCAN_OUTCOME_TAG, init_monitoring, scan_aware_sampler
from tests.test_scan_assembly import _load_hmb_markdown
from tests.test_scan_report_routes import client_for, image_bytes


class CapturingTransport(Transport):
    def __init__(self):
        super().__init__()
        self.events: list[dict] = []

    def capture_envelope(self, envelope):
        self.events.extend(item.payload.json for item in envelope.items if item.type == "transaction")


@pytest.fixture
def transactions(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "https://key@example.ingest.sentry.io/1")
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "0")
    transport = CapturingTransport()
    monkeypatch.setattr(api.main, "init_monitoring", lambda: init_monitoring(transport=transport))
    yield transport.events
    sentry_sdk.get_client().close()
    monkeypatch.delenv("SENTRY_DSN")
    sentry_sdk.init()


def scan_client():
    client = client_for()
    client.app.dependency_overrides[get_db] = lambda: SimpleNamespace(rounds=None)
    client.app.dependency_overrides[get_optional_current_user] = lambda: None
    return client


def extract(client, ocr_text, user_context=None, filename="card.png"):
    data = {"ocr_text": ocr_text} | ({"user_context": user_context} if user_context else {})
    return client.post("/api/scan/extract", data=data, files={"file": (filename, image_bytes(), "image/png")})


def scan_outcomes(events):
    sentry_sdk.flush()
    return [event["tags"][SCAN_OUTCOME_TAG] for event in events if SCAN_OUTCOME_TAG in (event.get("tags") or {})]


@pytest.mark.parametrize(
    ("path", "parent", "expected"),
    [
        ("/api/scan/extract", None, 1.0),
        ("/api/scan/extract", False, 1.0),
        ("/api/rounds/user", None, 0.1),
        ("/api/rounds/user", True, 1.0),
        ("/api/rounds/user", False, 0.0),
    ],
)
def test_scan_requests_are_always_traced_and_others_keep_the_default_rate(path, parent, expected):
    context = {"asgi_scope": {"path": path}, "parent_sampled": parent}
    assert scan_aware_sampler(0.1)(context) == expected


def test_sampler_falls_back_to_default_rate_outside_a_request():
    assert scan_aware_sampler(0.25)({}) == 0.25


def test_failed_scan_is_traced_with_failed_outcome(transactions):
    response = extract(scan_client(), "No legible score rows")
    assert response.status_code == 422
    assert scan_outcomes(transactions) == ["failed"]


def test_rejected_input_counts_as_failed_scan(transactions):
    response = scan_client().post(
        "/api/scan/extract", files={"file": ("card.exe", b"bad", "application/octet-stream")}
    )
    assert response.status_code == 400
    assert scan_outcomes(transactions) == ["failed"]


def test_readable_scan_is_traced_with_passed_outcome(transactions):
    response = extract(
        scan_client(), _load_hmb_markdown(),
        user_context="my name is G. scores written to par. no putts recorded. name on score row.",
    )
    assert response.status_code == 200
    assert scan_outcomes(transactions) == ["passed"]


def scan_steps(events):
    sentry_sdk.flush()
    return [
        span["description"]
        for event in events
        for span in event.get("spans") or []
        if span.get("op") == "scan.step"
    ]


def test_readable_scan_times_each_step(transactions):
    response = extract(
        scan_client(), _load_hmb_markdown(),
        user_context="my name is G. scores written to par. no putts recorded. name on score row.",
    )
    assert response.status_code == 200
    assert scan_steps(transactions) == ["scan.parse", "scan.assembly"]


def test_failed_scan_is_tagged_with_its_category_and_stage(transactions):
    response = extract(scan_client(), "No legible score rows")

    assert response.status_code == 422
    sentry_sdk.flush()
    [tags] = [event["tags"] for event in transactions if SCAN_OUTCOME_TAG in (event.get("tags") or {})]
    assert (tags["scan.failure_category"], tags["scan.failure_stage"]) == ("unreadable_scores", "parse")


def card_naming_sam_and_zebedee(sam, zebedee, par_label="PAR"):
    def row(label, values):
        return "| " + " | ".join([label, *map(str, values)]) + " |"

    return "\n".join([
        row("HOLE", [*range(1, 10), "OUT", *range(10, 19), "IN"]), row("HANDICAP", [*range(1, 10), "", *range(10, 19), ""]),
        row(par_label, [*[4] * 9, 36, *[4] * 9, 36]), row("Sam", sam), row("Zebedee", zebedee),
    ])


SAM = [6, 5, 7, 6, 5, 7, 6, 5, 7, 54, 6, 5, 7, 6, 5, 7, 6, 5, 7, 54]
ZEBEDEE = [5, 6, 5, 6, 5, 6, 5, 6, 5, 49, 6, 5, 6, 5, 6, 5, 6, 5, 6, 50]
BLANK = [""] * 20


@pytest.mark.parametrize(
    ("card", "context"),
    [
        (card_naming_sam_and_zebedee(SAM, ZEBEDEE), "my name is Zebedee. no putts recorded"),
        (card_naming_sam_and_zebedee([2] * 9 + [18] + [2] * 9 + [18], ZEBEDEE), "my name is Zebedee"),
        (card_naming_sam_and_zebedee(ZEBEDEE, [2] * 9 + [18] + [2] * 9 + [18]), "my name is Sam"),
        (card_naming_sam_and_zebedee(SAM, BLANK), "my name is Zebedee. no putts recorded"),
        (card_naming_sam_and_zebedee(SAM, ZEBEDEE), "my name is Quentin. no putts recorded"),
        (card_naming_sam_and_zebedee([4] * 9 + [36] + [4] * 9 + [36], ZEBEDEE, par_label="P"),
         "my name is Zebedee. scores written to par. no putts recorded"),
    ],
    ids=["read", "putts guessed above", "putts guessed below", "no scores", "name not on the card", "a golfer's row used as par"],
)
def test_scan_logs_hold_no_names_or_rows_from_the_card(caplog, card, context):
    with caplog.at_level(logging.INFO):
        extract(scan_client(), card, user_context=context, filename="Zebedee-scorecard.png")

    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert "Scan diagnostics" in logged or "Scan stage complete" in logged
    for secret in ("Sam", "Zebedee", "Quentin", "'5', '6', '5'", "'2', '2', '2'"):
        assert secret.lower() not in logged.lower(), logged
