import logging
import time
from typing import Annotated, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException

logger = logging.getLogger(__name__)

from database.db_manager import DatabaseManager
from database.exceptions import IntegrityError
from api.messages import (
    COURSE_ID_MUST_BE_A_VALID_UUID, COURSE_ID_NOT_FOUND, FORBIDDEN, OCR_TEXT_INVALID, OCR_TEXT_TOO_LONG,
    PLAYER_NAME_NOT_READ, SCAN_REVIEW_NOTES, SECOND_OCR_TEXT_INVALID, SEVERAL_PLAYERS_NO_NAME, SIGN_IN_FOR_TWO_PHOTOS,
    TWO_PHOTOS_ARE_EIGHTEEN, UPLOAD_NOT_PROCESSED, USER_CONTEXT_INVALID,
)
from api.course_access import load_linkable_course
from api.dependencies import get_current_user, get_optional_current_user, get_db
from api.stats_answers import warm_stats_afterwards
from api.error_responses import EXTRACTION_FAILED, ROUND_SAVE_FAILED, SCAN_FAILED
from api.input_validation import ensure_uuid_str, sanitize_ocr_text, sanitize_user_text
from api.monitoring import record_scan_outcome, record_scan_photos, scan_step
from api.request_models import SaveRoundRequest, ScanExtractRequest, ScanOcrRequest
from analytics.player_history import PlayerHistory
from analytics.handicap import coverage_course_handicap
from api.scan_errors import (
    ScanExtractionError, blank_side_error, golfers_differ_error, unpaired_photos_error, unread_card_error,
)
from api.scan_responses import review_notes
from api.scan_uploads import check_upload_name, prepared_upload
from api.scan_schemas import (
    OcrTextResponse, SaveScanResponse, ScanPlayerChoiceError, ScanPlayerHole, ScanPlayerOption, ScanResponse,
)
from api.schemas import ErrorResponse
from models import User
from models.hole_layout import FULL_ROUND
from services.mistral_scorecard_parser import parse_mistral_scorecard_rows, says_nine_holes_played
from services.scan_assembly import assemble_scan, player_previews, scan_confidence
from services.scan_ocr import LOG_SENSITIVE_OCR_DEBUG, MAX_OCR_TEXT_CHARS, OcrTextTooLong, read_scorecard
from services.scan_photos import BOTH_PHOTOS, JoinedPhotos, PhotosDontPair, join_photos, without_photo_marker
from services.scan_service import ScanSaveRejected, ScanService
from services.scan_stitching import ScanRead, is_better_read, stitch_reason, stitch_tables

router = APIRouter()

MAX_USER_CONTEXT_CHARS = 1_500


def _rated_tees(round_payload: Dict) -> List[Dict]:
    course = round_payload.get("course") or {}
    if course.get("par") is None:
        return []
    return [
        tee for tee in course.get("tees", [])
        if tee.get("slope_rating") is not None and tee.get("course_rating") is not None
    ]


def _add_course_handicaps(round_payload: Dict, handicap_index: Optional[float]) -> None:
    par = (round_payload.get("course") or {}).get("par")
    coverage = tuple(hole["hole_number"] for hole in round_payload.get("hole_scores") or [])
    for tee in _rated_tees(round_payload):
        tee["course_handicap"] = coverage_course_handicap(
            handicap_index, (tee["course_rating"], tee["slope_rating"]), par, coverage
        )


def _log_diagnostics(stage: str, diagnostics: List[str]) -> None:
    logger.info("Scan diagnostics (%s): %s", stage, " | ".join(diagnostics) or "none")


@router.post("/ocr", response_model=OcrTextResponse)
async def prefetch_ocr(form: Annotated[ScanOcrRequest, File()]):
    file = form.file
    try:
        async with prepared_upload(file, for_ocr=True) as upload:
            diagnostics: List[str] = []
            markdown_text = await read_scorecard(upload.ocr_path, diagnostics)
            _log_diagnostics("ocr", diagnostics)
    except OcrTextTooLong:
        raise HTTPException(422, OCR_TEXT_TOO_LONG) from None
    logger.info("Prefetch OCR complete: chars=%d", len(markdown_text))
    return OcrTextResponse(ocr_text=markdown_text)


