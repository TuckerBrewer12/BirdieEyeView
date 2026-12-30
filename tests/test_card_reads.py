import asyncio
from types import SimpleNamespace

import pytest

from api.dependencies import get_db, get_optional_current_user
from api.routers import scan
from services.card_reads import CardReads
from tests.test_scan_assembly import _load_hmb_markdown
from tests.test_scan_report_routes import client_for, image_bytes

CARD = "| Hole | 1 |"


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "card.jpg"
    path.write_bytes(b"photo")
    return path


class Reader:
    def __init__(self, *answers):
        self.answers = list(answers) or [CARD]
        self.calls = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.release.set()

    async def __call__(self, diagnostics):
        self.calls += 1
        self.started.set()
        answer = self.answers[min(self.calls, len(self.answers)) - 1]
        diagnostics.append("merged")
        await self.release.wait()
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.mark.asyncio
async def test_the_same_photo_is_read_once_and_every_caller_gets_its_notes(photo, tmp_path):
    reads, reader = CardReads(), Reader()
    first, second = [], []
    assert await reads.read(photo, reader, first) == CARD
    copy = tmp_path / "again.jpg"
    copy.write_bytes(photo.read_bytes())
    assert await reads.read(copy, reader, second) == CARD
    assert (reader.calls, first, second) == (1, ["merged"], ["merged"])

    other = tmp_path / "other.jpg"
    other.write_bytes(b"another photo")
    await reads.read(other, reader, [])
    assert reader.calls == 2


@pytest.mark.asyncio
async def test_a_retry_joins_a_read_still_running_even_after_the_first_caller_is_gone(photo):
    reads, reader = CardReads(), Reader()
    reader.release.clear()
    first = asyncio.create_task(reads.read(photo, reader, []))
    await reader.started.wait()
    first.cancel()
    retry = asyncio.create_task(reads.read(photo, reader, []))
    await asyncio.sleep(0.05)
    reader.release.set()
    assert await retry == CARD
    assert reader.calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [RuntimeError("Mistral OCR failed"), "", " \n"])
async def test_a_failed_or_blank_read_is_tried_again(photo, bad):
    reads, reader = CardReads(), Reader(bad, CARD)
    if isinstance(bad, Exception):
        with pytest.raises(RuntimeError):
            await reads.read(photo, reader, [])
    else:
        assert await reads.read(photo, reader, []) == bad
    assert await reads.read(photo, reader, []) == CARD
    assert reader.calls == 2


@pytest.mark.asyncio
async def test_a_read_is_let_go_once_its_text_comes_back_or_time_runs_out(photo):
    reads, reader = CardReads(keep_seconds=0.05), Reader(f"{CARD}\n| Par | 4 |")
    text = await reads.read(photo, reader, [])
    reads.forget(text.replace("\n", "\r\n"))
    await reads.read(photo, reader, [])
    assert reader.calls == 2
    await asyncio.sleep(0.1)
    await reads.read(photo, reader, [])
    assert reader.calls == 3


@pytest.mark.asyncio
async def test_only_the_latest_reads_are_kept(tmp_path):
    reads, reader = CardReads(most=2), Reader()
    photos = [tmp_path / f"{n}.jpg" for n in range(3)]
    for n, path in enumerate(photos):
        path.write_bytes(bytes([n]))
        await reads.read(path, reader, [])
    await reads.read(photos[2], reader, [])
    assert reader.calls == 3
    await reads.read(photos[0], reader, [])
    assert reader.calls == 4


def test_a_card_whose_text_never_arrived_is_scanned_without_a_second_read(monkeypatch):
    client = client_for()
    client.app.dependency_overrides[get_db] = lambda: SimpleNamespace()
    client.app.dependency_overrides[get_optional_current_user] = lambda: None
    calls = []

    async def read_scorecard(_path, _diagnostics):
        calls.append(1)
        return _load_hmb_markdown()

    monkeypatch.setattr(scan, "read_scorecard", read_scorecard)
    card = {"file": ("card.png", image_bytes(), "image/png")}

    text = client.post("/api/scan/ocr", files=card).json()["ocr_text"]
    without_text = client.post("/api/scan/extract", files=card)
    assert len(calls) == 1
    with_text = client.post("/api/scan/extract", files=card, data={"ocr_text": text})
    assert (without_text.status_code, with_text.status_code) == (200, 200)

    assert client.post("/api/scan/ocr", files=card).status_code == 200
    assert len(calls) == 2
