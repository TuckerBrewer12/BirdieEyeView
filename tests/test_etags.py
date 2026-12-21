from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.etags import ETagMiddleware

STATE = {"score": 72}


def _client() -> TestClient:
    app = FastAPI()
    app.add_middleware(ETagMiddleware, prefixes=("/api/stats/",))

    @app.get("/api/stats/score")
    def score():
        return STATE

    @app.get("/api/stats/missing")
    def missing():
        raise HTTPException(404, "missing")

    @app.get("/api/other")
    def other():
        return STATE

    @app.post("/api/stats/score")
    def write():
        return STATE

    return TestClient(app)


def test_a_stats_reply_carries_a_tag_and_must_be_revalidated():
    reply = _client().get("/api/stats/score")

    assert reply.status_code == 200 and reply.json() == STATE
    assert reply.headers["etag"].startswith('W/"')
    assert reply.headers["cache-control"] == "private, no-cache"


def test_an_unchanged_reply_is_a_bodyless_304_and_a_changed_one_is_sent_again():
    client = _client()
    tag = client.get("/api/stats/score").headers["etag"]

    unchanged = client.get("/api/stats/score", headers={"If-None-Match": tag})
    STATE["score"] = 70
    changed = client.get("/api/stats/score", headers={"If-None-Match": tag})
    STATE["score"] = 72

    assert (unchanged.status_code, unchanged.content, unchanged.headers["etag"]) == (304, b"", tag)
    assert "content-length" not in unchanged.headers or unchanged.headers["content-length"] == "0"
    assert changed.status_code == 200 and changed.json() == {"score": 70}
    assert changed.headers["etag"] != tag


def test_errors_writes_and_other_paths_are_left_alone():
    client = _client()

    replies = [client.get("/api/stats/missing"), client.post("/api/stats/score"), client.get("/api/other")]

    assert [reply.status_code for reply in replies] == [404, 200, 200]
    assert not any("etag" in reply.headers for reply in replies)
