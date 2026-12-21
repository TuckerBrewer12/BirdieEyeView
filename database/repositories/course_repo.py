import asyncpg
from typing import Dict, List, Optional
from uuid import UUID

from models import Course, Hole, Tee
from models.course import CourseSummary
from models.hole import HOLES_PER_NINE
from database.connection import write_transaction
from database.converters import course_from_rows, course_to_row, tee_yardages_to_rows, tee_to_row, tee_ratings_to_rows
from database.exceptions import DuplicateError, DuplicateProviderIdError, IntegrityError, NotFoundError
from database.repositories import course_summaries
from database.repositories.course_gaps import fill_hole_gaps, fill_tee_gaps

_PROVIDER_ID_INDEXES = {"idx_courses_external_master", "idx_courses_external_owner"}


def _duplicate_error(error: asyncpg.UniqueViolationError, message: str) -> DuplicateError:
    if error.constraint_name in _PROVIDER_ID_INDEXES:
        return DuplicateProviderIdError("Course provider ID already in use")
    return DuplicateError(message)


async def _release_handicaps_before_reordering(conn, course_id: UUID, hole_numbers: List[int]) -> None:
    await conn.execute(
        "UPDATE courses.holes SET handicap=NULL WHERE course_id=$1 AND hole_number = ANY($2::int[])",
        course_id,
        hole_numbers,
    )


_CHILDREN = """
    ARRAY(SELECT h FROM courses.holes h WHERE h.course_id = c.id ORDER BY h.hole_number) AS hole_rows,
    ARRAY(SELECT t FROM courses.tees t WHERE t.course_id = c.id) AS tee_rows,
    ARRAY(
        SELECT y FROM courses.tee_yardages y JOIN courses.tees t ON t.id = y.tee_id
        WHERE t.course_id = c.id ORDER BY y.hole_number
    ) AS yardage_rows,
    ARRAY(
        SELECT r FROM courses.tee_ratings r JOIN courses.tees t ON t.id = r.tee_id
        WHERE t.course_id = c.id
    ) AS rating_rows"""
_CHILDREN_OF_ID = "SELECT" + _CHILDREN + " FROM (SELECT $1::uuid AS id) c"
_COURSE_WITH_CHILDREN = "SELECT c.*," + _CHILDREN + " FROM courses.courses c WHERE c.id = $1"


def _by_tee(rows) -> Dict[UUID, list]:
    grouped: Dict[UUID, list] = {}
    for row in rows:
        grouped.setdefault(row["tee_id"], []).append(row)
    return grouped


def _course(course_row, children) -> Course:
    return course_from_rows(
        course_row,
        children["hole_rows"],
        children["tee_rows"],
        _by_tee(children["yardage_rows"]),
        _by_tee(children["rating_rows"]),
    )


