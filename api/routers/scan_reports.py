from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from api.messages import (
    FILE_TOO_LARGE, REPORT_FIELDS_NOT_ALLOWED, REPORT_FILE_REJECTED, REPORT_FILE_TYPE_UNSUPPORTED,
    REPORT_METADATA_INVALID,
)
from api.error_responses import REPORT_NOT_SAVED, REPORT_STORAGE_UNAVAILABLE
from api.scan_errors import scan_failure_message
from api.scan_uploads import (
    MAX_UPLOAD_BYTES, check_upload_name, remove_quietly, save_upload_to_temp, validate_upload_payload,
)
from api.monitoring import record_unsaved_report
from api.request_models import ScanReportRequest
from api.scan_report_schemas import ReportErrorCode, ScanReportErrorResponse, ScanReportMetadata, ScanReportResponse
from services.scan_report_sanitizer import ReportSanitizationError
from services.scan_report_service import (
    AnonymousScanReport,
    ReportNotSaved,
    ReportStorageUnavailable,
    ScanReportStore,
    submit_scan_report,
)

router = APIRouter()


def get_scan_report_store() -> ScanReportStore | None:
    return None


def _unavailable(code: ReportErrorCode, detail: str | None = None) -> JSONResponse:
    body = ScanReportErrorResponse(code=code, detail=detail)
    return JSONResponse(status_code=503, content=body.model_dump(exclude_none=True))


def _validated_image(file: UploadFile) -> tuple[bytes, str]:
    suffix = check_upload_name(file)
    path = save_upload_to_temp(file, suffix)
    try:
        validate_upload_payload(path, suffix)
        media_type = {
            ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp", ".heic": "image/heic", ".pdf": "application/pdf",
        }[suffix]
        return path.read_bytes(), media_type
    finally:
        remove_quietly(path)


@router.post(
    "/reports",
    response_model=ScanReportResponse,
    responses={503: {"model": ScanReportErrorResponse}},
)
async def report_failed_scan(
    request: Request,
    form: Annotated[ScanReportRequest, File()],
    store: ScanReportStore | None = Depends(get_scan_report_store),
):
    file, metadata = form.file, form.metadata
    form = await request.form()
    if sorted(key for key, _ in form.multi_items()) != ["file", "metadata"]:
        raise HTTPException(422, REPORT_FIELDS_NOT_ALLOWED)
    if len(metadata) > 2048:
        raise HTTPException(422, REPORT_METADATA_INVALID)
    try:
        values = ScanReportMetadata.model_validate_json(metadata)
    except ValidationError:
        # Pydantic errors include input values; never echo submitted identity fields.
        raise HTTPException(422, REPORT_METADATA_INVALID) from None

    if file.size is not None and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(413, FILE_TOO_LARGE)
    try:
        check_upload_name(file)
    except HTTPException:
        raise HTTPException(400, REPORT_FILE_TYPE_UNSUPPORTED) from None

    if store is None:
        return JSONResponse(
            status_code=503,
            content={"code": "report_storage_unavailable", "detail": REPORT_STORAGE_UNAVAILABLE},
        )

    try:
        image, media_type = await run_in_threadpool(_validated_image, file)
    except HTTPException as exc:
        raise HTTPException(exc.status_code, REPORT_FILE_REJECTED) from None

    message = scan_failure_message(values.reason, values.holes) if values.reason else None
    report = AnonymousScanReport(image=image, media_type=media_type, message=message, **values.model_dump())
    try:
        await submit_scan_report(report, store)
    except ReportStorageUnavailable:
        return _unavailable("report_storage_unavailable")
    except ReportNotSaved as error:
        if not isinstance(error.__context__, ReportSanitizationError):
            record_unsaved_report(error.__context__)
        return JSONResponse(
            status_code=503,
            content={"code": "report_not_saved", "detail": REPORT_NOT_SAVED},
        )
    return {"status": "saved"}
