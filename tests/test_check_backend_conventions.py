from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CI_SCRIPTS = ROOT / "scripts" / "ci"
if str(CI_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(CI_SCRIPTS))

from check_backend_conventions import check_source


def lines(source: str) -> list[int]:
    return [lineno for lineno, _ in check_source(textwrap.dedent(source))]


@pytest.mark.parametrize(
    "raise_line",
    [
        "raise HTTPException(422, str(exc))",
        "raise HTTPException(status_code=500, detail=str(exc))",
        'raise HTTPException(500, f"Save failed: {exc}")',
        'raise HTTPException(500, detail=f"Save failed: {exc!r}")',
        "raise HTTPException(500, detail=repr(exc.args[0]))",
        'raise fastapi.HTTPException(500, detail={"error": str(exc)})',
        "raise HTTPException(500, str(exc)) from exc",
    ],
)
def test_flags_exception_text_in_detail(raise_line):
    source = f"""
    try:
        save()
    except Exception as exc:
        {raise_line}
    """
    assert lines(source) == [5]


def test_flags_outer_exception_inside_nested_handler():
    source = """
    try:
        save()
    except ValueError as outer:
        try:
            rollback()
        except Exception:
            raise HTTPException(500, str(outer))
    """
    assert lines(source) == [8]


@pytest.mark.parametrize(
    "raise_line",
    [
        'raise HTTPException(500, "Could not save the round.")',
        "raise HTTPException(exc.status_code, detail=exc.detail)",
        "raise HTTPException(500, detail=GENERIC_ERROR) from exc",
        'raise HTTPException(404, f"Round {round_id} not found")',
    ],
)
def test_allows_fixed_messages(raise_line):
    source = f"""
    try:
        save()
    except Exception as exc:
        {raise_line}
    """
    assert lines(source) == []


def test_ignores_str_of_same_name_outside_except():
    source = """
    def f(exc):
        raise HTTPException(400, str(exc))
    """
    assert lines(source) == []


@pytest.mark.parametrize(
    "snippet",
    [
        "is_complete = holes_played == 18",
        "ok = len(self.holes) != 18",
        "ok = 1 <= hole_num <= 18",
        "ok = len(front) < 9",
        "ok = round.hole_count >= 18",
        "ok = r.holes_played() < 18",
        "ok = count_holes(r) >= 9",
        "hole_count = 18",
        "num_holes: int = 9",
        "xs = [i for i in range(1, 19)]",
        "xs = [i for i in range(10, 19)]",
        "xs = [i for i in range(18)]",
    ],
)
def test_flags_hard_coded_hole_counts(snippet):
    assert lines(snippet) == [1]


@pytest.mark.parametrize(
    "snippet",
    [
        "ok = handicap <= 18",
        "ok = holes_played == HOLES_PER_ROUND",
        "HOLES_PER_NINE = 9",
        "HOLES_PER_ROUND: int = 18",
        "ok = len(xs) > 10",
        "ok = r.holes_played() < HOLES_PER_ROUND",
        "ok = r.handicap() <= 18",
        "ok = score >= 9",
        "xs = range(1, 6)",
        "xs = range(0, 18, 2)",
        "xs = range(n)",
        "max_retries = 9",
    ],
)
def test_allows_unrelated_numbers(snippet):
    assert lines(snippet) == []


def history_lines(source: str, filename: str) -> list[int]:
    return [lineno for lineno, message in check_source(textwrap.dedent(source), filename) if "PlayerHistory" in message]


@pytest.mark.parametrize("call", ["get_rounds_for_user(str(user.id), limit=None)", "get_rounds_for_users([str(user.id)])"])
def test_rounds_load_through_player_history_only(call):
    source = f"""
    async def route(db, user):
        return await db.rounds.{call}
    """
    assert history_lines(source, "api/routers/stats.py") == [3]
    assert history_lines(source, "analytics/player_history.py") == []


@pytest.mark.parametrize("call", ["hcap.player_index_window(user, rounds)", "player_handicap_trend(user, rounds)"])
def test_player_handicap_entry_points_belong_to_player_history(call):
    source = f"""
    def build(user, rounds):
        return {call}
    """
    assert history_lines(source, "api/dashboard_responses.py") == [3]
    assert history_lines(source, "analytics/player_history.py") == []
    assert history_lines(source, "analytics/handicap.py") == []


@pytest.mark.parametrize("call", ["list(reversed(rounds))", "el.chronological(rounds)"])
def test_api_code_leaves_round_order_to_player_history(call):
    source = f"""
    def build(rounds):
        return {call}
    """
    assert history_lines(source, "api/analytics_responses.py") == [3]
    assert history_lines(source, "analytics/scoring.py") == []


