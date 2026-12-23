import base64

import pytest
from PIL import Image

import services.paddle_ocr_service as paddle_module
from services.mistral_ocr_service import MistralOCRService
from services.paddle_ocr_service import PaddleOCRService, table_tokens_to_html
from tests.helpers import FakeAsyncHttpClient, FakeHttpResponse

REPLY = "<fcel>HOLE<lcel><fcel>1<fcel>2<nl><fcel>White<fcel>M: 69.7\\nW: 74.8<fcel>317<ecel><nl>"


def reply(text):
    return FakeHttpResponse({"choices": [{"message": {"content": text}}]})


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(FakeAsyncHttpClient, "calls", [])
    monkeypatch.setattr(FakeAsyncHttpClient, "response", reply(REPLY))
    monkeypatch.setattr(paddle_module.httpx, "AsyncClient", FakeAsyncHttpClient)
    return PaddleOCRService(base_url="https://ocr.test/", api_key="key")


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "card.png"
    path.write_bytes(b"png")
    return path


def test_table_tokens_become_html_with_merged_and_empty_cells():
    assert table_tokens_to_html("<fcel>A&B<lcel><nl><ecel><fcel>4<nl>") == (
        '<table><tr><td colspan="2">A&amp;B</td></tr><tr><td colspan="1"></td><td colspan="1">4</td></tr></table>'
    )
    assert table_tokens_to_html("no table here") == ""


@pytest.mark.asyncio
async def test_a_photo_is_read_into_a_table_the_clean_up_understands(service, photo):
    response = await service.ocr_file(photo)

    _method, path, request = FakeAsyncHttpClient.calls[0]
    image_url = request["json"]["messages"][0]["content"][0]["image_url"]["url"]
    assert path == "/v1/chat/completions"
    assert request["headers"] == {"Authorization": "Bearer key"}
    assert image_url == "data:image/png;base64," + base64.b64encode(b"png").decode()
    markdown = MistralOCRService.extract_markdown_text(response)
    assert "White" in markdown and "M: 69.7 W: 74.8" in markdown and "317" in markdown


@pytest.mark.asyncio
async def test_each_pdf_page_is_read_as_a_jpeg(service, tmp_path):
    pdf = tmp_path / "card.pdf"
    page = Image.new("RGB", (60, 40), "white")
    page.save(pdf, save_all=True, append_images=[page])

    response = await service.ocr_file(pdf)

    urls = [call[2]["json"]["messages"][0]["content"][0]["image_url"]["url"] for call in FakeAsyncHttpClient.calls]
    assert len(response["pages"]) == len(urls) == 2
    assert all(url.startswith("data:image/jpeg;base64,") for url in urls)


@pytest.mark.asyncio
async def test_a_reply_without_a_table_is_kept_as_text(service, photo):
    FakeAsyncHttpClient.response = reply("Bay View")

    assert await service.ocr_file(photo) == {"pages": [{"markdown": "Bay View"}]}


@pytest.mark.asyncio
async def test_missing_settings_and_missing_files_are_reported(monkeypatch, service, photo, tmp_path):
    monkeypatch.delenv("PADDLE_OCR_URL", raising=False)
    monkeypatch.delenv("PADDLE_OCR_API_KEY", raising=False)

    with pytest.raises(EnvironmentError):
        await PaddleOCRService().ocr_file(photo)
    with pytest.raises(FileNotFoundError):
        await service.ocr_file(tmp_path / "missing.jpg")


@pytest.mark.asyncio
async def test_a_provider_failure_is_wrapped(service, photo):
    FakeAsyncHttpClient.response = FakeHttpResponse(error=ValueError("bad response"))

    with pytest.raises(RuntimeError, match="Paddle OCR failed"):
        await service.ocr_file(photo)
