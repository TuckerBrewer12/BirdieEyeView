from typing import Optional, Sequence

from fastapi import HTTPException

from api.messages import SCAN_FAILURE_MESSAGES
from api.scan_schemas import ScanPlayerChoiceError
from models.hole_layout import BACK_NINE, FRONT_NINE
from services.mistral_scorecard_parser import ParsedScorecardRows
from services.scan_photos import BOTH_PHOTOS, JoinedPhotos, PhotosDontPair
from services.scan_report_service import FailureCategory, FailureReason, FailureStage
from services.scan_stitching import ScanRead


FIRST_PHOTO = BOTH_PHOTOS[0]
_NOT_ABOUT_A_PHOTO = {"service_unavailable", "http_error"}


def scan_failure_message(reason: FailureReason, holes: Sequence[int] = ()) -> str:
    return SCAN_FAILURE_MESSAGES[reason].format(hole=next(iter(holes), None))


class ScanExtractionError(HTTPException):
    def __init__(
        self,
        status_code: int,
        detail: str,
        *,
        category: FailureCategory,
        stage: FailureStage,
        reason: Optional[FailureReason] = None,
        holes: Sequence[int] = (),
        photos: Sequence[int] = (),
    ):
        super().__init__(status_code=status_code, detail=detail)
        self.failure: dict = {"category": category, "stage": stage}
        if reason is not None:
            self.failure |= {"reason": reason, "holes": list(holes)}
        self.name_photos(photos)
        self.diagnostics: list[str] = []
        self.choice: Optional[ScanPlayerChoiceError] = None

    def name_photos(self, photos: Sequence[int]) -> None:
        if photos:
            self.failure["photos"] = list(photos)

    def name_failed_photos(self) -> None:
        if "photos" in self.failure or self.choice or self.failure["category"] in _NOT_ABOUT_A_PHOTO:
            return
        self.name_photos([FIRST_PHOTO] if self.failure["stage"] in ("upload", "ocr") else BOTH_PHOTOS)


def _unread_reason(parsed: ParsedScorecardRows) -> FailureReason:
    if parsed.uneven_nines:
        return "UNEVEN_NINES"
    if parsed.unread_holes:
        return "HOLE_NOT_READ" if len(parsed.unread_holes) == 1 else "HOLES_NOT_READ"
    if parsed.name_not_found:
        return "PLAYER_NAME_NOT_FOUND"
    if parsed.several_players and not parsed.player_name:
        return "SEVERAL_PLAYERS_ENTER_NAME"
    return "DIFFERENT_NAME_ON_SCORES" if parsed.score_row_names_another else "UNREADABLE_SCORE_ROWS"


def _unread_error(reason: FailureReason, holes: Sequence[int] = (), photos: Sequence[int] = ()) -> ScanExtractionError:
    return ScanExtractionError(
        422, scan_failure_message(reason, holes), category="unreadable_scores", stage="parse",
        reason=reason, holes=holes, photos=photos,
    )


def unread_card_error(parsed: ParsedScorecardRows, joined: Optional[JoinedPhotos] = None) -> ScanExtractionError:
    holes = parsed.unread_holes
    return _unread_error(_unread_reason(parsed), holes, joined.showing(holes) if joined else ())


def unpaired_photos_error(refusal: PhotosDontPair) -> ScanExtractionError:
    return _unread_error(refusal.reason, photos=refusal.photos)


def golfers_differ_error() -> ScanExtractionError:
    return _unread_error("GOLFERS_DONT_MATCH", photos=BOTH_PHOTOS)


def blank_side_error(read: ScanRead, joined: JoinedPhotos) -> Optional[ScanExtractionError]:
    read_holes = {hole for hole, score in enumerate(read.parsed.score_row, 1) if score is not None} | set(read.scored_holes)
    blank_side = next((nine for nine in (FRONT_NINE, BACK_NINE) if not read_holes & set(nine)), None)
    return None if blank_side is None else _unread_error("HOLES_NOT_READ", blank_side, joined.showing(blank_side))