def _clean_ocr_text(text: Optional[str], invalid: str) -> Optional[str]:
    if text is None:
        return None
    try:
        return sanitize_ocr_text(text, max_length=MAX_OCR_TEXT_CHARS)
    except ValueError:
        raise HTTPException(422, invalid.format(limit=MAX_OCR_TEXT_CHARS)) from None


def _joined_photos(first: str, second: str, diagnostics: List[str]) -> JoinedPhotos:
    if len(first) + len(second) > MAX_OCR_TEXT_CHARS:
        raise ScanExtractionError(
            422, OCR_TEXT_TOO_LONG, category="unreadable_scores", stage="ocr", reason="OCR_TEXT_TOO_LONG",
            photos=BOTH_PHOTOS,
        )
    try:
        joined = join_photos(first, second)
    except PhotosDontPair as refusal:
        raise unpaired_photos_error(refusal) from None
    diagnostics.append(f"two photos: photo {joined.front} is the front nine")
    return joined


@router.post(
    "/extract", response_model=ScanResponse, responses={422: {"model": ErrorResponse | ScanPlayerChoiceError}}
)
async def extract_scan(
    form: Annotated[ScanExtractRequest, File()],
    db: DatabaseManager = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    two_photos = form.second_ocr_text is not None
    record_scan_outcome("failed")
    record_scan_photos(2 if two_photos else 1)
    if two_photos and current_user is None:
        raise HTTPException(401, SIGN_IN_FOR_TWO_PHOTOS)
    try:
        return await _extract_scan(form, db, current_user)
    except ScanExtractionError as exc:
        if two_photos:
            exc.name_failed_photos()
            logger.info("Two-photo scan stopped: reason=%s photos=%s", exc.failure.get("reason"), exc.failure.get("photos"))
        raise


async def _extract_scan(form: ScanExtractRequest, db: DatabaseManager, current_user: Optional[User]) -> ScanResponse:
    file, user_context, course_id, ocr_text = form.file, form.user_context, form.course_id, form.ocr_text
    second_text = form.second_ocr_text
    request_t0 = time.perf_counter()
    logger.info(
        "Scan extract request received: filename=%s course_id=%s user_id=%s",
        file.filename,
        course_id,
        getattr(current_user, "id", "anonymous"),
    )
    try:
        check_upload_name(file)
    except HTTPException as exc:
        raise ScanExtractionError(exc.status_code, exc.detail, category="invalid_upload", stage="upload") from None
    if user_context is not None:
        try:
            user_context = sanitize_user_text(
                user_context,
                field_name="user_context",
                max_length=MAX_USER_CONTEXT_CHARS,
                allow_newlines=True,
                allow_empty=True,
            )
        except ValueError:
            raise HTTPException(
                422, USER_CONTEXT_INVALID.format(limit=MAX_USER_CONTEXT_CHARS)
            ) from None
    if second_text is not None and says_nine_holes_played(user_context):
        raise HTTPException(422, TWO_PHOTOS_ARE_EIGHTEEN)
    if course_id is not None and course_id.strip():
        try:
            course_id = ensure_uuid_str(course_id, "course_id")
        except ValueError:
            raise HTTPException(422, COURSE_ID_MUST_BE_A_VALID_UUID) from None
    elif course_id is not None:
        course_id = None
    ocr_text = _clean_ocr_text(ocr_text, OCR_TEXT_INVALID)
    second_text = _clean_ocr_text(second_text, SECOND_OCR_TEXT_INVALID)

    failure_stage = "upload"
    diagnostics: List[str] = []

    try:
        async with prepared_upload(file, for_ocr=not ocr_text) as upload:
            to_par_scoring: Optional[bool] = None

            failure_stage = "unknown"
            course_model = None
            t_course_lookup_start = time.perf_counter()
            if course_id:
                course_model = await db.courses.get_course(course_id)
                if course_model is None:
                    raise HTTPException(404, COURSE_ID_NOT_FOUND.format(course_id=course_id))
                if course_model.user_id and (current_user is None or str(course_model.user_id) != str(current_user.id)):
                    raise HTTPException(403, FORBIDDEN)
                if second_text is not None and tuple(course_model.get_expected_holes() or FULL_ROUND) != FULL_ROUND:
                    raise HTTPException(422, TWO_PHOTOS_ARE_EIGHTEEN)
            t_course_lookup_end = time.perf_counter()
            logger.info(
                "Scan stage complete: stage=course_lookup has_course_id=%s found=%s lookup_ms=%.1f",
                bool(course_id),
                course_model is not None,
                (t_course_lookup_end - t_course_lookup_start) * 1000.0,
            )
            failure_stage = "ocr"
            t_extract_start = time.perf_counter()
            if ocr_text:
                markdown_text = ocr_text
                logger.info("Scan using prefetched OCR text: chars=%d", len(markdown_text))
            else:
                markdown_text = await read_scorecard(upload.ocr_path, diagnostics)
                logger.info(
                    "Scan OCR complete: extract_ms=%.1f chars=%d",
                    (time.perf_counter() - t_extract_start) * 1000.0,
                    len(markdown_text),
                )

            if LOG_SENSITIVE_OCR_DEBUG:
                logger.debug("OCR markdown:\n%s", markdown_text)
            else:
                logger.info("OCR markdown chars=%d", len(markdown_text))

            failure_stage = "parse"
            joined = None if second_text is None else _joined_photos(markdown_text, second_text, diagnostics)
            markdown_text = joined.text if joined else without_photo_marker(markdown_text)
            t_parse_start = time.perf_counter()
            with scan_step("parse"):
                parsed_rows = parse_mistral_scorecard_rows(markdown_text, user_context=user_context)
            if joined and parsed_rows.golfers_differ:
                raise golfers_differ_error()
            failure_stage = "assembly"
            with scan_step("assembly"):
                read = ScanRead(parsed_rows, assemble_scan(
                    parsed_rows, course=course_model, to_par_scoring=to_par_scoring,
                ))
            reason = stitch_reason(read)
            if reason is not None:
                with scan_step("merge"):
                    stitched_text = await stitch_tables(markdown_text, reason, diagnostics)
                if stitched_text is not None:
                    stitched_rows = parse_mistral_scorecard_rows(stitched_text, user_context=user_context)
                    stitched = ScanRead(stitched_rows, assemble_scan(
                        stitched_rows, course=course_model, to_par_scoring=to_par_scoring,
                    ))
                    kept = is_better_read(read, stitched)
                    diagnostics.append(f"table merge {'used' if kept else 'not used: the first read stands'}")
                    read = stitched if kept else read
            parsed_rows, assembly = read.parsed, read.assembly
            diagnostics.extend(parsed_rows.diagnostics)
            round_data = assembly.round
            fields_needing_review = assembly.warnings + [
                SCAN_REVIEW_NOTES[note.kind].format(hole=note.hole) for note in assembly.notes
            ]
            name_missing = bool(parsed_rows.player_name) and not parsed_rows.player_row_found

            present_strokes = len(
                [h for h in round_data.get("hole_scores", []) if h.get("strokes") is not None]
            )
            if present_strokes == 0:
                diagnostics.append("assembly: no strokes could be assembled")
                _log_diagnostics("extract", diagnostics)
                if parsed_rows.player_choices > 1:
                    detail = SEVERAL_PLAYERS_NO_NAME
                    error = ScanExtractionError(422, detail, category="unreadable_scores", stage="parse")
                    error.choice = ScanPlayerChoiceError(detail=detail, code="choose_player", players=[
                        ScanPlayerOption(player=preview.player, hole_scores=[
                            ScanPlayerHole(hole_number=hole, strokes=strokes) for hole, strokes in preview.strokes.items()
                        ])
                        for preview in player_previews(
                            markdown_text, user_context, course_model, parsed_rows.player_choices
                        )
                    ])
                else:
                    error = unread_card_error(parsed_rows, joined)
                error.diagnostics = diagnostics
                raise error
            blank_side = blank_side_error(read, joined) if joined else None
            if blank_side is not None:
                raise blank_side
            name_notes = [PLAYER_NAME_NOT_READ] if name_missing else []
            fields_needing_review.extend(name_notes)
            _log_diagnostics("extract", diagnostics)

            if _rated_tees(round_data):
                _add_course_handicaps(round_data, (await PlayerHistory.load(db.rounds, current_user)).handicap_index)
            confidence_data = scan_confidence(
                round_data.get("hole_scores", []), assembly.notes, round_notes=assembly.warnings + name_notes
            )
            t_parse_end = time.perf_counter()
            logger.info(
                "Scan stage complete: stage=mistral_parse extraction_mode=%s parse_ms=%.1f score_cells=%d putt_cells=%d gir_cells=%d shots_cells=%d to_par_hint=%s warnings=%d",
                parsed_rows.extraction_mode,
                (t_parse_end - t_parse_start) * 1000.0,
                len([h for h in round_data.get("hole_scores", []) if h.get("strokes") is not None]),
                len([h for h in round_data.get("hole_scores", []) if h.get("putts") is not None]),
                len([h for h in round_data.get("hole_scores", []) if h.get("green_in_regulation") is not None]),
                len([v for v in parsed_rows.shots_to_green_row if v is not None]),
                parsed_rows.score_to_par_hint is True,
                len(fields_needing_review),
            )

            response = ScanResponse.model_validate(
                {
                    "round": round_data,
                    "confidence": confidence_data,
                    "fields_needing_review": fields_needing_review,
                    "review_notes": review_notes(assembly.notes, name_missing=name_missing),
                }
            )
            record_scan_outcome("passed")
            return response
    except OcrTextTooLong:
        raise ScanExtractionError(
            422, OCR_TEXT_TOO_LONG, category="unreadable_scores", stage="ocr", reason="OCR_TEXT_TOO_LONG"
        ) from None
    except FileNotFoundError:
        raise ScanExtractionError(400, UPLOAD_NOT_PROCESSED, category="invalid_upload", stage=failure_stage) from None
    except EnvironmentError:
        logger.exception("Scan extraction service unavailable")
        raise ScanExtractionError(500, SCAN_FAILED, category="service_unavailable", stage=failure_stage) from None
    except ScanExtractionError:
        raise
    except HTTPException as exc:
        category = "invalid_upload" if failure_stage == "upload" and exc.status_code in {400, 413} else "http_error"
        raise ScanExtractionError(exc.status_code, exc.detail, category=category, stage=failure_stage) from None
    except Exception:
        logger.exception("Scan extraction error")
        raise ScanExtractionError(500, EXTRACTION_FAILED, category="extraction_failed", stage=failure_stage) from None
    finally:
        logger.info(
            "Scan extract request complete: total_ms=%.1f",
            (time.perf_counter() - request_t0) * 1000.0,
        )


@router.post("/save", response_model=SaveScanResponse, dependencies=[Depends(warm_stats_afterwards)])
async def save_round(
    req: SaveRoundRequest,
    db: DatabaseManager = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user_id = str(current_user.id)
    logger.info(
        "Scan save request received: user_id=%s course_id=%s external_course_id=%s course_name=%s",
        user_id,
        req.course_id,
        req.external_course_id,
        req.course_name,
    )
    course = None
    if req.course_id:
        course = await load_linkable_course(
            db, req.course_id, user_id,
            missing_detail=COURSE_ID_NOT_FOUND.format(course_id=req.course_id), missing_status=404,
        )
    try:
        service = ScanService(db)
        saved = await service.save_reviewed_scan(req.to_reviewed_scan(user_id, course))
        return {"id": saved.id, "total_score": saved.calculate_total_score()}
    except ScanSaveRejected as exc:
        raise HTTPException(422, " ".join(exc.reasons)) from None
    except ValueError:
        logger.exception("Save round validation failed")
        raise HTTPException(400, ROUND_SAVE_FAILED) from None
    except IntegrityError:
        logger.warning("Save round rejected", exc_info=True)
        raise HTTPException(422, ROUND_SAVE_FAILED) from None