class CourseRepositoryDB:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def _assemble(self, conn, course_row) -> Course:
        children = await conn.fetchrow(_CHILDREN_OF_ID, course_row["id"])
        return _course(course_row, children)

    async def _write_tee(self, conn, course_id: UUID, tee: Tee) -> None:
        parent = await conn.fetchrow("SELECT id FROM courses.courses WHERE id=$1 FOR NO KEY UPDATE", course_id)
        if not parent:
            raise NotFoundError("Course not found")
        row = await conn.fetchrow(
            """INSERT INTO courses.tees
               (course_id, color, slope_rating, course_rating, yardage_holes, rating_holes, total_yardage)
               VALUES ($1,$2,$3,$4,$5,$6,$7)
               ON CONFLICT (course_id, LOWER(color)) DO UPDATE SET
                   slope_rating = EXCLUDED.slope_rating, course_rating = EXCLUDED.course_rating,
                   yardage_holes = EXCLUDED.yardage_holes, rating_holes = EXCLUDED.rating_holes,
                   total_yardage = EXCLUDED.total_yardage
               RETURNING id""",
            *tee_to_row(tee, course_id),
        )
        tee_id = row["id"]
        await conn.execute("DELETE FROM courses.tee_yardages WHERE tee_id = $1", tee_id)
        yardages = tee_yardages_to_rows(tee, tee_id)
        if yardages:
            await conn.executemany(
                "INSERT INTO courses.tee_yardages (tee_id,hole_number,yardage) VALUES ($1,$2,$3)",
                yardages,
            )
        await conn.execute("DELETE FROM courses.tee_ratings WHERE tee_id = $1", tee_id)
        ratings = tee_ratings_to_rows(tee, tee_id)
        if ratings:
            await conn.executemany(
                """INSERT INTO courses.tee_ratings (tee_id,hole_numbers,course_rating,slope_rating)
                   VALUES ($1,$2,$3,$4)""",
                ratings,
            )

    async def get_course(self, course_id: str, *, connection=None) -> Optional[Course]:
        if connection is not None:
            return await self._get_course_on_connection(connection, course_id)
        async with self._pool.acquire() as conn:
            return await self._get_course_on_connection(conn, course_id)

    async def _get_course_on_connection(self, conn, course_id: str) -> Optional[Course]:
        row = await conn.fetchrow(_COURSE_WITH_CHILDREN, UUID(course_id))
        return _course(row, row) if row else None

    async def find_course_by_name(
        self,
        name: str,
        location: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> Optional[Course]:
        async with self._pool.acquire() as conn:
            uid = UUID(user_id) if user_id else None
            location = location or None
            contains_location = f"%{location}%" if location else None
            row = (
                await conn.fetchrow(
                    """SELECT * FROM courses.courses c
                       WHERE LOWER(c.name) = LOWER($1)
                         AND ($2::text IS NULL OR LOWER(c.location) = LOWER($2))
                         AND (c.user_id IS NULL OR c.user_id = $3)""",
                    name,
                    location,
                    uid,
                )
                or await conn.fetchrow(
                    """SELECT * FROM courses.courses c
                       WHERE c.name ILIKE $1
                         AND ($2::text IS NULL OR c.location ILIKE $2)
                         AND (c.user_id IS NULL OR c.user_id = $3)
                       LIMIT 1""",
                    f"%{name}%",
                    contains_location,
                    uid,
                )
                or await conn.fetchrow(
                    """SELECT *, similarity(name, $1) AS sim
                       FROM courses.courses
                       WHERE similarity(name, $1) > 0.4
                         AND (user_id IS NULL OR user_id = $2)
                         AND ($3::text IS NULL OR location ILIKE $3)
                       ORDER BY sim DESC LIMIT 1""",
                    name,
                    uid,
                    contains_location,
                )
            )
            return await self._assemble(conn, row) if row else None

    async def find_course_by_external_id(
        self,
        external_course_id: str,
        *,
        user_id: Optional[str] = None,
        connection=None,
    ) -> Optional[Course]:
        if connection is not None:
            return await self._find_course_by_external_id_on(connection, external_course_id, user_id)
        async with self._pool.acquire() as conn:
            return await self._find_course_by_external_id_on(conn, external_course_id, user_id)

    async def _find_course_by_external_id_on(
        self, conn, external_course_id: str, user_id: Optional[str]
    ) -> Optional[Course]:
        if user_id:
            row = await conn.fetchrow(
                """SELECT * FROM courses.courses
                   WHERE external_course_id = $1
                     AND (user_id IS NULL OR user_id = $2)
                   ORDER BY user_id NULLS FIRST
                   LIMIT 1""",
                external_course_id,
                UUID(user_id),
            )
        else:
            row = await conn.fetchrow(
                """SELECT * FROM courses.courses
                   WHERE external_course_id = $1
                     AND user_id IS NULL
                   LIMIT 1""",
                external_course_id,
            )
        if not row:
            return None
        return await self._assemble(conn, row)

    async def find_owned_course_by_exact_name(
        self, name: str, user_id: str, *, connection=None
    ) -> Optional[Course]:
        async def lookup(conn) -> Optional[Course]:
            row = await conn.fetchrow(
                """SELECT * FROM courses.courses
                   WHERE LOWER(name) = LOWER($1) AND user_id = $2
                   ORDER BY created_at, id LIMIT 1""",
                name,
                UUID(user_id),
            )
            return await self._assemble(conn, row) if row else None

        if connection is not None:
            return await lookup(connection)
        async with self._pool.acquire() as conn:
            return await lookup(conn)

    async def fill_course_gaps(
        self,
        course_id: str,
        holes: List[Hole],
        tee_color: Optional[str] = None,
        slope_rating: Optional[float] = None,
        course_rating: Optional[float] = None,
        yardages: Optional[dict] = None,
        *,
        rating_holes: Optional[tuple] = None,
        connection=None,
    ) -> None:
        cid = UUID(course_id)
        normalized_yardages = Tee(
            slope_rating=slope_rating,
            course_rating=course_rating,
            hole_yardages={key: value for key, value in (yardages or {}).items() if value is not None},
        ).hole_yardages
        async with write_transaction(self._pool, connection) as conn:
            parent = await conn.fetchrow(
                "SELECT id,total_holes FROM courses.courses WHERE id=$1 FOR NO KEY UPDATE", cid
            )
            if not parent:
                raise NotFoundError("Course not found")
            await fill_hole_gaps(conn, cid, parent["total_holes"], holes)
            if tee_color:
                await fill_tee_gaps(
                    conn,
                    cid,
                    parent["total_holes"],
                    tee_color,
                    slope_rating,
                    course_rating,
                    normalized_yardages,
                    rating_holes,
                )

    async def create_course(self, course: Course, *, user_id: Optional[str] = None, connection=None) -> Course:
        try:
            colors = [tee.color.casefold() for tee in course.tees if tee.color is not None]
            if len(colors) != len(set(colors)):
                raise DuplicateError("Course tee names must be unique case-insensitively")
            if course.total_holes == HOLES_PER_NINE and any(hole.number and hole.number > HOLES_PER_NINE for hole in course.holes):
                raise IntegrityError("Hole is outside the declared course layout")
            uid = UUID(user_id) if user_id else None
            async with write_transaction(self._pool, connection) as conn:
                row_data = course_to_row(course, user_id=uid)
                course_row = await conn.fetchrow(
                    """INSERT INTO courses.courses (name, external_course_id, location, par, total_holes, user_id)
                       VALUES ($1, $2, $3, $4, $5, $6) RETURNING *""",
                    row_data["name"],
                    row_data["external_course_id"],
                    row_data["location"],
                    row_data["par"],
                    row_data["total_holes"],
                    row_data["user_id"],
                )
                course_id = course_row["id"]

                if course.holes:
                    await conn.executemany(
                        """INSERT INTO courses.holes
                           (course_id, hole_number, par, handicap)
                           VALUES ($1, $2, $3, $4)""",
                        [(course_id, h.number, h.par, h.handicap) for h in course.holes],
                    )

                for tee in course.tees:
                    await self._write_tee(conn, course_id, tee)

                return await self._assemble(conn, course_row)
        except asyncpg.UniqueViolationError as e:
            raise _duplicate_error(e, f"Course already exists: {e}") from e
        except asyncpg.IntegrityConstraintViolationError as e:
            raise IntegrityError(str(e)) from e

    async def clone_course(self, course_id: str, user_id: str) -> Course:
        UUID(user_id)
        async with self._pool.acquire() as conn:
            source_row = await conn.fetchrow("SELECT * FROM courses.courses WHERE id = $1", UUID(course_id))
            if not source_row:
                raise NotFoundError(f"Course {course_id} not found")

            if source_row["user_id"] is not None and str(source_row["user_id"]) != user_id:
                raise NotFoundError("Course not found")
            source = await self._assemble(conn, source_row)

        source.id = None
        try:
            return await self.create_course(source, user_id=user_id)
        except DuplicateError:
            existing = await self._find_owned_copy(source, user_id)
            if existing is None:
                raise
            return existing

    async def _find_owned_copy(self, source: Course, user_id: str) -> Optional[Course]:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT * FROM courses.courses
                   WHERE user_id = $1
                     AND ((external_course_id IS NOT NULL AND external_course_id = $2)
                          OR (LOWER(name) = LOWER($3) AND COALESCE(LOWER(location), '') = COALESCE(LOWER($4::text), '')))
                   ORDER BY (external_course_id IS NOT DISTINCT FROM $2) DESC, id
                   LIMIT 1""",
                UUID(user_id),
                source.external_course_id,
                source.name,
                source.location,
            )
            return await self._assemble(conn, row) if row else None

    async def update_course(self, course_id: str, *, user_id: Optional[str] = None, **fields) -> Optional[Course]:
        allowed = {"name", "external_course_id", "location", "par", "total_holes"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            course = await self.get_course(course_id)
            return course if course and (not user_id or course.user_id == user_id) else None

        try:
            async with self._pool.acquire() as conn, conn.transaction():
                params = [UUID(course_id)]
                scope = "id = $1"
                if user_id:
                    params.append(UUID(user_id))
                    scope += " AND user_id = $2"
                parent = await conn.fetchrow(
                    f"SELECT id FROM courses.courses WHERE {scope} FOR NO KEY UPDATE",
                    *params,
                )
                if parent is None:
                    return None
                if updates.get("total_holes") == 9:
                    outside_layout = await conn.fetchval(
                        "SELECT EXISTS(SELECT 1 FROM courses.holes WHERE course_id=$1 AND hole_number>9)",
                        UUID(course_id),
                    )
                    if outside_layout:
                        raise IntegrityError("Existing holes are outside the requested course layout")

                set_clause = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(updates))
                values = [UUID(course_id), *list(updates.values())]
                where = "id = $1"
                if user_id:
                    values.append(UUID(user_id))
                    where += f" AND user_id = ${len(values)}"
                row = await conn.fetchrow(
                    f"UPDATE courses.courses SET {set_clause} WHERE {where} RETURNING *",
                    *values,
                )
                return await self._assemble(conn, row)
        except asyncpg.UniqueViolationError as error:
            raise _duplicate_error(error, "Conflicting course identity") from error
        except asyncpg.IntegrityConstraintViolationError as error:
            raise IntegrityError("Invalid course metadata or reference") from error

    async def apply_verified_scan(
        self,
        course_id: str,
        holes: List[Hole],
        tees: List[Tee],
        *,
        total_holes: Optional[int] = None,
        connection=None,
    ) -> None:
        cid = UUID(course_id)
        numbers = [hole.number for hole in holes if hole.number is not None]
        try:
            async with write_transaction(self._pool, connection) as conn:
                parent = await conn.fetchrow(
                    "SELECT total_holes FROM courses.courses WHERE id=$1 FOR NO KEY UPDATE", cid
                )
                if parent is None:
                    raise NotFoundError("Course not found")
                layout = parent["total_holes"] or total_holes
                if layout == 9 and any(number > 9 for number in numbers):
                    raise IntegrityError("Hole is outside the declared course layout")
                if parent["total_holes"] is None and total_holes is not None:
                    await conn.execute("UPDATE courses.courses SET total_holes=$2 WHERE id=$1", cid, total_holes)
                await _release_handicaps_before_reordering(conn, cid, numbers)
                for hole in holes:
                    if hole.number is None:
                        continue
                    await conn.execute(
                        """INSERT INTO courses.holes (course_id, hole_number, par, handicap)
                           VALUES ($1, $2, $3, $4)
                           ON CONFLICT (course_id, hole_number)
                           DO UPDATE SET par = EXCLUDED.par, handicap = EXCLUDED.handicap""",
                        cid,
                        hole.number,
                        hole.par,
                        hole.handicap,
                    )
                await conn.execute("UPDATE courses.courses SET par=NULL WHERE id=$1", cid)
                for tee in tees:
                    await self._write_tee(conn, cid, tee)
        except asyncpg.UniqueViolationError as error:
            raise DuplicateError("Conflicting course hole or tee identity") from error
        except asyncpg.IntegrityConstraintViolationError as error:
            raise IntegrityError("Invalid verified course data") from error

    async def search_course_summaries(
        self, query: str, *, user_id: Optional[str] = None
    ) -> List[CourseSummary]:
        uid = UUID(user_id) if user_id else None
        async with self._pool.acquire() as conn:
            return await course_summaries.search_course_summaries(conn, query, uid)

    async def list_course_summaries(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        user_id: Optional[str] = None,
    ) -> List[CourseSummary]:
        uid = UUID(user_id) if user_id else None
        async with self._pool.acquire() as conn:
            return await course_summaries.list_course_summaries(conn, limit, offset, uid)
