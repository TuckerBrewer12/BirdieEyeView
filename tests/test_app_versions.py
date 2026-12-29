from fastapi.testclient import TestClient

from api.main import create_app


def _client() -> TestClient:
    return TestClient(create_app(), base_url="http://localhost")


def test_app_version_names_the_oldest_supported_build(monkeypatch):
    monkeypatch.setenv("OLDEST_SUPPORTED_APP_VERSION", "1.4.0")

    response = _client().get("/api/v1/app-version")

    assert response.status_code == 200
    assert response.json() == {"oldest_supported": "1.4.0"}


def test_every_build_is_supported_until_a_minimum_is_set(monkeypatch):
    monkeypatch.delenv("OLDEST_SUPPORTED_APP_VERSION", raising=False)

    assert _client().get("/api/v1/app-version").json() == {"oldest_supported": "0.0.0"}


def test_v1_operation_ids_are_the_function_names_and_old_routes_keep_theirs():
    paths = create_app().openapi()["paths"]

    assert paths["/api/v1/app-version"]["get"]["operationId"] == "app_version"
    assert paths["/api/rounds/{round_id}"]["get"]["operationId"] == "get_round_api_rounds__round_id__get"
