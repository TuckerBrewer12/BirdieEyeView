from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

CI_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "ci"
if str(CI_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(CI_SCRIPTS))

from api_breaking_changes import breaking_changes, verdict

REPO_SPEC = Path(__file__).resolve().parents[1] / "frontend" / "openapi.json"


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


def _spec() -> dict:
    return {
        "openapi": "3.1.0",
        "paths": {
            "/api/rounds/{round_id}": {
                "get": {
                    "parameters": [
                        {"in": "path", "name": "round_id", "required": True, "schema": {"type": "string"}},
                        {"in": "query", "name": "detail", "required": False, "schema": {"type": "boolean"}},
                    ],
                    "responses": {
                        "200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Round"}}}},
                        "404": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}},
                    },
                },
                "put": {
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/UpdateRound"}}},
                    },
                    "responses": {
                        "200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Round"}}}},
                    },
                },
            },
        },
        "components": {
            "schemas": {
                "Round": {
                    "type": "object",
                    "required": ["id", "total_score", "hole_scores"],
                    "properties": {
                        "id": {"type": "string"},
                        "total_score": {"type": "integer"},
                        "notes": _nullable({"type": "string"}),
                        "tee_box": {"type": "string", "enum": ["blue", "white"]},
                        "hole_scores": {"type": "array", "items": {"$ref": "#/components/schemas/HoleScore"}},
                        "previous": _nullable({"$ref": "#/components/schemas/Round"}),
                    },
                },
                "HoleScore": {
                    "type": "object",
                    "required": ["hole_number"],
                    "properties": {"hole_number": {"type": "integer"}, "putts": _nullable({"type": "integer"})},
                },
                "UpdateRound": {
                    "type": "object",
                    "properties": {
                        "notes": _nullable({"type": "string"}),
                        "tee_box": {"type": "string", "enum": ["blue", "white"]},
                    },
                },
                "Error": {"type": "object", "required": ["detail"], "properties": {"detail": {"type": "string"}}},
            },
        },
    }


def _changed(edit) -> list[str]:
    old = _spec()
    new = copy.deepcopy(old)
    edit(new)
    return breaking_changes(old, new)


def _schemas(spec: dict) -> dict:
    return spec["components"]["schemas"]


def test_the_same_spec_has_no_breaking_changes():
    assert _changed(lambda spec: None) == []


def test_the_checked_in_spec_has_no_breaking_changes_against_itself():
    spec = json.loads(REPO_SPEC.read_text())

    assert breaking_changes(spec, copy.deepcopy(spec)) == []


def test_additions_are_safe():
    def add(spec: dict) -> None:
        _schemas(spec)["Round"]["properties"]["weather"] = {"type": "string"}
        _schemas(spec)["UpdateRound"]["properties"]["weather"] = {"type": "string"}
        spec["paths"]["/api/v1/rounds/{round_id}"] = spec["paths"]["/api/rounds/{round_id}"]
        spec["paths"]["/api/rounds/{round_id}"]["get"]["parameters"].append(
            {"in": "query", "name": "units", "required": False, "schema": {"type": "string"}}
        )
        _schemas(spec)["Round"]["required"].append("notes")

    assert _changed(add) == []


def test_a_removed_route_breaks():
    assert _changed(lambda spec: spec["paths"]["/api/rounds/{round_id}"].pop("put")) == [
        "PUT /api/rounds/{round_id}: route was removed"
    ]


def test_a_removed_response_field_breaks_every_route_that_sends_it():
    assert _changed(lambda spec: _schemas(spec)["Round"]["properties"].pop("notes")) == [
        "GET /api/rounds/{round_id}: 200 reply.notes was removed",
        "PUT /api/rounds/{round_id}: 200 reply.notes was removed",
    ]


def test_a_nested_response_field_is_named_by_its_path():
    changes = _changed(lambda spec: _schemas(spec)["HoleScore"]["properties"].pop("putts"))

    assert "GET /api/rounds/{round_id}: 200 reply.hole_scores[].putts was removed" in changes


