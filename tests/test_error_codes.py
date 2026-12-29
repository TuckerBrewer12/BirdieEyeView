import pytest
from fastapi.testclient import TestClient

import api.messages as messages
from api.main import create_app
from api.messages import (
    COURSE_ID_NOT_FOUND, ERROR_CODES, FORBIDDEN, LOGGED_OUT, NOTICES, UNSUPPORTED_FILE_TYPE, error_code,
)


def test_every_error_message_has_its_constant_name_as_code():
    texts = {name: text for name, text in vars(messages).items() if name.isupper() and isinstance(text, str)}

    assert {text: name for name, text in texts.items() if text not in NOTICES} == ERROR_CODES
    assert error_code(FORBIDDEN) == "FORBIDDEN"


def test_a_filled_in_message_keeps_its_template_code():
    assert error_code(COURSE_ID_NOT_FOUND.format(course_id="c-1")) == "COURSE_ID_NOT_FOUND"


def test_a_template_filled_with_an_empty_value_keeps_its_code():
    assert error_code(UNSUPPORTED_FILE_TYPE.format(suffix="", allowed=".jpg")) == "UNSUPPORTED_FILE_TYPE"


@pytest.mark.parametrize("detail", [LOGGED_OUT, "Not Found", None, ["a list"]])
def test_notices_and_unknown_text_have_no_code(detail):
    assert error_code(detail) is None


def test_a_rejected_request_names_each_bad_field():
    client = TestClient(create_app(), base_url="http://localhost")

    response = client.post("/api/scan/ocr", data={"note": "no file"}, headers={"user-agent": "browser"})

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Some of the values sent aren't valid. Check them and try again.",
        "code": "VALUES_INVALID",
        "errors": [{"field": "file", "message": "Field required"}],
    }


def test_a_rate_limited_reply_carries_its_code(monkeypatch):
    monkeypatch.setenv("API_RATE_LIMIT_MAX_REQUESTS", "1")
    client = TestClient(create_app(), base_url="http://localhost")

    client.get("/api/not-found", headers={"user-agent": "browser"})
    limited = client.get("/api/not-found", headers={"user-agent": "browser"})

    assert limited.status_code == 429
    assert limited.json()["code"] == "TOO_MANY_REQUESTS"
