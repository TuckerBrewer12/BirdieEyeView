from dataclasses import dataclass, field
from typing import Literal, Protocol
from uuid import UUID


FailureCategory = Literal[
    "unreadable_scores", "invalid_upload", "service_unavailable", "extraction_failed",
    "http_error", "network_error", "invalid_response",
]
FailureStage = Literal["upload", "ocr", "parse", "assembly", "unknown"]
FailureReason = Literal[
    "PLAYER_NAME_NOT_FOUND", "HOLE_NOT_READ", "HOLES_NOT_READ", "UNREADABLE_SCORE_ROWS",
    "SEVERAL_PLAYERS_ENTER_NAME", "OCR_TEXT_TOO_LONG", "DIFFERENT_NAME_ON_SCORES", "UNEVEN_NINES",
    "HOLE_NUMBERS_NOT_FOUND", "TOO_MANY_HOLES", "TWO_FRONT_NINES", "TWO_BACK_NINES", "GOLFERS_DONT_MATCH",
]


@dataclass(frozen=True)
class AnonymousScanReport:
    image: bytes = field(repr=False)
    media_type: str
    retry_key: UUID
    category: FailureCategory
    stage: FailureStage
    http_status: int | None
    schema_version: int = 1
    reason: FailureReason | None = None
    holes: tuple[int, ...] = ()
    message: str | None = None


class ScanReportStore(Protocol):
    async def save(self, report: AnonymousScanReport) -> bool:
        ...


class ReportStorageUnavailable(Exception):
    pass


class ReportNotSaved(Exception):
    pass


async def submit_scan_report(report: AnonymousScanReport, store: ScanReportStore | None) -> None:
    if store is None:
        raise ReportStorageUnavailable
    try:
        saved = await store.save(report)
    except Exception:  # noqa: BLE001
        raise ReportNotSaved from None
    if saved is not True:
        raise ReportNotSaved
