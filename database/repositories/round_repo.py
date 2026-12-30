import asyncpg
from collections import defaultdict
from datetime import date
from typing import Dict, List, Optional, Sequence
from uuid import UUID, uuid4

from pydantic import ValidationError

from models import HoleScore, Round
from database.converters import round_from_summary_row, round_from_rows, round_to_row, hole_score_to_row, course_from_rows
from database.connection import write_transaction
from database.exceptions import DuplicateError, IntegrityError
from database.repositories.course_repo import CourseRepositoryDB
from database.repositories.user_tee_repo import user_tees_from_rows


ROUND_FIELD_MAP = {
    "round_date": "date",
    "notes": "notes",
    "course_name_played": "course_name_played",
    "tee_box_played": "tee_box",
    "intended_holes": "intended_holes",
    "supplied_total_putts": "total_putts",
    "supplied_total_gir": "total_gir",
}
ROUND_FIELDS = frozenset(ROUND_FIELD_MAP) | {
    "tee_id",
    "user_tee_id",
    "total_score",
    "holes_played",
    "is_complete",
}


def _group_by(rows, key: str) -> dict:
    grouped: dict = defaultdict(list)
    for row in rows:
        grouped[row[key]].append(row)
    return grouped


async def _load_hole_scores(conn, round_ids: list) -> dict:
    rows = await conn.fetch(
        "SELECT * FROM users.hole_scores WHERE round_id = ANY($1::uuid[]) ORDER BY hole_number",
        round_ids,
    )
    return _group_by(rows, "round_id")


async def _load_courses(conn, course_ids: set) -> dict:
    if not course_ids:
        return {}
    ids = list(course_ids)
    course_rows = await conn.fetch("SELECT * FROM courses.courses WHERE id = ANY($1::uuid[])", ids)
    hole_rows = await conn.fetch(
        "SELECT * FROM courses.holes WHERE course_id = ANY($1::uuid[]) ORDER BY hole_number", ids
    )
    tee_rows = await conn.fetch("SELECT * FROM courses.tees WHERE course_id = ANY($1::uuid[])", ids)
    tee_ids = [tee["id"] for tee in tee_rows]
    yardage_rows, rating_rows = [], []
    if tee_ids:
        yardage_rows = await conn.fetch(
            "SELECT * FROM courses.tee_yardages WHERE tee_id = ANY($1::uuid[]) ORDER BY hole_number", tee_ids
        )
        rating_rows = await conn.fetch("SELECT * FROM courses.tee_ratings WHERE tee_id = ANY($1::uuid[])", tee_ids)
    holes_by_course = _group_by(hole_rows, "course_id")
    tees_by_course = _group_by(tee_rows, "course_id")
    yardages_by_tee = _group_by(yardage_rows, "tee_id")
    ratings_by_tee = _group_by(rating_rows, "tee_id")
    return {
        row["id"]: course_from_rows(
            row, holes_by_course[row["id"]], tees_by_course[row["id"]], yardages_by_tee, ratings_by_tee
        )
        for row in course_rows
    }


async def _load_user_tees(conn, user_tee_ids: set) -> dict:
    if not user_tee_ids:
        return {}
    rows = await conn.fetch("SELECT * FROM users.user_tees WHERE id = ANY($1::uuid[])", list(user_tee_ids))
    return dict(zip([row["id"] for row in rows], await user_tees_from_rows(conn, rows)))


async def _load_tee_colors(conn, tee_ids: set) -> dict:
    if not tee_ids:
        return {}
    rows = await conn.fetch("SELECT id, color FROM courses.tees WHERE id = ANY($1::uuid[])", list(tee_ids))
    return {row["id"]: row["color"] for row in rows}


