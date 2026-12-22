from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, UUID4, model_validator

from models.hole import HOLES_PER_ROUND
from services.scan_report_service import FailureCategory, FailureReason, FailureStage

REPORT_PATH = "/api/scan/reports"


class ScanReportMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    retry_key: UUID4
    category: FailureCategory
    stage: FailureStage = "unknown"
    http_status: int | None = Field(default=None, ge=100, le=599, strict=True)
    reason: FailureReason | None = None
    holes: tuple[Annotated[int, Field(ge=1, le=HOLES_PER_ROUND, strict=True)], ...] = ()

    @model_validator(mode="after")
    def _holes_fit_the_reason(self):
        fits = {"HOLE_NOT_READ": len(self.holes) == 1, "HOLES_NOT_READ": len(self.holes) > 1}
        if not fits.get(self.reason, not self.holes) or list(self.holes) != sorted(set(self.holes)):
            raise ValueError("The holes don't fit the reason.")
        if self.reason is not None and self.category != "unreadable_scores":
            raise ValueError("Only an unreadable card has a reason.")
        return self


class ScanReportResponse(BaseModel):
    status: Literal["saved"]


ReportErrorCode = Literal["report_storage_unavailable", "report_not_saved"]


class ScanReportErrorResponse(BaseModel):
    code: ReportErrorCode
    detail: str | None = None
