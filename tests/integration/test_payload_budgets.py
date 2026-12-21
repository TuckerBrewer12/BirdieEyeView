import asyncio
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import asyncpg
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

import api.main as api_main
from analytics import dashboard
from api.routers import auth
from database import DatabaseManager
from models import Course, HoleScore, Round
from tests.integration.conftest import SCHEMA_PATH, _get_test_database_url

pytestmark = pytest.mark.integration

DATA = Path(__file__).resolve().parents[2] / "data"
SEASONS = 4
EMAIL = "scheffler@example.com"
PASSWORD = "correct horse battery"

BUDGETS_KB = {
    "/api/auth/verify-email?token={verify_token}": 1,
    "/api/auth/me": 1,
    "/api/health": 1,
    "/api/courses?limit=50&offset=0&user_id={user_id}": 5,
    "/api/courses/search?q=Club&user_id={user_id}&include_record=true": 3,
    "/api/courses/{course_id}": 2,
    "/api/users/{user_id}": 1,
    "/api/users/{user_id}/tees": 1,
    "/api/users/me/friends": 1,
    "/api/rounds/user/{user_id}?limit=100&offset=0": 171,
    "/api/rounds/{round_id}": 8,
    "/api/stats/dashboard/{user_id}": 22,
    "/api/stats/analytics/{user_id}?limit=500": 409,
    "/api/stats/{user_id}/played-courses": 2,
    "/api/stats/{user_id}/goal-report?limit=20": 3,
    "/api/stats/{user_id}/benchmark?against=handicap&handicap=10&limit=20": 1,
    "/api/stats/compare/{user_id}/{round_id}": 2,
    "/api/stats/course-analytics/{user_id}/{course_id}": 39,
    "/api/v1/app-version": 1,
    "/api/v1/me/stats/overview": 22,
    "/api/v1/me/stats/scoring?limit=500": 130,
    "/api/v1/me/stats/short-game?limit=500": 110,
    "/api/v1/me/handicap?limit=500": 50,
    "/api/v1/me/goal?limit=20": 3,
    "/api/v1/me/benchmark?against=handicap&handicap=10&limit=20": 1,
    "/api/v1/me/rounds/{round_id}/comparison": 2,
}


def _route(template: str) -> str:
    return template.split("?", 1)[0]


def _read(name: str) -> list[dict]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


async def _reset_schema(url: str) -> None:
    conn = await asyncpg.connect(url)
    try:
        await conn.execute("DROP SCHEMA IF EXISTS courses CASCADE; DROP SCHEMA IF EXISTS users CASCADE;")
        await conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
    finally:
        await conn.close()


async def _load_scheffler(url: str, user_id: str) -> str:
    rounds = _read("scheffler_rounds.json")
    to_today = dashboard.today() - max(date.fromisoformat(r["date"]) for r in rounds)
    pool = await asyncpg.create_pool(url, min_size=1, max_size=1)
    try:
        db = DatabaseManager(pool)
        courses = {c["name"]: await db.courses.create_course(Course(**c)) for c in _read("scheffler_courses.json")}
        for season in range(SEASONS):
            for r in rounds:
                course = courses[r["course_name"]]
                played = date.fromisoformat(r["date"]) + to_today - timedelta(days=365 * season)
                round_ = Round(
                    course=course,
                    tee_box=r.get("tee_box"),
                    date=played.isoformat(),
                    hole_scores=[HoleScore(**hole) for hole in r["hole_scores"]],
                    notes=r.get("tournament"),
                )
                await db.rounds.create_round(round_, user_id, course_id=str(course.id))
        most_played = Counter(r["course_name"] for r in rounds).most_common(1)[0][0]
        return str(courses[most_played].id)
    finally:
        await pool.close()


def _measure_every_route(monkeypatch) -> dict[str, int]:
    url = _get_test_database_url()
    asyncio.run(_reset_schema(url))
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SECRET_KEY", "payload-budget-only-secret-key-not-used-elsewhere")
    monkeypatch.setenv("APP_ENV", "development")
    links: list[str] = []
    monkeypatch.setattr(auth, "send_verification_email", AsyncMock(side_effect=lambda to, link: links.append(link)))

    with TestClient(api_main.create_app(), base_url="http://localhost") as client:
        registered = client.post("/api/auth/register", json={"name": "Scottie Scheffler", "email": EMAIL, "password": PASSWORD})
        assert registered.status_code == 201, registered.text
        ids = {"verify_token": links[-1].split("token=", 1)[1]}
        sizes = {}
        verify_template = next(iter(BUDGETS_KB))
        verified = client.get(verify_template.format(**ids))
        assert verified.status_code == 200, verified.text
        sizes[verify_template] = len(verified.content)

        login = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()
        client.cookies.clear()
        headers = {"Authorization": f"Bearer {login['access_token']}"}
        ids["user_id"] = login["user_id"]
        ids["course_id"] = asyncio.run(_load_scheffler(url, ids["user_id"]))
        ids["round_id"] = client.get(f"/api/rounds/user/{ids['user_id']}?limit=1", headers=headers).json()[0]["id"]
        goal = client.patch(f"/api/users/{ids['user_id']}", headers=headers, json={"scoring_goal": 68})
        assert goal.status_code == 200, goal.text

        for template in list(BUDGETS_KB)[1:]:
            response = client.get(template.format(**ids), headers=headers)
            assert response.status_code == 200, f"{template}: {response.status_code} {response.text[:200]}"
            sizes[template] = len(response.content)
    return sizes


def test_every_get_route_has_a_payload_budget():
    routes = {
        route.path
        for route in api_main.create_app().routes
        if isinstance(route, APIRoute) and "GET" in route.methods and route.path.startswith("/api/")
    }
    budgeted = {_route(template) for template in BUDGETS_KB}

    assert routes - budgeted == set(), "Add a budget to BUDGETS_KB in tests/integration/test_payload_budgets.py"
    assert budgeted - routes == set(), "These budgets name routes that no longer exist"


def test_responses_stay_within_their_payload_budgets(monkeypatch):
    sizes = _measure_every_route(monkeypatch)
    table = "\n".join(f"{size / 1000:8.1f} kB / {BUDGETS_KB[t]:>4} kB  {t}" for t, size in sizes.items())
    over = [t for t, size in sizes.items() if size > BUDGETS_KB[t] * 1000]

    assert over == [], (
        f"{len(over)} responses are over their budget on the Scheffler fixture "
        f"({SEASONS * len(_read('scheffler_rounds.json'))} rounds). Send less, or raise the budget in "
        f"BUDGETS_KB and say why in the PR.\n{table}"
    )
