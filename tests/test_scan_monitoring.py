import json
import logging
from types import SimpleNamespace

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

import api.main
from api.dependencies import get_db, get_optional_current_user
from api.monitoring import SCAN_OUTCOME_TAG, SCAN_PHOTOS_TAG, init_monitoring, scan_aware_sampler
from tests.test_scan_assembly import _load_hmb_markdown
from tests.test_scan_report_routes import client_for, image_bytes


TWO_GOLFERS = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| Sam | 5 | 4 | 4 | 6 | 5 | 5 | 5 | 4 | 4 |
| Kim | 6 | 7 | 4 | 6 | 5 | 7 | 5 | 4 | 5 |
""".strip()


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
    client.app.dependency_overrides[get_db] = lambda: SimpleNamespace()
    client.app.dependency_overrides[get_optional_current_user] = lambda: None
    return client


def extract(client, ocr_text, user_context=None):
    data = {"ocr_text": ocr_text} | ({"user_context": user_context} if user_context else {})
    return client.post("/api/scan/extract", data=data, files={"file": ("card.png", image_bytes(), "image/png")})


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


def test_a_card_waiting_for_the_golfer_to_choose_a_player_is_not_a_failed_scan(transactions):
    response = extract(scan_client(), TWO_GOLFERS)

    assert (response.status_code, response.json()["code"]) == (422, "choose_player")
    sentry_sdk.flush()
    [tags] = [event["tags"] for event in transactions if SCAN_OUTCOME_TAG in (event.get("tags") or {})]
    assert tags[SCAN_OUTCOME_TAG] == "choose_player"
    assert not {"scan.failure_category", "scan.failure_stage"} & set(tags)


FRONT_SIDE = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |
| Kimberly | 6 | 7 | 4 | 6 | 5 | 7 | 5 | 4 | 5 | 49 |
""".strip()
BACK_SIDE = FRONT_SIDE.replace("1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT", "10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN", 1)
CARD_TEXT = ("Kimberly", "6 | 7 | 4", "'6', '7', '4'", "next photo", "HOLE |")


def extract_two(client, first, second):
    client.app.dependency_overrides[get_optional_current_user] = lambda: SimpleNamespace(id="golfer")
    return client.post(
        "/api/scan/extract", files={"file": ("card.png", image_bytes(), "image/png")},
        data={"ocr_text": first, "second_ocr_text": second, "user_context": "my name is Kimberly. no putts recorded"},
    )


def scan_tags(events):
    sentry_sdk.flush()
    return [event["tags"] for event in events if SCAN_OUTCOME_TAG in (event.get("tags") or {})]


def test_a_scan_is_tagged_with_how_many_photos_it_had(transactions):
    client = scan_client()
    extract(client, TWO_GOLFERS)
    extract_two(client, FRONT_SIDE, "")
    client.app.dependency_overrides[get_optional_current_user] = lambda: None
    refused = client.post(
        "/api/scan/extract", files={"file": ("card.png", image_bytes(), "image/png")}, data={"second_ocr_text": BACK_SIDE},
    )

    assert refused.status_code == 401
    assert [str(tags[SCAN_PHOTOS_TAG]) for tags in scan_tags(transactions)] == ["1", "2", "2"]


def test_two_photo_events_hold_no_name_score_or_card_text(transactions, caplog):
    caplog.set_level(logging.INFO)
    client = scan_client()

    refused = [extract_two(client, FRONT_SIDE, FRONT_SIDE), extract_two(client, "Kimberly", BACK_SIDE)]

    assert [response.json()["failure"]["photos"] for response in refused] == [[1, 2], [1]]
    assert "reason=TWO_FRONT_NINES photos=[1, 2]" in caplog.text
    assert not [text for text in CARD_TEXT if text in caplog.text]
    assert extract_two(client, BACK_SIDE, FRONT_SIDE).status_code == 200
    assert [tags[SCAN_OUTCOME_TAG] for tags in scan_tags(transactions)] == ["failed", "failed", "passed"]
    events = json.dumps(transactions)
    assert not [text for text in CARD_TEXT if text in events]
