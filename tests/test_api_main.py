from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

import api.main as api_main


def make_client(monkeypatch, **environment):
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    return TestClient(api_main.create_app(), base_url="http://localhost")


def test_root_reports_backend_status(monkeypatch):
    client = make_client(monkeypatch)

    response = client.get("/", headers={"user-agent": "browser"})

    assert response.json() == {"status": "ok", "service": "backend"}


def test_root_supports_head_and_security_headers(monkeypatch):
    client = make_client(monkeypatch)

    response = client.get("/", headers={"user-agent": "browser"})

    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.head("/").status_code == 200


def test_health_reports_degraded_without_database(monkeypatch):
    client = make_client(monkeypatch)

    response = client.get("/api/health", headers={"user-agent": "browser"})

    assert response.json() == {"status": "degraded", "database": False}


def test_global_rate_limit_returns_public_error(monkeypatch):
    client = make_client(
        monkeypatch,
        API_RATE_LIMIT_MAX_REQUESTS="1",
        API_RATE_LIMIT_MAX_UNAUTH_REQUESTS="10",
    )

    first = client.get("/api/not-found", headers={"user-agent": "browser"})
    second = client.get("/api/not-found", headers={"user-agent": "browser"})

    assert (first.status_code, second.status_code) == (404, 429)
    assert second.json()["detail"] == "Too many requests. Please slow down."


def test_unhandled_api_error_returns_generic_detail(monkeypatch):
    client = make_client(monkeypatch)

    @client.app.get("/api/test-internal-error")
    async def internal_error():
        raise RuntimeError("password=secret courses.tees foreign_key_violation")

    client = TestClient(
        client.app,
        base_url="http://localhost",
        raise_server_exceptions=False,
    )

    response = client.get("/api/test-internal-error", headers={"user-agent": "browser"})

    assert (response.status_code, response.json()) == (
        500,
        {"detail": "Something went wrong. Please try again."},
    )
    assert "secret" not in response.text and "foreign_key" not in response.text


@pytest.mark.asyncio
async def test_lifespan_initializes_and_closes_database(monkeypatch):
    app = api_main.FastAPI()
    monkeypatch.setattr(api_main, "validate_deployment_security", MagicMock())
    monkeypatch.setattr(api_main.db, "initialize", AsyncMock())
    monkeypatch.setattr(api_main.db, "close", AsyncMock())
    monkeypatch.setattr(api_main.db, "_pool", MagicMock())

    async with api_main.lifespan(app):
        assert (app.state.db_manager is not None, app.state.db_connect_error) == (
            True,
            None,
        )

    api_main.db.initialize.assert_awaited_once()
    api_main.db.close.assert_awaited_once()


def test_large_responses_are_gzipped_with_cors_headers():
    app = api_main.create_app()

    @app.get("/api/test-large")
    async def large():
        return {"rows": [{"hole": i, "strokes": 4} for i in range(200)]}

    @app.get("/api/test-small")
    async def small():
        return {"ok": True}

    @app.get("/api/auth/test-large")
    async def auth_large():
        return {"access_token": "x" * 2000}

    client = TestClient(app, base_url="http://localhost")
    headers = {"user-agent": "browser", "accept-encoding": "gzip", "origin": "http://localhost:5173"}

    large_response = client.get("/api/test-large", headers=headers)
    assert large_response.headers["content-encoding"] == "gzip"
    assert int(large_response.headers["content-length"]) < 1024
    assert large_response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "Accept-Encoding" in large_response.headers["vary"]
    assert len(large_response.json()["rows"]) == 200

    assert "content-encoding" not in client.get("/api/test-small", headers=headers).headers
    assert "content-encoding" not in client.get("/api/auth/test-large", headers=headers).headers

    preflight = client.options(
        "/api/test-large",
        headers={**headers, "access-control-request-method": "GET"},
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "content-encoding" not in preflight.headers


def test_every_documented_reply_has_a_schema_and_only_status_probes_are_hidden():
    hidden = sorted(r.path for r in api_main.app.routes if isinstance(r, APIRoute) and not r.include_in_schema)
    assert hidden == ["/", "/api/health", "/health"]
    for path, operations in api_main.app.openapi()["paths"].items():
        for method, operation in operations.items():
            replies = {code: reply for code, reply in operation["responses"].items() if code.startswith("2")}
            for code, reply in replies.items():
                assert code == "204" or reply["content"]["application/json"]["schema"], (method, path)


def test_the_extract_route_documents_its_player_choice_and_other_routes_keep_the_plain_error_reply():
    schema = api_main.app.openapi()

    def invalid(path: str) -> dict:
        return schema["paths"][path]["post"]["responses"]["422"]["content"]["application/json"]["schema"]

    assert [option["$ref"] for option in invalid("/api/scan/extract")["anyOf"]] == [
        "#/components/schemas/ErrorResponse", "#/components/schemas/ScanPlayerChoiceError",
    ]
    assert invalid("/api/scan/save") == {"$ref": "#/components/schemas/ErrorResponse"}
    assert "HTTPValidationError" not in schema["components"]["schemas"]


def test_every_422_without_a_schema_of_its_own_documents_the_plain_error_reply():
    def replies(*invalid: dict) -> dict:
        return {"paths": {f"/route-{n}": {"post": {"responses": {"422": reply}}} for n, reply in enumerate(invalid)}}

    def schema_of(ref: str) -> dict:
        return {"description": "Invalid", "content": {"application/json": {"schema": {"$ref": ref}}}}

    own = {"anyOf": [{"$ref": "#/components/schemas/ErrorResponse"}, {"$ref": "#/components/schemas/Choice"}]}
    documented = api_main._document_error_responses(replies(
        schema_of("#/components/schemas/HTTPValidationError"),
        {"description": "Invalid"},
        {"description": "Invalid", "content": {"application/json": {"schema": own}}},
        {"description": "Invalid", "content": {"application/json": {"schema": {
            "anyOf": [{"$ref": "#/components/schemas/HTTPValidationError"}, {"$ref": "#/components/schemas/Choice"}],
        }}}},
    ))

    plain = schema_of("#/components/schemas/ErrorResponse")["content"]
    assert [documented["paths"][f"/route-{n}"]["post"]["responses"]["422"].get("content") for n in range(4)] == [
        plain, plain, {"application/json": {"schema": own}}, plain,
    ]
    assert "HTTPValidationError" not in str(documented)
