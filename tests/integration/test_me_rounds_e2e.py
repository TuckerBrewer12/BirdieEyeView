import asyncio

import asyncpg
import pytest

from tests.integration.test_api_e2e import api, custom_course, save_round

pytestmark = pytest.mark.integration


def test_my_rounds_page_through_and_belong_to_me(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    course = custom_course(api, alice)
    saved = [save_round(api, alice, course, date=f"2026-10-0{day}") for day in (1, 2, 3)]

    first = api.client.get("/api/v1/me/rounds?limit=2", headers=alice["headers"]).json()
    rest = api.client.get(f"/api/v1/me/rounds?limit=2&cursor={first['next_cursor']}", headers=alice["headers"]).json()

    assert [r["id"] for r in first["items"] + rest["items"]] == saved[::-1]
    assert rest["next_cursor"] is None
    assert api.client.get("/api/v1/me/rounds", headers=bob["headers"]).json() == {"items": [], "next_cursor": None}
    assert api.client.get(f"/api/v1/me/rounds/{saved[0]}", headers=bob["headers"]).status_code == 404
    bad = api.client.get("/api/v1/me/rounds?cursor=nope", headers=alice["headers"])
    assert (bad.status_code, bad.json()["code"]) == (422, "INVALID_CURSOR")


def test_a_patch_changes_only_what_it_names_and_null_clears(api):
    alice = api.user("alice@example.com")
    round_id = save_round(api, alice, custom_course(api, alice))
    patch = lambda body: api.client.patch(f"/api/v1/me/rounds/{round_id}", headers=alice["headers"], json=body)
    hole = lambda body, n: {h["hole_number"]: h for h in body["hole_scores"]}[n]

    noted = patch({"notes": "windy", "hole_scores": [{"hole_number": 2, "putts": 1}]})
    assert noted.status_code == 200, noted.text
    before = hole(noted.json(), 2)["strokes"]
    cleared = patch({"notes": None, "hole_scores": [{"hole_number": 2, "strokes": None}]}).json()

    assert (noted.json()["notes"], cleared["notes"]) == ("windy", None)
    assert (before is not None, hole(cleared, 2)["strokes"], hole(cleared, 2)["putts"]) == (True, None, 1)
    assert patch({"hole_scores": None}).status_code == 422


def test_someone_elses_round_cannot_be_patched_linked_or_deleted(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    round_id = save_round(api, alice, custom_course(api, alice))
    url = f"/api/v1/me/rounds/{round_id}"

    assert api.client.patch(url, headers=bob["headers"], json={"notes": "mine"}).status_code == 404
    linked = api.client.post(f"{url}/link-course", headers=bob["headers"], json={"course_id": custom_course(api, bob)})
    assert linked.status_code == 404
    assert api.client.delete(url, headers=bob["headers"]).status_code == 404
    assert api.client.get(url, headers=alice["headers"]).json()["notes"] is None


def test_linking_returns_the_round_detail_and_delete_removes_it(api):
    alice = api.user("alice@example.com")
    round_id = save_round(api, alice, custom_course(api, alice))
    other = custom_course(api, alice, name="Other Links")
    url = f"/api/v1/me/rounds/{round_id}"

    linked = api.client.post(f"{url}/link-course", headers=alice["headers"], json={"course_id": other})
    assert linked.status_code == 200, linked.text
    assert (linked.json()["course"]["name"], len(linked.json()["hole_scores"])) == ("Other Links", 18)

    assert api.client.delete(url, headers=alice["headers"]).status_code == 204
    assert api.client.get(url, headers=alice["headers"]).status_code == 404
    assert api.client.delete(url, headers=alice["headers"]).status_code == 404


def _typed_round(course: str, strokes: int = 5) -> dict:
    return {"course_id": course, "tee_box": "Blue", "date": "2026-10-05",
            "hole_scores": [{"hole_number": n, "strokes": strokes} for n in range(1, 19)]}


def test_a_retried_create_returns_the_first_reply_and_saves_once(api):
    alice = api.user("alice@example.com")
    body = _typed_round(custom_course(api, alice))
    headers = {**alice["headers"], "Idempotency-Key": "save-1"}

    first = api.client.post("/api/v1/me/rounds", headers=headers, json=body)
    again = api.client.post("/api/v1/me/rounds", headers=headers, json=body)

    assert (first.status_code, again.status_code) == (201, 201), first.text
    assert again.json() == first.json() and first.json()["total_score"] == 90
    assert again.headers["Idempotent-Replayed"] == "true"
    assert len(api.client.get("/api/v1/me/rounds", headers=alice["headers"]).json()["items"]) == 1


def test_a_key_belongs_to_one_request_and_a_failed_one_frees_it(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    course = custom_course(api, alice)
    post = lambda who, body: api.client.post(
        "/api/v1/me/rounds", headers={**who["headers"], "Idempotency-Key": "k"}, json=body)

    assert post(alice, {"hole_scores": []}).status_code == 422
    assert post(alice, _typed_round(course)).status_code == 201
    reused = post(alice, _typed_round(course, strokes=4))
    assert (reused.status_code, reused.json()["code"]) == (422, "IDEMPOTENCY_KEY_REUSED")
    assert post(bob, _typed_round(custom_course(api, bob))).status_code == 201
    unkeyed = api.client.post("/api/v1/me/rounds", headers=alice["headers"], json=_typed_round(course))
    assert unkeyed.status_code == 422


def test_a_create_that_fails_after_saving_answers_its_retry_without_saving_again(api, monkeypatch):
    alice = api.user("alice@example.com")
    body = _typed_round(custom_course(api, alice))
    headers = {**alice["headers"], "Idempotency-Key": "half-done"}

    def fail(*_):
        raise RuntimeError("reply failed")

    with monkeypatch.context() as patched:
        patched.setattr("api.routers.me_rounds.round_detail", fail)
        assert api.client.post("/api/v1/me/rounds", headers=headers, json=body).status_code == 500
    retried = api.client.post("/api/v1/me/rounds", headers=headers, json=body)
    again = api.client.post("/api/v1/me/rounds", headers=headers, json=body)

    assert (retried.status_code, retried.json()["total_score"]) == (201, 90), retried.text
    assert again.json() == retried.json() and again.headers["Idempotent-Replayed"] == "true"
    assert len(api.client.get("/api/v1/me/rounds", headers=alice["headers"]).json()["items"]) == 1


def test_a_create_whose_key_cannot_be_kept_saves_nothing(api, monkeypatch):
    alice = api.user("alice@example.com")
    body = _typed_round(custom_course(api, alice))
    headers = {**alice["headers"], "Idempotency-Key": "unkept"}

    async def fail(*_):
        raise RuntimeError("keep failed")

    with monkeypatch.context() as patched:
        patched.setattr("database.repositories.idempotency_repo.IdempotencyRepositoryDB.keep", fail)
        assert api.client.post("/api/v1/me/rounds", headers=headers, json=body).status_code == 500
    assert api.client.get("/api/v1/me/rounds", headers=alice["headers"]).json()["items"] == []

    assert api.client.post("/api/v1/me/rounds", headers=headers, json=body).status_code == 201
    assert len(api.client.get("/api/v1/me/rounds", headers=alice["headers"]).json()["items"]) == 1


def test_a_key_is_kept_for_a_day(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    post = lambda body: api.client.post(
        "/api/v1/me/rounds", headers={**alice["headers"], "Idempotency-Key": "daily"}, json=body)
    assert post(_typed_round(course)).status_code == 201

    asyncio.run(_age_keys(api.url, hours=25))

    assert post(_typed_round(course, strokes=4)).status_code == 201


async def _age_keys(url: str, hours: int) -> None:
    conn = await asyncpg.connect(url)
    try:
        await conn.execute("UPDATE users.idempotency_keys SET created_at = created_at - make_interval(hours => $1)", hours)
    finally:
        await conn.close()