def findings(source: str, filename: str, words: str) -> list[int]:
    return [lineno for lineno, message in check_source(textwrap.dedent(source), filename) if words in message]


def test_production_code_has_no_docstrings():
    source = '''
    """Module text."""
    class Course:
        """Class text."""
        def par(self):
            """Method text."""
            return 72
    '''
    assert findings(source, "models/course.py", "docstrings") == [2, 4, 6]
    assert findings("def par():\n    text = 'not a docstring'\n    return text\n", "models/course.py", "docstrings") == []


@pytest.mark.parametrize(
    "raise_line",
    [
        "raise HTTPException(500, OCR_FAILED)",
        "raise HTTPException(status_code=500, detail=GENERIC)",
        "raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, GENERIC)",
    ],
)
def test_routers_leave_500s_to_the_app_wide_handler(raise_line):
    source = f"""
    async def read():
        {raise_line}
    """
    assert findings(source, "api/routers/scan.py", "doesn't raise a 500") == [3]
    assert findings(source, "api/main.py", "doesn't raise a 500") == []
    assert findings("raise HTTPException(422, OCR_TEXT_TOO_LONG)\n", "api/routers/scan.py", "500") == []


@pytest.mark.parametrize(
    "read",
    ['os.environ.get("SECRET_KEY")', 'os.getenv("SECRET_KEY", "")', 'os.environ["SECRET_KEY"]', "env_str(name)"],
)
def test_settings_are_read_through_config_by_name(read):
    assert findings(f"key = {read}\n", "api/security.py", "env_str") == [1]
    assert findings("from os import environ\n", "api/security.py", "env_str") == [1]
    assert findings('key = env_str("SECRET_KEY", "")\nport = env_int("PORT", 8000)\n', "api/security.py", "env_str") == []


@pytest.mark.parametrize(
    "decorator",
    [
        '@router.post("", status_code=201)',
        '@router.put("/{course_id}")',
        '@app.get("/version")',
        '@router.get("/raw", response_model=None)',
    ],
)
def test_every_documented_route_declares_its_response_model(decorator):
    source = f"""
    {decorator}
    async def handler():
        return reply()
    """
    assert findings(source, "api/routers/courses.py", "response_model") == [2]


@pytest.mark.parametrize(
    "decorator",
    [
        '@router.post("", response_model=CourseSummaryResponse, status_code=201)',
        '@router.delete("/{round_id}", status_code=204)',
        '@router.delete("/{tee_id}", status_code=status.HTTP_204_NO_CONTENT)',
        '@app.api_route("/health", methods=["GET", "HEAD"], include_in_schema=False)',
    ],
)
def test_routes_with_a_model_no_body_or_no_schema_entry_pass(decorator):
    source = f"""
    {decorator}
    async def handler():
        return reply()
    """
    assert findings(source, "api/routers/courses.py", "response_model") == []


def test_request_and_response_classes_live_in_schema_modules():
    source = """
    class LinkCourseRequest(BaseModel):
        course_id: str
    class CourseReply(BaseModel):
        id: str
    class RoundResponse:
        pass
    """
    assert findings(source, "api/routers/rounds.py", "schema module") == [2, 4, 6]
    assert findings(source, "services/round_service.py", "schema module") == [2, 6]
    assert findings(source, "api/schemas.py", "schema module") == []


@pytest.mark.parametrize(
    "expression",
    ["(r.get_total_gir() or 0) >= t", "sorted(scores, key=lambda s: s.hole_number or 0)", "putts or 0.0"],
)
def test_figures_never_treat_unknown_as_zero(expression):
    source = f"value = {expression}\n"
    assert findings(source, "analytics/achievements.py", "or 0") == [1]
    assert findings(source, "models/round.py", "or 0") == [1]
    assert findings(source, "api/auth_http.py", "or 0") == []
    assert findings('label = color or ""\nflag = done or False\n', "models/tee.py", "or 0") == []


