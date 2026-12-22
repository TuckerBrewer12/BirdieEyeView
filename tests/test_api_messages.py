import ast
from pathlib import Path
from typing import get_args

import api.error_responses as error_responses

API_DIR = Path(__file__).resolve().parents[1] / "api"
CATALOGS = {"messages.py", "error_responses.py"}
GENERIC = {name for name in vars(error_responses) if name.isupper()}


def _status(call: ast.Call):
    candidates = list(call.args[:1]) + [k.value for k in call.keywords if k.arg == "status_code"]
    for node in candidates:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
    return None


def _replies():
    for path in sorted(API_DIR.rglob("*.py")):
        if path.name in CATALOGS:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func).rsplit(".", 1)[-1]
            where = f"{path.relative_to(API_DIR.parent)}:{node.lineno}"
            if name in ("HTTPException", "ScanExtractionError"):
                texts = node.args[1:2] + [k.value for k in node.keywords if k.arg == "detail"]
            elif name == "JSONResponse":
                texts = [v for k in node.keywords if k.arg == "content" and isinstance(k.value, ast.Dict)
                         for key, v in zip(k.value.keys, k.value.values)
                         if isinstance(key, ast.Constant) and key.value == "detail"]
            else:
                texts = [k.value for k in node.keywords
                         if k.arg in ("detail", "missing_detail") or (k.arg == "message" and name.endswith("Response"))]
            for text in texts:
                yield where, _status(node) if name in ("HTTPException", "ScanExtractionError", "JSONResponse") else None, text


def test_no_reply_text_is_written_inline():
    inline = [where for where, _, text in _replies() if isinstance(text, (ast.Constant, ast.JoinedStr))]
    assert inline == [], "Move these messages to api/messages.py or api/error_responses.py"


def test_every_5xx_reply_uses_a_generic_message():
    server_errors = [(where, text) for where, status, text in _replies() if status is not None and status >= 500]
    assert server_errors
    leaking = [where for where, text in server_errors if not (isinstance(text, ast.Name) and text.id in GENERIC)]
    assert leaking == [], "5xx replies must use a constant from api/error_responses.py"


def test_scan_review_catalog_covers_every_structured_issue():
    from api.messages import SCAN_REVIEW_NOTES, SCAN_REVIEW_REASONS
    from services.scan_assembly import ScanNoteKind

    assert set(SCAN_REVIEW_NOTES) == {kind.value for kind in ScanNoteKind}
    assert set(SCAN_REVIEW_REASONS) == {kind.value for kind in ScanNoteKind} | {"player_name_not_read"}


def test_every_failure_reason_is_the_name_of_its_message():
    import api.messages as messages
    from services.scan_report_service import FailureReason

    assert set(messages.SCAN_FAILURE_MESSAGES) == set(get_args(FailureReason))
    for reason, message in messages.SCAN_FAILURE_MESSAGES.items():
        assert getattr(messages, reason) == message
