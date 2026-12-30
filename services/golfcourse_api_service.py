import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from config import env_str

_GOLF_STOP_WORDS = re.compile(r"\b(golf|course|club|country|links|gc|cc)\b")
_EXTERNAL_ID_KEYS = (
    "id", "course_id", "courseId", "golf_course_id", "facility_id", "club_id", "uuid", "external_course_id",
)


def _normalize_course_name(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()
    base = _GOLF_STOP_WORDS.sub(" ", base)
    return " ".join(base.split())


class CourseProviderUnavailable(RuntimeError):
    ...


class CourseProviderNotFound(LookupError):
    ...


@dataclass(frozen=True)
class ProviderTee:
    group: str
    name: Optional[str]
    pars: Dict[int, int]
    yardages: Dict[int, int]
    course_rating: Optional[float] = None
    slope_rating: Optional[int] = None


def _provider_int(value: Any) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _provider_number(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _display_name(club_name: Optional[str], course_name: Optional[str]) -> Optional[str]:
    club = (club_name or "").strip()
    course = (course_name or "").strip()
    if not club or not course:
        return club or course or None
    if course.casefold() in club.casefold():
        return club
    if club.casefold() in course.casefold():
        return course
    return f"{club} {course}"


class GolfCourseAPIService:
    def __init__(self, *, api_key: Optional[str] = None) -> None:
        self._api_key = api_key or env_str("GOLFCOURSE_API_KEY") or env_str("golfcourse_api_key")

    def _client(self) -> httpx.AsyncClient:
        if not self._api_key:
            raise CourseProviderUnavailable("GOLFCOURSE_API_KEY environment variable is not set")
        return httpx.AsyncClient(
            base_url=(env_str("GOLFCOURSE_API_BASE_URL") or "https://api.golfcourseapi.com").rstrip("/"),
            headers={"Authorization": f"Key {self._api_key}"},
            timeout=8.0,
        )

    async def search_external_courses(self, query: str, *, limit: int = 10) -> List[Dict[str, Any]]:
        q = self._normalize_search_query(query)
        if len(q) < 2:
            return []
        path = "/" + (env_str("GOLFCOURSE_API_SEARCH_PATH") or "/v1/search").removeprefix("/")
        async with self._client() as client:
            try:
                resp = await client.get(path, params={"search_query": q, "limit": limit})
                resp.raise_for_status()
                return self._normalize_items(self._extract_items(resp.json()), limit=limit)
            except Exception as exc:
                raise CourseProviderUnavailable(f"GolfCourseAPI search failed: {exc}") from exc

    async def get_course_details(self, external_course_id: str) -> List[ProviderTee]:
        async with self._client() as client:
            path = f"/v1/courses/{quote(str(external_course_id), safe='')}"
            try:
                resp = await client.get(path)
                resp.raise_for_status()
                payload = resp.json()
            except Exception as exc:
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404:
                    raise CourseProviderNotFound(external_course_id) from exc
                raise CourseProviderUnavailable(f"GolfCourseAPI course lookup failed: {exc}") from exc
        tees = self._parse_course_tees(payload)
        if not tees:
            raise CourseProviderUnavailable("GolfCourseAPI course has no per-hole tee data")
        return tees

    @staticmethod
    def _parse_course_tees(payload: Any) -> List[ProviderTee]:
        course = payload.get("course", payload) if isinstance(payload, dict) else None
        groups = course.get("tees") if isinstance(course, dict) else None
        if not isinstance(groups, dict):
            return []
        out: List[ProviderTee] = []
        for group, tees in groups.items():
            if not isinstance(tees, list):
                continue
            for tee in tees:
                holes = tee.get("holes") if isinstance(tee, dict) else None
                if not isinstance(holes, list) or not holes:
                    continue
                pars: Dict[int, int] = {}
                yardages: Dict[int, int] = {}
                for number, hole in enumerate(holes, start=1):
                    if not isinstance(hole, dict):
                        continue
                    if (par := _provider_int(hole.get("par"))) is not None:
                        pars[number] = par
                    if (yards := _provider_int(hole.get("yardage"))) is not None:
                        yardages[number] = yards
                name = tee.get("tee_name")
                out.append(ProviderTee(
                    str(group),
                    name if isinstance(name, str) else None,
                    pars,
                    yardages,
                    course_rating=_provider_number(tee.get("course_rating")),
                    slope_rating=_provider_int(tee.get("slope_rating")),
                ))
        return out

    def _normalize_search_query(self, query: str) -> str:
        cleaned = _normalize_course_name(query)
        return cleaned or " ".join((query or "").strip().split())

    def _extract_items(self, payload: Any) -> List[Dict[str, Any]]:
        if isinstance(payload, list):
            return [x for x in payload if isinstance(x, dict)]
        if not isinstance(payload, dict):
            return []

        for key in ("courses", "data", "results", "items"):
            value = payload.get(key)
            if isinstance(value, list):
                return [x for x in value if isinstance(x, dict)]
            if isinstance(value, dict):
                nested = value.get("courses") or value.get("items") or value.get("results")
                if isinstance(nested, list):
                    return [x for x in nested if isinstance(x, dict)]
        return []

    def _normalize_items(self, items: List[Dict[str, Any]], *, limit: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for row in items[:max(1, limit)]:
            external_id = self._extract_external_id(row)
            location = row.get("location") if isinstance(row.get("location"), dict) else {}
            out.append({
                "external_course_id": str(external_id) if external_id is not None else None,
                "name": row.get("name") or _display_name(row.get("club_name"), row.get("course_name")),
                "city": row.get("city") or location.get("city"),
                "state": row.get("state") or location.get("state"),
            })
        return out

    def _extract_external_id(self, row: Dict[str, Any]) -> Optional[Any]:
        for source in (row, row.get("course"), row.get("facility"), row.get("club"), row.get("data")):
            if not isinstance(source, dict):
                continue
            for key in _EXTERNAL_ID_KEYS:
                if source.get(key) not in (None, ""):
                    return source[key]
        return None
