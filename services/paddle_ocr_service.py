from __future__ import annotations

import asyncio
import base64
import html
import io
import mimetypes
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import pypdfium2 as pdfium

from config import env_str

PADDLE_OCR_MODEL = "PaddlePaddle/PaddleOCR-VL-1.6"
MAX_OUTPUT_TOKENS = 4096
PDF_RENDER_SCALE = 200 / 72
MAX_PDF_PAGES = 2

_CELL_RE = re.compile(r"<(fcel|ecel|lcel|ucel|xcel|nl)>([^<]*)")


def table_tokens_to_html(text: str) -> str:
    rows: List[List[List[Any]]] = [[]]
    for tag, value in _CELL_RE.findall(text):
        if tag == "nl":
            rows.append([])
        elif tag == "lcel" and rows[-1]:
            rows[-1][-1][1] += 1
        else:
            rows[-1].append([html.escape(value.replace("\\n", " ").strip()), 1])
    body = "".join(
        "<tr>" + "".join(f'<td colspan="{span}">{value}</td>' for value, span in row) + "</tr>"
        for row in rows
        if row
    )
    return f"<table>{body}</table>" if body else ""


def _pdf_page_images(path: Path) -> List[bytes]:
    images = []
    with pdfium.PdfDocument(path) as document:
        for index in range(min(len(document), MAX_PDF_PAGES)):
            buffer = io.BytesIO()
            document[index].render(scale=PDF_RENDER_SCALE).to_pil().convert("RGB").save(buffer, format="JPEG")
            images.append(buffer.getvalue())
    return images


def _data_urls(path: Path) -> List[str]:
    if path.suffix.lower() == ".pdf":
        mime_type, images = "image/jpeg", _pdf_page_images(path)
    else:
        mime_type, images = mimetypes.guess_type(path.name)[0] or "image/jpeg", [path.read_bytes()]
    return [f"data:{mime_type};base64,{base64.b64encode(image).decode('ascii')}" for image in images]


class PaddleOCRService:
    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._base_url = (base_url or env_str("PADDLE_OCR_URL") or "").rstrip("/")
        self._api_key = api_key or env_str("PADDLE_OCR_API_KEY")
        self._timeout = timeout_seconds

    async def ocr_file(self, file_path: str | Path) -> Dict[str, Any]:
        if not self._base_url or not self._api_key:
            raise EnvironmentError("PADDLE_OCR_URL and PADDLE_OCR_API_KEY must both be set")
        path = Path(file_path)
        if not await asyncio.to_thread(path.exists):
            raise FileNotFoundError(f"File not found: {path}")

        data_urls = await asyncio.to_thread(_data_urls, path)
        async with httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout) as client:
            try:
                return {"pages": [await self._read_page(client, data_url) for data_url in data_urls]}
            except Exception as exc:
                raise RuntimeError(f"Paddle OCR failed: {exc}") from exc

    async def _read_page(self, client: httpx.AsyncClient, data_url: str) -> Dict[str, Any]:
        payload = {
            "model": PADDLE_OCR_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": data_url}},
                        {"type": "text", "text": "Table Recognition:"},
                    ],
                }
            ],
            "temperature": 0,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "skip_special_tokens": False,
        }
        response = await client.post(
            "/v1/chat/completions", headers={"Authorization": f"Bearer {self._api_key}"}, json=payload
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"] or ""
        table = table_tokens_to_html(text)
        return {"tables": [{"content": table}]} if table else {"markdown": text}
