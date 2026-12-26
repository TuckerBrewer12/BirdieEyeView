from typing import List, Optional
from uuid import UUID

from models.course import CourseSummary

_SUMMARY_COLUMNS = """c.id, c.name, c.external_course_id, c.location,
       (SELECT CASE WHEN COUNT(h.par)=0 THEN c.par
                    WHEN COUNT(*)=COALESCE(c.total_holes,18) AND COUNT(h.par)=COUNT(*) THEN SUM(h.par)
               END FROM courses.holes h WHERE h.course_id=c.id) AS par,
       COALESCE(c.total_holes, (SELECT COUNT(*) FROM courses.holes h WHERE h.course_id = c.id)) AS hole_count,
       (SELECT COUNT(*) FROM courses.tees t WHERE t.course_id = c.id) AS tee_count,
       ARRAY(
           SELECT t.color FROM courses.tees t
           WHERE t.course_id = c.id
           ORDER BY (SELECT COALESCE(SUM(y.yardage), 0) FROM courses.tee_yardages y
                     WHERE y.tee_id = t.id) DESC, lower(t.color)
       ) AS tee_colors"""


async def search_course_summaries(conn, query: str, user_id: Optional[UUID]) -> List[CourseSummary]:
    rows = await conn.fetch(
        f"""SELECT {_SUMMARY_COLUMNS}
           FROM (
               SELECT * FROM courses.courses
               WHERE (name ILIKE $1 ESCAPE '\\' OR location ILIKE $1 ESCAPE '\\')
                 AND (user_id IS NULL OR user_id = $2)
               ORDER BY (user_id IS NULL), name, id LIMIT 20
           ) c
           ORDER BY (c.user_id IS NULL), c.name, c.id""",
        _like_pattern(query),
        user_id,
    )
    return [_summary_from_row(r) for r in rows]


async def list_course_summaries(conn, limit: int, offset: int, user_id: Optional[UUID]) -> List[CourseSummary]:
    rows = await conn.fetch(
        f"""SELECT {_SUMMARY_COLUMNS}
           FROM (
               SELECT courses.*, played.course_id IS NOT NULL AS played, played.last_played
               FROM courses.courses
               LEFT JOIN (
                   SELECT r.course_id, MAX(r.round_date) AS last_played
                   FROM users.rounds r WHERE r.user_id = $3 GROUP BY r.course_id
               ) played ON played.course_id = courses.id
               WHERE courses.user_id IS NULL OR courses.user_id = $3
           ) c
           ORDER BY (NOT c.played AND c.user_id IS NULL), (NOT c.played),
                    c.last_played DESC NULLS LAST, c.name, c.id
           LIMIT $1 OFFSET $2""",
        limit,
        offset,
        user_id,
    )
    return [_summary_from_row(r) for r in rows]


def _like_pattern(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _summary_from_row(row) -> CourseSummary:
    return CourseSummary(
        id=str(row["id"]),
        name=row["name"],
        external_course_id=row["external_course_id"],
        location=row["location"],
        par=row["par"],
        hole_count=row["hole_count"],
        tee_count=row["tee_count"],
        tee_colors=list(row["tee_colors"] or []),
    )
