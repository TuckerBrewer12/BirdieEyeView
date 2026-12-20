from typing import Optional

from fastapi import HTTPException

from api.scan_schemas import ScanPlayerChoiceError
from services.scan_report_service import FailureCategory, FailureStage


class ScanExtractionError(HTTPException):
    def __init__(self, status_code: int, detail: str, *, category: FailureCategory, stage: FailureStage):
        super().__init__(status_code=status_code, detail=detail)
        self.failure = {"category": category, "stage": stage}
        self.diagnostics: list[str] = []
        self.choice: Optional[ScanPlayerChoiceError] = None