@pytest.mark.parametrize(
    "call",
    [
        'logger.info("Scan received: %s", file.filename)',
        'logger.info("Scan saved: %s", req.course_name)',
        'logger.info("Putts row: %s", cells)',
        'logger.info("Anchor: %s", anchor_cells[0])',
        'logger.warning(f"No row for {player_name}")',
        'logger.info("Signed in: " + user.name)',
        'logger.error("Bad card: %s", str(raw_markdown))',
        'logger.info("Signed in", extra={"who": user.email})',
        'logging.getLogger(__name__).info("Player: %s", player_name)',
        'logger.info("Player: {}".format(player_name))',
        'logger.info("Player: {who}".format(who=player_name))',
        'logger.info("Signed in: %s", user.email.lower())',
        'logger.info("Row: %s", ", ".join(cells))',
    ],
)
def test_collected_logs_never_carry_names_or_card_text(call):
    assert findings(call + "\n", "services/scan_ocr.py", "in the logs") == [1]


def test_collected_logs_never_carry_a_caught_error():
    source = "try:\n    read()\nexcept ValueError as exc:\n    logger.warning('Read failed: %s', exc)\n"
    assert findings(source, "services/scan_ocr.py", "in the logs") == [4]


@pytest.mark.parametrize(
    "call",
    [
        'logger.info("Scan received: chars=%d", len(raw_markdown))',
        'logger.info("Scan saved: %s", bool(req.course_name))',
        'logger.info("Signed in: %s", email_fingerprint(req.email))',
        'logger.info("Signed in: %s", user.id)',
        'logging.getLogger(__name__).info("Row has %d cells", len(cells))',
        'logger.info("Signed in: {}".format(email_fingerprint(req.email)))',
        'logger.warning("Temporary file kept: %s", path.name, exc_info=True)',
        'logger.debug("Raw card: %s", raw_markdown)',
        'diagnostics.append(player_name)',
    ],
)
def test_collected_logs_may_carry_counts_ids_and_fingerprints(call):
    assert findings(call + "\n", "services/scan_ocr.py", "in the logs") == []


def test_collected_logs_may_carry_the_error_type():
    source = "try:\n    read()\nexcept ValueError as exc:\n    logger.warning('Read failed: %s', type(exc).__name__)\n"
    assert findings(source, "services/scan_ocr.py", "in the logs") == []


@pytest.mark.parametrize(
    "statement",
    [
        'await conn.execute("SET statement_timeout = 5000")',
        'await conn.execute("SET SESSION search_path TO users")',
        'await conn.execute("SET ROLE reporting")',
        'await conn.execute("SET TIME ZONE \'UTC\'")',
        'await conn.execute("LISTEN round_changes")',
        'await conn.execute("SELECT pg_advisory_lock($1)", key)',
        'await conn.fetchval("SELECT pg_try_advisory_lock_shared($1)", key)',
        "await conn.execute(\"SELECT set_config('app.user', $1, false)\", uid)",
        'await conn.execute("DECLARE c CURSOR WITH HOLD FOR SELECT 1")',
        "await conn.add_listener('rounds', callback)",
    ],
)
def test_pooled_connections_keep_no_session_state(statement):
    assert findings(f"{statement}\n", "database/repositories/round_repo.py", "Session state") == [1]


@pytest.mark.parametrize(
    "statement",
    [
        'await conn.execute("SET LOCAL lock_timeout = \'5s\'")',
        'await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", key)',
        "await conn.execute(\"SELECT set_config('app.user', $1, true)\", uid)",
        'await conn.execute("UPDATE users.users SET password_hash = $2 WHERE id = $1", uid, h)',
        'await conn.execute("INSERT INTO t VALUES ($1) ON CONFLICT (id) DO UPDATE SET par = EXCLUDED.par", v)',
        'message = "Set a new password to continue."',
    ],
)
def test_transaction_scoped_state_and_plain_updates_pass(statement):
    assert findings(f"{statement}\n", "database/repositories/round_repo.py", "Session state") == []


@pytest.mark.parametrize(
    ("filename", "source", "flagged"),
    [
        ("services/x.py", "from api.schemas import RoundResponse", True),
        ("models/x.py", "from analytics.handicap import course_handicap", True),
        ("models/x.py", "import database.converters", True),
        ("analytics/x.py", "from services.scan_service import ScanService", True),
        ("database/x.py", "from analytics.player_history import PlayerHistory", True),
        ("services/x.py", "from database.db_manager import DatabaseManager", False),
        ("analytics/x.py", "from models.round import Round", False),
        ("models/x.py", "from models.hole import HOLES_PER_ROUND", False),
        ("api/x.py", "from services.scan_service import ScanService", False),
        ("services/x.py", "from .scan_image import prepare_for_ocr", False),
    ],
)
def test_layers_import_only_the_layers_below(filename: str, source: str, flagged: bool) -> None:
    findings = check_source(source, filename=filename)
    assert bool(findings) is flagged