class RoundRepositoryDB:
    def __init__(self, pool: asyncpg.Pool, course_repo: CourseRepositoryDB):
        self._pool = pool
        self._course_repo = course_repo

    async def _validate_references(self, conn, user_id, course_id, tee_id, user_tee_id):
        course = None
        if course_id is not None:
            course = await conn.fetchrow(
                "SELECT id,user_id,total_holes FROM courses.courses WHERE id = $1 FOR SHARE",
                course_id,
            )
            if not course or (course["user_id"] is not None and course["user_id"] != user_id):
                raise IntegrityError("Round course is missing or inaccessible")
        if tee_id is not None:
            tee = await conn.fetchrow("SELECT course_id FROM courses.tees WHERE id = $1 FOR KEY SHARE", tee_id)
            if not tee or course_id is None or tee["course_id"] != course_id:
                raise IntegrityError("Played tee does not belong to the round course")
        if user_tee_id is not None:
            tee = await conn.fetchrow(
                "SELECT user_id,course_id FROM users.user_tees WHERE id = $1 FOR KEY SHARE",
                user_tee_id,
            )
            if not tee or tee["user_id"] != user_id or (tee["course_id"] is not None and tee["course_id"] != course_id):
                raise IntegrityError("Custom tee is missing, inaccessible or belongs to another course")
        return course

    async def _resolve_tee_id(self, conn, course_id: UUID, tee_color: str) -> Optional[UUID]:
        row = await conn.fetchrow(
            """SELECT id FROM courses.tees
               WHERE course_id = $1 AND LOWER(color) = LOWER($2)""",
            course_id,
            tee_color,
        )
        return row["id"] if row else None

    async def _load_hole_id_map(self, conn, course_id: UUID) -> dict:
        rows = await conn.fetch(
            "SELECT id, hole_number FROM courses.holes WHERE course_id = $1",
            course_id,
        )
        return {r["hole_number"]: r["id"] for r in rows}

    async def _assemble_round(self, conn, round_row) -> Round:
        return (await self._assemble_rounds(conn, [round_row]))[0]

    async def _assemble_rounds(self, conn, round_rows) -> List[Round]:
        if not round_rows:
            return []
        scores_by_round = await _load_hole_scores(conn, [row["id"] for row in round_rows])
        courses_by_id = await _load_courses(conn, {row["course_id"] for row in round_rows if row["course_id"]})
        user_tees_by_id = await _load_user_tees(conn, {row["user_tee_id"] for row in round_rows if row["user_tee_id"]})
        tee_colors_by_id = await _load_tee_colors(
            conn, {row["tee_id"] for row in round_rows if row["tee_id"] and not row["tee_box_played"]}
        )
        return [
            round_from_rows(
                row,
                scores_by_round[row["id"]],
                courses_by_id.get(row["course_id"]),
                row["tee_box_played"] or tee_colors_by_id.get(row["tee_id"]),
                user_tees_by_id.get(row["user_tee_id"]),
            )
            for row in round_rows
        ]

    async def get_round_owner_id(self, round_id: str) -> Optional[str]:
        try:
            rid = UUID(round_id)
        except (TypeError, ValueError):
            return None
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow("SELECT user_id FROM users.rounds WHERE id = $1", rid)
            return str(row["user_id"]) if row else None

    async def get_stats_version(self, user_id: str) -> Optional[int]:
        async with self._pool.acquire() as conn:
            return await conn.fetchval("SELECT version FROM users.stats_versions WHERE user_id = $1", UUID(user_id))

    async def get_played_courses_for_user(self, user_id: str) -> list:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT DISTINCT c.id, c.name, c.location
                   FROM users.rounds r
                   JOIN courses.courses c ON r.course_id = c.id
                   WHERE r.user_id = $1
                   ORDER BY c.name, c.id""",
                UUID(user_id),
            )
        return [{"id": str(r["id"]), "name": r["name"], "location": r["location"]} for r in rows]

    async def get_round(self, round_id: str, *, user_id=None, connection=None) -> Optional[Round]:
        if connection is not None:
            return await self._get_round_on(connection, round_id, user_id)
        async with self._pool.acquire() as conn:
            return await self._get_round_on(conn, round_id, user_id)

    async def _get_round_on(self, conn, round_id: str, user_id) -> Optional[Round]:
        values = [UUID(round_id)]
        where = "id = $1"
        if user_id:
            values.append(UUID(user_id))
            where += " AND user_id = $2"
        row = await conn.fetchrow(f"SELECT * FROM users.rounds WHERE {where}", *values)
        if not row:
            return None
        return await self._assemble_round(conn, row)

    async def get_round_summaries_for_user(
        self,
        user_id: str,
        *,
        limit: Optional[int] = 100,
        offset: int = 0,
        course_ids: Optional[List[str]] = None,
    ) -> List[Round]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """WITH page AS (
                    SELECT id, course_id, tee_box_played, round_date, course_name_played, intended_holes, notes, supplied_total_putts, supplied_total_gir, created_at
                    FROM users.rounds
                    WHERE user_id = $1
                      AND ($4::uuid[] IS NULL OR course_id = ANY($4::uuid[]))
                    ORDER BY round_date DESC NULLS LAST, created_at DESC NULLS LAST, id DESC
                    LIMIT $2 OFFSET $3
                )
                SELECT
                    p.id, p.course_id, p.tee_box_played, p.round_date, p.course_name_played, p.intended_holes, p.notes, p.supplied_total_putts, p.supplied_total_gir,
                    c.total_holes AS course_total_holes,
                    c.name AS course_name,
                    c.par AS course_par,
                    (SELECT json_agg(json_build_object('number', ch.hole_number, 'par', ch.par) ORDER BY ch.hole_number)
                     FROM courses.holes ch WHERE ch.course_id=p.course_id) AS course_holes,
                    holes.hole_scores
                FROM page p
                LEFT JOIN courses.courses c ON c.id = p.course_id
                LEFT JOIN LATERAL (
                    SELECT json_agg(
                        json_build_object(
                            'hole_number', hs.hole_number,
                            'strokes', hs.strokes,
                            'played', hs.played,
                            'putts', hs.putts,
                            'green_in_regulation', hs.green_in_regulation,
                            'par_played', hs.par_played
                        )
                        ORDER BY hs.hole_number
                    ) AS hole_scores
                    FROM users.hole_scores hs
                    WHERE hs.round_id = p.id AND hs.hole_number IS NOT NULL
                ) holes ON true
                ORDER BY p.round_date DESC NULLS LAST, p.created_at DESC NULLS LAST, p.id DESC""",
                UUID(user_id), limit, offset,
                [UUID(c) for c in course_ids] if course_ids is not None else None,
            )
            courses: dict = {}
            return [round_from_summary_row(r, courses) for r in rows]

    async def get_rounds_for_user(
        self,
        user_id: str,
        *,
        limit: Optional[int] = 20,
        offset: int = 0,
        course_id: Optional[str] = None,
        date_from: Optional[date] = None,
    ) -> List[Round]:
        conditions = ["user_id = $1"]
        params: list = [UUID(user_id)]
        n = 2
        if course_id is not None:
            conditions.append(f"course_id = ${n}")
            params.append(UUID(course_id))
            n += 1
        if date_from is not None:
            conditions.append(f"round_date >= ${n}")
            params.append(date_from)
            n += 1
        where = " AND ".join(conditions)
        params += [limit, offset]
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                f"""SELECT * FROM users.rounds
                   WHERE {where}
                   ORDER BY round_date DESC NULLS LAST, created_at DESC NULLS LAST, id DESC
                   LIMIT ${n} OFFSET ${n + 1}""",
                *params,
            )
            return await self._assemble_rounds(conn, rows)

    async def get_round_counts(self, user_ids: Sequence[str]) -> Dict[str, int]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT user_id, COUNT(*) AS rounds FROM users.rounds WHERE user_id = ANY($1::uuid[]) GROUP BY user_id",
                [UUID(user_id) for user_id in user_ids],
            )
        return {str(row["user_id"]): row["rounds"] for row in rows}

    async def get_rounds_for_users(self, user_ids: Sequence[str]) -> Dict[str, List[Round]]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT * FROM users.rounds
                   WHERE user_id = ANY($1::uuid[])
                   ORDER BY round_date DESC NULLS LAST, created_at DESC NULLS LAST, id DESC""",
                [UUID(user_id) for user_id in user_ids],
            )
            rounds = await self._assemble_rounds(conn, rows)
        by_user: Dict[str, List[Round]] = defaultdict(list)
        for row, round_ in zip(rows, rounds):
            by_user[str(row["user_id"])].append(round_)
        return by_user

    async def get_latest_rounds_for_user(self, user_id: str, *, limit: int) -> List[Round]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT * FROM users.rounds
                   WHERE user_id = $1
                   ORDER BY round_date DESC NULLS FIRST, created_at DESC NULLS LAST, id DESC
                   LIMIT $2""",
                UUID(user_id), limit,
            )
            return await self._assemble_rounds(conn, rows)

    async def claim_round_id(self, round_id: UUID, user_id: str, *, connection) -> Optional[Round]:
        await connection.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", str(round_id))
        return await self.get_round(str(round_id), user_id=user_id, connection=connection)

    async def create_round(
        self,
        round_: Round,
        user_id: str,
        *,
        course_id: Optional[str] = None,
        tee_id: Optional[str] = None,
        user_tee_id: Optional[str] = None,
        round_id: Optional[UUID] = None,
        connection=None,
    ) -> Round:
        try:
            round_to_row(round_, UUID(user_id))
            new_round_id: UUID
            async with write_transaction(self._pool, connection) as conn:
                resolved_course_id = (
                    UUID(course_id)
                    if course_id
                    else UUID(round_.course.id)
                    if round_.course and round_.course.id
                    else None
                )
                resolved_tee_id = UUID(tee_id) if tee_id else None
                resolved_user_tee_id = (
                    UUID(user_tee_id)
                    if user_tee_id
                    else (UUID(round_.user_tee.id) if round_.user_tee and round_.user_tee.id else None)
                )
                if round_.course and round_.course.id and UUID(round_.course.id) != resolved_course_id:
                    raise IntegrityError("Round course and explicit course ID disagree")
                if round_.user_tee and round_.user_tee.id and UUID(round_.user_tee.id) != resolved_user_tee_id:
                    raise IntegrityError("Round custom tee and explicit custom tee ID disagree")
                linked_course = await self._validate_references(
                    conn,
                    UUID(user_id),
                    resolved_course_id,
                    resolved_tee_id,
                    resolved_user_tee_id,
                )
                if linked_course and linked_course.get("total_holes") == 9:
                    numbers = [score.hole_number for score in round_.hole_scores]
                    if any(number > 9 for number in numbers) or any(
                        number > 9 for number in (round_.intended_holes or ())
                    ):
                        raise IntegrityError("Round holes are outside the linked course layout")
                if resolved_course_id is not None:
                    stored_course = await self._course_repo.get_course(str(resolved_course_id), connection=conn)
                    if stored_course is None:
                        raise IntegrityError("Linked course is missing")
                    round_ = Round(**{**round_.model_dump(), "course": stored_course})

                if not resolved_tee_id and resolved_course_id and round_.tee_box:
                    resolved_tee_id = await self._resolve_tee_id(conn, resolved_course_id, round_.tee_box)

                row_data = round_to_row(round_, UUID(user_id), resolved_course_id, resolved_tee_id)
                round_row = await conn.fetchrow(
                    """INSERT INTO users.rounds
                       (id, user_id, course_id, tee_id, user_tee_id, round_date, total_score,
                        is_complete, holes_played, notes,
                        course_name_played, tee_box_played, intended_holes,
                        supplied_total_putts, supplied_total_gir)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
                       RETURNING *""",
                    round_id or uuid4(),
                    row_data["user_id"],
                    row_data["course_id"],
                    row_data["tee_id"],
                    resolved_user_tee_id,
                    row_data["round_date"],
                    row_data["total_score"],
                    row_data["is_complete"],
                    row_data["holes_played"],
                    row_data["notes"],
                    row_data["course_name_played"],
                    row_data["tee_box_played"],
                    row_data["intended_holes"],
                    row_data["supplied_total_putts"],
                    row_data["supplied_total_gir"],
                )
                new_round_id = round_row["id"]

                hole_id_map = {}
                if resolved_course_id:
                    hole_id_map = await self._load_hole_id_map(conn, resolved_course_id)

                par_by_hole = {}
                if round_.course and round_.course.holes:
                    for h in round_.course.holes:
                        if h.number is not None and h.par is not None:
                            par_by_hole[h.number] = h.par

                if round_.hole_scores:
                    score_tuples = []
                    for hs in round_.hole_scores:
                        hole_id = hole_id_map.get(hs.hole_number)
                        if hs.hole_number in par_by_hole and hs.par_played is None:
                            hs = HoleScore(**{**hs.model_dump(), "par_played": par_by_hole[hs.hole_number]})
                        score_tuples.append(hole_score_to_row(hs, new_round_id, hole_id))
                    if score_tuples:
                        await conn.executemany(
                            """INSERT INTO users.hole_scores
                               (round_id, hole_id, hole_number, strokes,
                                net_score, putts, shots_to_green,
                                fairway_hit, green_in_regulation,
                                par_played, handicap_played, played)
                               VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)""",
                            score_tuples,
                        )
            return await self.get_round(str(new_round_id), connection=connection)
        except asyncpg.UniqueViolationError as e:
            raise DuplicateError(str(e)) from e
        except asyncpg.IntegrityConstraintViolationError as e:
            raise IntegrityError(str(e)) from e
        except ValidationError as error:
            raise IntegrityError("Round data conflicts with the linked course layout") from error

    async def _lock_round(self, conn, round_id: str, user_id):
        values = [UUID(round_id)]
        where = "id = $1"
        if user_id:
            values.append(UUID(user_id))
            where += " AND user_id = $2"
        return await conn.fetchrow(f"SELECT * FROM users.rounds WHERE {where} FOR UPDATE", *values)

    async def _apply_round_fields(self, conn, row, round_: Round, updates: dict) -> None:
        changes = {ROUND_FIELD_MAP[name]: value for name, value in updates.items() if name in ROUND_FIELD_MAP}
        error = round_.update_fields(**changes)
        if error:
            raise IntegrityError(error)
        if "tee_box_played" in updates and "tee_id" not in updates:
            updates["tee_id"] = (
                await self._resolve_tee_id(conn, row["course_id"], round_.tee_box)
                if row["course_id"] and round_.tee_box
                else None
            )
        for identity in ("tee_id", "user_tee_id"):
            if identity in updates and updates[identity] is not None:
                updates[identity] = UUID(str(updates[identity]))
        await self._validate_references(
            conn,
            row["user_id"],
            row["course_id"],
            updates.get("tee_id", row["tee_id"]),
            updates.get("user_tee_id", row["user_tee_id"]),
        )
        derived = round_to_row(round_, row["user_id"])
        for name in ("total_score", "holes_played", "is_complete"):
            if name in updates and updates[name] != derived[name]:
                raise IntegrityError("Round totals and completeness are derived from hole observations")
        values = [row["id"], *list(updates.values())]
        assignments = ", ".join(f"{name} = ${index}" for index, name in enumerate(updates, 2))
        await conn.execute(f"UPDATE users.rounds SET {assignments} WHERE id = $1", *values)

    async def _write_hole_scores(self, conn, row, round_: Round, by_number: dict, numbers: list) -> None:
        if round_.course:
            expected = round_.course.get_expected_holes()
            if expected and any(number not in expected for number in numbers):
                raise IntegrityError("Hole is outside the linked course layout")
        error = round_.update_field("hole_scores", sorted(by_number.values(), key=lambda score: score.hole_number))
        if error:
            raise IntegrityError(error)
        round_to_row(round_, row["user_id"])
        hole_ids = await self._load_hole_id_map(conn, row["course_id"]) if row["course_id"] else {}
        await conn.executemany(
            """INSERT INTO users.hole_scores
               (round_id,hole_id,hole_number,strokes,net_score,putts,shots_to_green,
                fairway_hit,green_in_regulation,par_played,handicap_played,played)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
               ON CONFLICT (round_id,hole_number) DO UPDATE SET
                   hole_id=EXCLUDED.hole_id, strokes=EXCLUDED.strokes, net_score=EXCLUDED.net_score,
                   putts=EXCLUDED.putts, shots_to_green=EXCLUDED.shots_to_green,
                   fairway_hit=EXCLUDED.fairway_hit, green_in_regulation=EXCLUDED.green_in_regulation,
                   par_played=EXCLUDED.par_played, handicap_played=EXCLUDED.handicap_played,
                   played=EXCLUDED.played""",
            [hole_score_to_row(by_number[number], row["id"], hole_ids.get(number)) for number in numbers],
        )

    async def edit_round(
        self, round_id: str, *, user_id=None, hole_changes: dict, fields: dict
    ) -> Optional[Round]:
        updates = {name: value for name, value in fields.items() if name in ROUND_FIELDS}
        try:
            async with self._pool.acquire() as conn, conn.transaction():
                row = await self._lock_round(conn, round_id, user_id)
                if not row:
                    return None
                round_ = await self._assemble_round(conn, row)
                if hole_changes:
                    by_number = {score.hole_number: score for score in round_.hole_scores}
                    for number, change in hole_changes.items():
                        stored = by_number.get(number)
                        payload = {**change, "hole_number": number}
                        try:
                            by_number[number] = stored.with_edits(**payload) if stored is not None else HoleScore(**payload)
                        except ValueError as error:
                            raise IntegrityError(str(error)) from None
                    await self._write_hole_scores(conn, row, round_, by_number, sorted(hole_changes))
                if updates:
                    await self._apply_round_fields(conn, row, round_, updates)
                await self._persist_derived_state(conn, row["id"], round_, row["user_id"])
                fresh = await conn.fetchrow("SELECT * FROM users.rounds WHERE id = $1", row["id"])
                return await self._assemble_round(conn, fresh)
        except asyncpg.UniqueViolationError as error:
            raise DuplicateError("Conflicting round or hole identity") from error
        except asyncpg.IntegrityConstraintViolationError as error:
            raise IntegrityError("Invalid round edit or reference") from error

    async def _persist_derived_state(self, conn, round_id: UUID, round_: Round, user_id: UUID) -> None:
        data = round_to_row(round_, user_id)
        await conn.execute(
            """UPDATE users.rounds SET total_score=$2, holes_played=$3, is_complete=$4,
                   supplied_total_putts=$5, supplied_total_gir=$6 WHERE id=$1""",
            round_id,
            data["total_score"],
            data["holes_played"],
            data["is_complete"],
            data["supplied_total_putts"],
            data["supplied_total_gir"],
        )

    async def link_course_to_round(
        self, round_id: str, course_id: str, *, user_id=None, connection=None
    ) -> Optional[Round]:
        try:
            async with write_transaction(self._pool, connection) as conn:
                row = await self._lock_round(conn, round_id, user_id)
                if not row:
                    return None
                await self._validate_references(conn, row["user_id"], UUID(course_id), None, None)
                course = await self._course_repo.get_course(course_id, connection=conn)
                round_ = await self._assemble_round(conn, row)
                custom = round_.user_tee
                if custom and custom.course_id is not None and custom.course_id != course_id:
                    custom = None
                scores = []
                for score in round_.hole_scores:
                    hole = course.get_hole(score.hole_number)
                    data = score.model_dump()
                    if hole:
                        if data["par_played"] is None:
                            data["par_played"] = hole.par
                        if data["handicap_played"] is None:
                            data["handicap_played"] = hole.handicap
                    scores.append(HoleScore(**data))
                error = round_.update_fields(
                    course=course, user_tee=custom, course_name_played=None, hole_scores=scores
                )
                if error:
                    raise IntegrityError(error)
                round_to_row(round_, row["user_id"])
                tee_id = await self._resolve_tee_id(conn, UUID(course_id), round_.tee_box) if round_.tee_box else None
                user_tee_id = row["user_tee_id"] if custom is not None else None
                await self._validate_references(conn, row["user_id"], UUID(course_id), tee_id, user_tee_id)
                await conn.execute(
                    """UPDATE users.rounds SET course_id=$2, tee_id=$3, user_tee_id=$4, course_name_played=NULL
                       WHERE id=$1""",
                    row["id"],
                    UUID(course_id),
                    tee_id,
                    user_tee_id,
                )
                hole_ids = await self._load_hole_id_map(conn, UUID(course_id))
                await conn.executemany(
                    """UPDATE users.hole_scores SET hole_id=$3, par_played=$4, handicap_played=$5
                       WHERE round_id=$1 AND hole_number=$2""",
                    [
                        (row["id"], s.hole_number, hole_ids.get(s.hole_number), s.par_played, s.handicap_played)
                        for s in scores
                    ],
                )
                await self._persist_derived_state(conn, row["id"], round_, row["user_id"])
                return round_
        except asyncpg.IntegrityConstraintViolationError as error:
            raise IntegrityError("Invalid course relink or reference") from error

    async def delete_round(self, round_id: str, *, user_id: Optional[str] = None) -> bool:
        async with self._pool.acquire() as conn:
            if user_id:
                result = await conn.execute(
                    "DELETE FROM users.rounds WHERE id = $1 AND user_id = $2",
                    UUID(round_id),
                    UUID(user_id),
                )
            else:
                result = await conn.execute("DELETE FROM users.rounds WHERE id = $1", UUID(round_id))
            return result == "DELETE 1"
