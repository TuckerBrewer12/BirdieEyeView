import logging
from pathlib import Path
from typing import List, Optional

from config import env_bool, env_str
from services.gemini_table_merger import merge_split_tables
from services.mistral_ocr_service import MistralOCRService
from services.scan_tracing import scan_step

logger = logging.getLogger(__name__)

MAX_OCR_TEXT_CHARS = 300_000


class OcrTextTooLong(ValueError):
    ...


LOG_SENSITIVE_OCR_DEBUG = env_bool("LOG_SENSITIVE_OCR_DEBUG", False)
MISTRAL_OCR_MODEL = env_str("MISTRAL_OCR_MODEL") or "mistral-ocr-latest"


async def read_scorecard(ocr_path: Path, diagnostics: Optional[List[str]] = None) -> str:
    svc = MistralOCRService()
    with scan_step("ocr"):
        ocr_resp = await svc.ocr_file(ocr_path)

    pages = ocr_resp.get("pages")
    if LOG_SENSITIVE_OCR_DEBUG and isinstance(pages, list):
        for page_idx, page in enumerate(pages):
            if not isinstance(page, dict):
                continue
            tables = page.get("tables") or []
            if not isinstance(tables, list):
                continue
            for table_idx, table in enumerate(tables):
                if not isinstance(table, dict):
                    continue
                html_table = table.get("content")
                if isinstance(html_table, str) and html_table.strip():
                    logger.debug(
                        "Mistral HTML table page=%d table=%d:\n%s",
                        page_idx,
                        table_idx,
                        html_table,
                    )

    raw_markdown = MistralOCRService.extract_markdown_text(ocr_resp, diagnostics)
    if len(raw_markdown) > MAX_OCR_TEXT_CHARS:
        raise OcrTextTooLong
    if LOG_SENSITIVE_OCR_DEBUG:
        logger.debug("Mistral raw markdown:\n%s", raw_markdown)
    else:
        logger.info("Mistral OCR produced markdown chars=%d", len(raw_markdown))
    with scan_step("table_merge"):
        markdown = await merge_split_tables(raw_markdown, diagnostics=diagnostics)
    if len(markdown) > MAX_OCR_TEXT_CHARS:
        raise OcrTextTooLong
    return markdown
