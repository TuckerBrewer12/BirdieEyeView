from typing import Optional, Sequence

from fastapi import HTTPException

from api.messages import SCAN_FAILURE_MESSAGES
from api.scan_schemas import ScanPlayerChoiceError
from services.mistral_scorecard_parser import ParsedScorecardRows
from services.scan_report_service import FailureCategory, FailureReason, FailureStage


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
    ):
        super().__init__(status_code=status_code, detail=detail)
        self.failure: dict = {"category": category, "stage": stage}
        if reason is not None:
            self.failure |= {"reason": reason, "holes": list(holes)}
        self.diagnostics: list[str] = []
        self.choice: Optional[ScanPlayerChoiceError] = None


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


def unread_card_error(parsed: ParsedScorecardRows) -> ScanExtractionError:
    reason, holes = _unread_reason(parsed), parsed.unread_holes
    detail = scan_failure_message(reason, holes)
    return ScanExtractionError(
        422, detail, category="unreadable_scores", stage="parse", reason=reason, holes=holes
    )