def test_a_response_field_that_turns_optional_or_nullable_breaks():
    def loosen(spec: dict) -> None:
        _schemas(spec)["Round"]["required"].remove("total_score")
        _schemas(spec)["HoleScore"]["properties"]["hole_number"] = _nullable({"type": "integer"})

    assert _changed(loosen)[:2] == [
        "GET /api/rounds/{round_id}: 200 reply.total_score is no longer always sent",
        "GET /api/rounds/{round_id}: 200 reply.hole_scores[].hole_number can now be null",
    ]


def test_a_response_type_change_breaks():
    def retype(spec: dict) -> None:
        _schemas(spec)["Round"]["properties"]["total_score"] = {"type": "string"}

    assert "GET /api/rounds/{round_id}: 200 reply.total_score changed type from integer to string" in _changed(retype)


def test_a_new_response_enum_value_breaks():
    def widen(spec: dict) -> None:
        _schemas(spec)["Round"]["properties"]["tee_box"]["enum"].append("red")
        _schemas(spec)["UpdateRound"]["properties"]["tee_box"]["enum"].append("red")

    assert _changed(widen) == [
        "GET /api/rounds/{round_id}: 200 reply.tee_box can now be red",
        "PUT /api/rounds/{round_id}: 200 reply.tee_box can now be red",
    ]


def test_a_newly_required_request_field_or_parameter_breaks():
    def tighten(spec: dict) -> None:
        _schemas(spec)["UpdateRound"]["required"] = ["notes"]
        spec["paths"]["/api/rounds/{round_id}"]["get"]["parameters"][1]["required"] = True

    assert _changed(tighten) == [
        "GET /api/rounds/{round_id}: query parameter `detail` is now required",
        "PUT /api/rounds/{round_id}: request body.notes is now required",
    ]


def test_a_request_field_that_stops_accepting_a_value_breaks():
    def narrow(spec: dict) -> None:
        _schemas(spec)["UpdateRound"]["properties"]["notes"] = {"type": "string"}
        _schemas(spec)["UpdateRound"]["properties"]["tee_box"]["enum"].remove("white")

    assert _changed(narrow) == [
        "PUT /api/rounds/{round_id}: request body.notes no longer accepts null",
        "PUT /api/rounds/{round_id}: request body.tee_box no longer accepts white",
    ]


def test_a_dropped_request_field_breaks_only_when_extra_fields_are_rejected():
    def drop(spec: dict) -> None:
        _schemas(spec)["UpdateRound"]["properties"].pop("notes")

    def drop_and_forbid(spec: dict) -> None:
        drop(spec)
        _schemas(spec)["UpdateRound"]["additionalProperties"] = False

    assert _changed(drop) == []
    assert _changed(drop_and_forbid) == ["PUT /api/rounds/{round_id}: request body.notes is no longer accepted"]


def test_a_changed_success_status_breaks_and_error_replies_are_ignored():
    def restatus(spec: dict) -> None:
        responses = spec["paths"]["/api/rounds/{round_id}"]["get"]["responses"]
        responses["201"] = responses.pop("200")
        _schemas(spec)["Error"]["properties"].pop("detail")

    assert _changed(restatus) == ["GET /api/rounds/{round_id}: no longer answers 200"]


def test_a_self_referencing_schema_is_compared_once():
    changes = _changed(lambda spec: _schemas(spec)["Round"]["properties"].pop("id"))

    assert changes.count("GET /api/rounds/{round_id}: 200 reply.id was removed") == 1


def test_verdict_fails_on_breaking_changes_unless_the_label_accepts_them():
    changes = ["GET /api/rounds/{round_id}: route was removed"]

    ok, message = verdict(changes, [])
    assert not ok and "breaking-api" in message and "route was removed" in message

    ok, message = verdict(changes, ["breaking-api"])
    assert ok and "accepts them" in message

    assert verdict([], [])[0]
