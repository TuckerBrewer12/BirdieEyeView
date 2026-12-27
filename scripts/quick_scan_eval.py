from __future__ import annotations

import argparse
import asyncio
import json
import logging
import mimetypes
import os
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Awaitable, Callable, Iterable, Mapping, Optional

from dotenv import load_dotenv
from fastapi import UploadFile
from PIL import Image, ImageOps
from starlette.datastructures import Headers


ROOT_DIR = Path(__file__).resolve().parents[1]
SCORECARD_DIR = ROOT_DIR / "tests" / "test_scorecards"
DEFAULT_MANIFEST_PATH = SCORECARD_DIR / "quick_eval_cases.json"
SUITE_MANIFEST_PATHS = {
    "quick": DEFAULT_MANIFEST_PATH,
    "large": SCORECARD_DIR / "scan_eval_cases.json",
    "two_photo": SCORECARD_DIR / "two_photo_eval_cases.json",
}
SUPPORTED_FIELDS = frozenset({"strokes", "putts", "shots_to_green"})
SUPPORTED_SCORE_FORMATS = frozenset({"raw_strokes", "to_par"})
ALL_HOLES = frozenset(range(1, 19))
EVAL_UPLOAD_LONG_EDGE = 2000
EVAL_UPLOAD_QUALITY = 80

PrefetchCallable = Callable[..., Awaitable[Any]]
ExtractCallable = Callable[..., Awaitable[Any]]


class EvalConfigurationError(ValueError):
    ...


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    image: str
    player_name: str
    source_score_format: str
    user_context: str
    expected: Mapping[str, Mapping[int, int]]
    known_gap: Optional[str] = None
    second_image: Optional[str] = None

    @property
    def images(self) -> tuple[str, ...]:
        return (self.image, self.second_image) if self.second_image else (self.image,)

    @property
    def card(self) -> str:
        return " + ".join(self.images)

    @property
    def expected_cells(self) -> int:
        return sum(len(holes) for holes in self.expected.values())


@dataclass(frozen=True)
class CellMismatch:
    field_name: str
    hole_number: int
    expected: int
    actual: Any


@dataclass
class CaseResult:
    case: EvalCase
    matched_cells: int
    total_cells: int
    extraction_seconds: float = 0.0
    effective_seconds: float = 0.0
    mismatches: list[CellMismatch] = field(default_factory=list)
    operational_error: Optional[str] = None
    diagnostics: list[str] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        if self.operational_error or self.total_cells == 0:
            return 0.0
        return self.matched_cells / self.total_cells

    def meets(self, percent: int) -> bool:
        return (
            self.operational_error is None
            and self.total_cells > 0
            and self.matched_cells * 100 >= self.total_cells * percent
        )


@dataclass(frozen=True)
class SuiteSummary:
    total: int
    perfect: int
    at_least_90: int
    at_least_80: int
    failed: int


@dataclass
class SuiteRun:
    case_results: list[CaseResult]
    ocr_seconds_by_image: dict[str, float]
    suite_seconds: float
    ocr_diagnostics_by_image: dict[str, list[str]] = field(default_factory=dict)

    @property
    def merge_requested_images(self) -> int:
        return self._images_reporting("table merge requested")

    @property
    def merge_rejected_images(self) -> int:
        return self._images_reporting("table merge rejected", "table merge failed")

    def _images_reporting(self, *outcomes: str) -> int:
        return len({
            result.case.card for result in self.case_results
            if any(outcome in line for line in result.diagnostics for outcome in outcomes)
        })

    @property
    def completed_cases(self) -> int:
        return sum(result.operational_error is None for result in self.case_results)


def _require_string(raw: Mapping[str, Any], key: str, case_label: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise EvalConfigurationError(f"{case_label}: {key} must be a non-empty string")
    return value.strip()


def _require_photo(raw: Mapping[str, Any], key: str, label: str, scorecard_dir: Path) -> str:
    image = _require_string(raw, key, label)
    path = (scorecard_dir / image).resolve()
    if path.parent != scorecard_dir.resolve() or not path.is_file():
        raise EvalConfigurationError(f"{label}: image not found in {scorecard_dir}: {image}")
    return image


def load_cases(
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    *,
    scorecard_dir: Path = SCORECARD_DIR,
) -> list[EvalCase]:
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EvalConfigurationError(f"Manifest not found: {manifest_path}") from exc
    except json.JSONDecodeError as exc:
        raise EvalConfigurationError(f"Manifest is not valid JSON: {exc}") from exc

    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise EvalConfigurationError("Manifest version must be 1")
    raw_cases = payload.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise EvalConfigurationError("Manifest must contain at least one case")

    cases: list[EvalCase] = []
    seen_ids: set[str] = set()

    for index, raw in enumerate(raw_cases, start=1):
        label = f"case #{index}"
        if not isinstance(raw, dict):
            raise EvalConfigurationError(f"{label}: case must be an object")

        case_id = _require_string(raw, "id", label)
        label = case_id
        if case_id in seen_ids:
            raise EvalConfigurationError(f"Duplicate case id: {case_id}")
        seen_ids.add(case_id)

        image = _require_photo(raw, "image", label, scorecard_dir)
        second_image = _require_photo(raw, "second_image", label, scorecard_dir) if "second_image" in raw else None
        if second_image == image:
            raise EvalConfigurationError(f"{label}: second_image must be another photo")

        player_name = _require_string(raw, "player_name", label)
        source_score_format = _require_string(raw, "source_score_format", label)
        if source_score_format not in SUPPORTED_SCORE_FORMATS:
            raise EvalConfigurationError(
                f"{label}: source_score_format must be one of {sorted(SUPPORTED_SCORE_FORMATS)}"
            )
        user_context = _require_string(raw, "user_context", label)
        for optional in ("notes", "known_gap"):
            if optional in raw and (not isinstance(raw[optional], str) or not raw[optional].strip()):
                raise EvalConfigurationError(f"{label}: {optional} must be a non-empty string when present")

        raw_expected = raw.get("expected")
        if not isinstance(raw_expected, dict) or not raw_expected:
            raise EvalConfigurationError(f"{label}: expected must contain at least one field")

        expected: dict[str, dict[int, int]] = {}
        for field_name, raw_holes in raw_expected.items():
            if field_name not in SUPPORTED_FIELDS:
                raise EvalConfigurationError(f"{label}: unsupported expected field: {field_name}")
            if not isinstance(raw_holes, dict):
                raise EvalConfigurationError(f"{label}: {field_name} must map hole numbers to values")

            hole_values: dict[int, int] = {}
            for raw_hole, value in raw_holes.items():
                try:
                    hole_number = int(raw_hole)
                except (TypeError, ValueError) as exc:
                    raise EvalConfigurationError(
                        f"{label}: invalid hole number for {field_name}: {raw_hole!r}"
                    ) from exc
                if isinstance(value, bool) or not isinstance(value, int):
                    raise EvalConfigurationError(
                        f"{label}: {field_name} hole {hole_number} must be an integer"
                    )
                if hole_number in hole_values:
                    raise EvalConfigurationError(
                        f"{label}: duplicate {field_name} hole {hole_number}"
                    )
                hole_values[hole_number] = value

            if set(hole_values) != ALL_HOLES:
                missing = sorted(ALL_HOLES - set(hole_values))
                extra = sorted(set(hole_values) - ALL_HOLES)
                raise EvalConfigurationError(
                    f"{label}: {field_name} must define holes 1-18; missing={missing} extra={extra}"
                )
            expected[field_name] = dict(sorted(hole_values.items()))

        cases.append(
            EvalCase(
                case_id=case_id,
                image=image,
                player_name=player_name,
                source_score_format=source_score_format,
                user_context=user_context,
                expected=expected,
                known_gap=raw.get("known_gap"),
                second_image=second_image,
            )
        )

    return cases


def grade_case(
    case: EvalCase,
    hole_scores: Iterable[Mapping[str, Any]],
    *,
    extraction_seconds: float = 0.0,
    effective_seconds: float = 0.0,
) -> CaseResult:
    actual_by_hole: dict[int, Mapping[str, Any]] = {}
    for row in hole_scores:
        hole_number = row.get("hole_number")
        if isinstance(hole_number, int) and hole_number in ALL_HOLES:
            actual_by_hole[hole_number] = row

    mismatches: list[CellMismatch] = []
    matched = 0
    for field_name, expected_holes in case.expected.items():
        for hole_number, expected in expected_holes.items():
            actual = actual_by_hole.get(hole_number, {}).get(field_name)
            if actual == expected and not isinstance(actual, bool):
                matched += 1
            else:
                mismatches.append(
                    CellMismatch(
                        field_name=field_name,
                        hole_number=hole_number,
                        expected=expected,
                        actual=actual,
                    )
                )

    return CaseResult(
        case=case,
        matched_cells=matched,
        total_cells=case.expected_cells,
        extraction_seconds=extraction_seconds,
        effective_seconds=effective_seconds,
        mismatches=mismatches,
    )


def summarize(results: Iterable[CaseResult]) -> SuiteSummary:
    result_list = list(results)
    at_least_80 = sum(result.meets(80) for result in result_list)
    return SuiteSummary(
        total=len(result_list),
        perfect=sum(result.meets(100) for result in result_list),
        at_least_90=sum(result.meets(90) for result in result_list),
        at_least_80=at_least_80,
        failed=len(result_list) - at_least_80,
    )


def _make_upload(image_name: str, image_bytes: bytes) -> UploadFile:
    content_type = mimetypes.guess_type(image_name)[0] or "application/octet-stream"
    return UploadFile(
        file=BytesIO(image_bytes),
        filename=image_name,
        headers=Headers({"content-type": content_type}),
    )


def prepare_image_for_upload(image_name: str, image_bytes: bytes) -> tuple[str, bytes]:
    content_type = mimetypes.guess_type(image_name)[0] or ""
    if not content_type.startswith("image/") or content_type == "image/gif":
        return image_name, image_bytes

    try:
        with Image.open(BytesIO(image_bytes)) as opened:
            image = ImageOps.exif_transpose(opened)
            if image.mode != "RGB":
                image = image.convert("RGB")

            long_edge = max(image.size)
            if long_edge > EVAL_UPLOAD_LONG_EDGE:
                scale = EVAL_UPLOAD_LONG_EDGE / float(long_edge)
                image = image.resize(
                    (
                        max(1, round(image.width * scale)),
                        max(1, round(image.height * scale)),
                    ),
                    Image.Resampling.LANCZOS,
                )

            output = BytesIO()
            image.save(
                output,
                format="JPEG",
                quality=EVAL_UPLOAD_QUALITY,
                optimize=True,
                progressive=True,
                exif=b"",
                icc_profile=None,
            )
    except Exception:  # noqa: BLE001 - production endpoints report invalid inputs
        return image_name, image_bytes

    return f"{Path(image_name).stem}.jpg", output.getvalue()


class _DiagnosticsCapture(logging.Handler):
    LOGGERS = ("api.routers.scan", "services.gemini_table_merger")

    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if not record.name.startswith(self.LOGGERS):
            return
        message = record.getMessage()
        if "Scan diagnostics" in message:
            _stage, _, body = message.partition("): ")
            self.lines.extend(part.strip() for part in body.split(" | ") if part.strip() and part.strip() != "none")
        elif "table merge" in message:
            self.lines.append(message)

    def take(self) -> list[str]:
        lines, self.lines = self.lines, []
        return lines


def _as_json(response: Any) -> Any:
    return response.model_dump(mode="json") if hasattr(response, "model_dump") else response


def _error_text(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)
    if isinstance(detail, str) and detail:
        return f"{type(exc).__name__}: {detail}"
    return f"{type(exc).__name__}: {exc}"


async def run_suite(
    cases: Iterable[EvalCase],
    *,
    scorecard_dir: Path = SCORECARD_DIR,
    prefetch: Optional[PrefetchCallable] = None,
    extract: Optional[ExtractCallable] = None,
    clock: Callable[[], float] = time.perf_counter,
) -> SuiteRun:
    if prefetch is None or extract is None:
        from api.request_models import ScanExtractRequest, ScanOcrRequest
        from api.routers.scan import extract_scan, prefetch_ocr

        async def route_prefetch(upload: UploadFile) -> Any:
            return await prefetch_ocr(ScanOcrRequest(file=upload))

        async def route_extract(upload: UploadFile, *, db: Any, current_user: Any, **fields: Any) -> Any:
            return await extract_scan(ScanExtractRequest(file=upload, **fields), db=db, current_user=current_user)

        prefetch = prefetch or route_prefetch
        extract = extract or route_extract

    grouped: dict[str, list[EvalCase]] = defaultdict(list)
    for case in cases:
        grouped[case.card].append(case)
    if not grouped:
        raise EvalConfigurationError("No runnable cases")

    suite_start = clock()
    results: list[CaseResult] = []
    ocr_seconds_by_image: dict[str, float] = {}
    ocr_diagnostics_by_image: dict[str, list[str]] = {}
    capture = _DiagnosticsCapture()
    root = logging.getLogger()
    root.addHandler(capture)
    previous_levels = {name: logging.getLogger(name).level for name in capture.LOGGERS}
    for name in capture.LOGGERS:
        if not logging.getLogger(name).isEnabledFor(logging.INFO):
            logging.getLogger(name).setLevel(logging.INFO)

    try:
        return await _run_grouped(
            grouped, scorecard_dir, prefetch, extract, clock, suite_start,
            results, ocr_seconds_by_image, ocr_diagnostics_by_image, capture,
        )
    finally:
        root.removeHandler(capture)
        for name, level in previous_levels.items():
            logging.getLogger(name).setLevel(level)


@dataclass(frozen=True)
class PhotoRead:
    name: str
    content: bytes
    text: str


async def _read_photo(image_name: str, scorecard_dir: Path, prefetch: PrefetchCallable) -> PhotoRead:
    name, content = prepare_image_for_upload(image_name, (scorecard_dir / image_name).read_bytes())
    upload = _make_upload(name, content)
    try:
        response = _as_json(await prefetch(upload))
    finally:
        await upload.close()
    if not isinstance(response, Mapping):
        raise RuntimeError("OCR prefetch returned an invalid response")
    text = response.get("ocr_text")
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("OCR prefetch returned empty text")
    return PhotoRead(name, content, text)


def _second_photo_fields(photos: list[PhotoRead]) -> dict[str, Any]:
    if len(photos) == 1:
        return {"current_user": None}
    return {"second_ocr_text": photos[1].text, "current_user": SimpleNamespace(id=None)}


async def _run_grouped(
    grouped: dict[str, list[EvalCase]],
    scorecard_dir: Path,
    prefetch: PrefetchCallable,
    extract: ExtractCallable,
    clock: Callable[[], float],
    suite_start: float,
    results: list[CaseResult],
    ocr_seconds_by_image: dict[str, float],
    ocr_diagnostics_by_image: dict[str, list[str]],
    capture: _DiagnosticsCapture,
) -> SuiteRun:
    for card, card_cases in grouped.items():
        photos: list[PhotoRead] = []
        ocr_start = clock()
        capture.take()
        try:
            for image_name in card_cases[0].images:
                photos.append(await _read_photo(image_name, scorecard_dir, prefetch))
        except Exception as exc:  # noqa: BLE001 - provider failures belong in the report
            unread = card_cases[0].images[len(photos)]
            error = f"{unread}: {_error_text(exc)}" if len(card_cases[0].images) > 1 else _error_text(exc)
            for case in card_cases:
                results.append(
                    CaseResult(
                        case=case,
                        matched_cells=0,
                        total_cells=case.expected_cells,
                        effective_seconds=clock() - ocr_start,
                        operational_error=f"OCR failed: {error}",
                    )
                )
            continue
        finally:
            ocr_seconds = clock() - ocr_start
            ocr_seconds_by_image[card] = ocr_seconds
            ocr_diagnostics_by_image[card] = capture.take()

        for case in card_cases:
            extract_upload = _make_upload(photos[0].name, photos[0].content)
            extract_start = clock()
            capture.take()
            try:
                response = _as_json(await extract(
                    extract_upload,
                    user_context=case.user_context,
                    course_id=None,
                    ocr_text=photos[0].text,
                    db=SimpleNamespace(),
                    **_second_photo_fields(photos),
                ))
                extraction_seconds = clock() - extract_start
                round_payload = response.get("round") if isinstance(response, Mapping) else getattr(response, "round", None)
                if not isinstance(round_payload, Mapping):
                    raise RuntimeError("Extraction returned an invalid round payload")
                hole_scores = round_payload.get("hole_scores")
                if not isinstance(hole_scores, list):
                    raise RuntimeError("Extraction returned invalid hole scores")
                graded = grade_case(
                    case,
                    hole_scores,
                    extraction_seconds=extraction_seconds,
                    effective_seconds=ocr_seconds + extraction_seconds,
                )
                graded.diagnostics = capture.take()
                results.append(graded)
            except Exception as exc:  # noqa: BLE001 - keep evaluating other cases
                extraction_seconds = clock() - extract_start
                results.append(
                    CaseResult(
                        case=case,
                        matched_cells=0,
                        total_cells=case.expected_cells,
                        extraction_seconds=extraction_seconds,
                        effective_seconds=ocr_seconds + extraction_seconds,
                        operational_error=f"Extraction failed: {_error_text(exc)}",
                        diagnostics=capture.take(),
                    )
                )
            finally:
                await extract_upload.close()

    return SuiteRun(
        case_results=results,
        ocr_seconds_by_image=ocr_seconds_by_image,
        suite_seconds=clock() - suite_start,
        ocr_diagnostics_by_image=ocr_diagnostics_by_image,
    )


def _case_status(result: CaseResult) -> str:
    if result.operational_error:
        return "ERROR"
    if result.meets(100):
        return "PERFECT"
    if result.meets(90):
        return "90%+"
    if result.meets(80):
        return "80%+"
    return "FAILED"


def _suite_title(suite: str) -> str:
    return f"{suite.replace('_', ' ').capitalize()} scan evaluation"


def render_report(run: SuiteRun, *, suite: str = "quick") -> str:
    summary = summarize(run.case_results)
    total_cells = sum(result.total_cells for result in run.case_results)
    matched_cells = sum(result.matched_cells for result in run.case_results)
    lines = [
        _suite_title(suite),
        "=" * 72,
        f"{len(run.ocr_seconds_by_image)} images | {summary.total} cases | "
        f"{matched_cells}/{total_cells} numeric cells correct",
        "",
        "Cumulative accuracy",
        f"  {summary.perfect}/{summary.total} were 100% correct",
        f"  {summary.at_least_90}/{summary.total} were 90% or better",
        f"  {summary.at_least_80}/{summary.total} were 80% or better",
        f"  {summary.failed}/{summary.total} failed below 80% or had an operational error",
        f"  {summary.total - run.completed_cases}/{summary.total} had an operational error",
        f"  {sum(1 for r in run.case_results if r.case.known_gap)}/{summary.total} are known scanner gaps",
        f"  {run.merge_requested_images}/{len(run.ocr_seconds_by_image)} images needed the table merge",
        f"  {run.merge_rejected_images}/{len(run.ocr_seconds_by_image)} images had the table merge rejected",
        "",
        "Cases",
    ]

    for result in run.case_results:
        accuracy = result.accuracy * 100
        lines.append(
            f"  [{_case_status(result):7}] {result.case.case_id}: "
            f"{result.matched_cells}/{result.total_cells} ({accuracy:.1f}%) | "
            f"extract {result.extraction_seconds:.2f}s | effective {result.effective_seconds:.2f}s"
        )
        if result.case.known_gap:
            lines.append(f"    KNOWN GAP: {result.case.known_gap}")
        if result.operational_error:
            lines.append(f"    {result.operational_error}")
        for mismatch in result.mismatches:
            lines.append(
                f"    {mismatch.field_name} hole {mismatch.hole_number}: "
                f"expected {mismatch.expected}, got {mismatch.actual!r}"
            )
        for line in [*run.ocr_diagnostics_by_image.get(result.case.card, []), *result.diagnostics]:
            lines.append(f"    - {line}")

    lines.extend(["", "Timing"])
    for image_name, seconds in run.ocr_seconds_by_image.items():
        lines.append(f"  OCR {image_name}: {seconds:.2f}s")

    completed = [result for result in run.case_results if result.operational_error is None]
    if completed:
        effective_times = [result.effective_seconds for result in completed]
        slowest = max(completed, key=lambda result: result.effective_seconds)
        lines.extend(
            [
                f"  Average effective case time: {statistics.mean(effective_times):.2f}s",
                f"  Median effective case time: {statistics.median(effective_times):.2f}s",
                f"  Slowest case: {slowest.case.case_id} ({slowest.effective_seconds:.2f}s)",
            ]
        )
    lines.append(f"  Total suite wall time: {run.suite_seconds:.2f}s")
    return "\n".join(lines)


def exit_code_for_run(run: SuiteRun) -> int:
    return 0 if run.completed_cases > 0 else 2


def _validate_provider_keys() -> None:
    missing = [name for name in ("MISTRAL_API_KEY", "GOOGLE_API_KEY") if not os.environ.get(name)]
    if missing:
        raise EvalConfigurationError(f"Missing required environment variables: {', '.join(missing)}")


def results_metadata(environment=None):
    environment = os.environ if environment is None else environment
    now = datetime.now(timezone.utc)

    def git(*args):
        try:
            result = subprocess.run(["git", *args], cwd=ROOT_DIR, capture_output=True, text=True, check=False)
        except OSError:
            return None
        return result.stdout.strip() if result.returncode == 0 else None

    from services.scan_ocr import MISTRAL_OCR_MODEL
    from services.gemini_table_merger import GEMINI_MERGE_MODEL

    state = git("status", "--porcelain", "--untracked-files=normal", "--", "api", "services", "scripts", "models", "analytics", "database")
    return {
        "dirty": None if state is None else bool(state),
        "id": environment.get("SCAN_EVAL_RUN_ID") or "local-" + now.strftime("%Y%m%dT%H%M%S%fZ"),
        "suite": environment.get("SCAN_EVAL_SUITE", "quick"),
        "created_at": now.isoformat(timespec="microseconds").replace("+00:00", "Z"),
        "branch": environment.get("SCAN_EVAL_BRANCH") or git("branch", "--show-current") or None,
        "commit": environment.get("SCAN_EVAL_COMMIT") or git("rev-parse", "HEAD"),
        "head_commit": environment.get("SCAN_EVAL_HEAD_COMMIT") or None,
        "pr": int(environment["SCAN_EVAL_PR"]) if environment.get("SCAN_EVAL_PR") else None,
        "run_url": environment.get("SCAN_EVAL_RUN_URL") or None,
        "models": {"ocr": MISTRAL_OCR_MODEL, "merge": GEMINI_MERGE_MODEL},
    }


def results_payload(run, *, suite, metadata, scorecard_dir=SCORECARD_DIR):
    import hashlib
    from scripts.eval_results import validate

    def short(value):
        return value if value is None or len(value) <= 500 else value[:497] + "..."

    def lines(values):
        bounded = [short(value) for value in values[:200]]
        if len(values) > 200:
            bounded[-1] = "Additional diagnostics omitted (export limit)."
        return bounded

    cases = []
    for result in run.case_results:
        case = result.case
        digest = hashlib.sha256((Path(scorecard_dir) / case.image).read_bytes())
        digest.update(json.dumps({"expected": case.expected, "user_context": case.user_context,
                                  "player": case.player_name, "source_score_format": case.source_score_format},
                                 sort_keys=True, separators=(",", ":")).encode())
        if case.second_image:
            digest.update((Path(scorecard_dir) / case.second_image).read_bytes())
        cases.append({
            "id": case.case_id, "image": case.card, "player": case.player_name,
            "fingerprint": digest.hexdigest(), "status": _case_status(result),
            "matched_cells": result.matched_cells, "total_cells": result.total_cells,
            "known_gap": short(case.known_gap), "operational_error": short(result.operational_error),
            "extraction_seconds": result.extraction_seconds, "effective_seconds": result.effective_seconds,
            "mismatches": [{"field": m.field_name, "hole": m.hole_number, "expected": m.expected,
                            "actual": m.actual} for m in result.mismatches],
            "diagnostics": lines(result.diagnostics),
        })
    summary = summarize(run.case_results)
    payload = {
        "schema_version": 1, "run": {**metadata, "suite": suite},
        "summary": {
            "images": len(run.ocr_seconds_by_image), "cases": summary.total,
            "matched_cells": sum(r.matched_cells for r in run.case_results),
            "total_cells": sum(r.total_cells for r in run.case_results),
            "perfect": summary.perfect, "at_least_90": summary.at_least_90,
            "at_least_80": summary.at_least_80, "failed": summary.failed,
            "operational_errors": summary.total - run.completed_cases,
            "known_gaps": sum(bool(r.case.known_gap) for r in run.case_results),
            "merge_rejected_images": run.merge_rejected_images, "suite_seconds": run.suite_seconds,
        },
        "images": [{"image": image, "ocr_seconds": seconds,
                    "diagnostics": lines(run.ocr_diagnostics_by_image.get(image, []))}
                   for image, seconds in run.ocr_seconds_by_image.items()],
        "cases": cases,
    }
    return validate(payload)


def redact_payload(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[REDACTED]")
        return value
    if isinstance(value, list):
        return [redact_payload(item, secrets) for item in value]
    if isinstance(value, dict):
        return {key: redact_payload(item, secrets) for key, item in value.items()}
    return value


def render_markdown(run=None, payload=None):
    import html

    if payload is None:
        payload = run

    def escape(value):
        text = html.escape(str(value), quote=True)
        for char in "|`[]()@#*_~!":
            text = text.replace(char, "&#" + str(ord(char)) + ";")
        return text.replace("\r", " ").replace("\n", "<br>")

    info = payload["run"]
    lines = [f"# {_suite_title(info['suite'])}", "",
             "Branch: " + escape(info["branch"] or "unknown"), "",
             "Tested commit: " + escape(info["commit"] or "unknown"), "",
             "Working tree: " + ({True: "modified", False: "clean", None: "unknown"}[info["dirty"]]), "",
             "Models: " + escape(info["models"]["ocr"]) + " / " + escape(info["models"]["merge"]), "",
             "| Metric | Value |", "| --- | ---: |"]
    lines += ["| " + escape(key.replace("_", " ")) + " | " + escape(value) + " |"
              for key, value in payload["summary"].items()]
    lines += ["", "## Cases", "", "| Status | Case | Cells | Accuracy | Time |", "| --- | --- | ---: | ---: | ---: |"]
    for case in payload["cases"]:
        percentage = 100 * case["matched_cells"] / case["total_cells"]
        lines.append("| " + " | ".join([escape(case["status"]), escape(case["id"]),
                     f"{case['matched_cells']}/{case['total_cells']}", f"{percentage:.1f}%",
                     f"{case['effective_seconds']:.2f}s"]) + " |")
    for case in payload["cases"]:
        block = []
        if case["status"] == "PERFECT" and not case["known_gap"]:
            continue
        block += ["", "<details>", "<summary>" + escape(case["id"]) + "</summary>", ""]
        for value in (case["known_gap"], case["operational_error"]):
            if value:
                block += [escape(value), ""]
        for cell in case["mismatches"]:
            block.append("- " + escape(f"{cell['field']} hole {cell['hole']}: expected {cell['expected']}, got {cell['actual']}"))
        image = next(image for image in payload["images"] if image["image"] == case["image"])
        for line in [*image["diagnostics"], *case["diagnostics"]][:40]:
            block.append("- " + escape(line))
        if len(image["diagnostics"]) + len(case["diagnostics"]) > 40:
            block.append("- Additional diagnostics are in results.json.")
        block += ["", "</details>"]
        if len(("\n".join(lines + block)).encode("utf-8")) > 900_000:
            lines += ["", "Further case details are available in the structured results artifact."]
            break
        lines.extend(block)
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run a live scorecard scan evaluation.")
    parser.add_argument("--suite", choices=SUITE_MANIFEST_PATHS, default="quick")
    parser.add_argument("--results-json", type=Path)
    parser.add_argument("--summary-markdown", type=Path)
    args = parser.parse_args(argv)
    suite = args.suite
    load_dotenv(ROOT_DIR / ".env")
    try:
        _validate_provider_keys()
        cases = load_cases(SUITE_MANIFEST_PATHS[suite])
        run = asyncio.run(run_suite(cases))
    except EvalConfigurationError as exc:
        print(f"{_suite_title(suite)} could not start: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(f"{_suite_title(suite)} interrupted.", file=sys.stderr)
        return 130

    print(render_report(run, suite=suite))
    if args.results_json or args.summary_markdown:
        from scripts.eval_results import ResultsError, encode
        try:
            payload = results_payload(run, suite=suite, metadata=results_metadata())
            payload = redact_payload(payload, [os.environ.get(key) for key in ("MISTRAL_API_KEY", "GOOGLE_API_KEY")])
            if args.results_json:
                args.results_json.parent.mkdir(parents=True, exist_ok=True)
                args.results_json.write_bytes(encode(payload))
            if args.summary_markdown:
                args.summary_markdown.parent.mkdir(parents=True, exist_ok=True)
                args.summary_markdown.write_text(render_markdown(payload), encoding="utf-8")
        except (ResultsError, OSError, ValueError) as error:
            print(f"Warning: structured results not exported: {error}", file=sys.stderr)
            for path in (args.results_json, args.summary_markdown):
                if path:
                    path.unlink(missing_ok=True)
    return exit_code_for_run(run)


if __name__ == "__main__":
    raise SystemExit(main())
