import asyncio
import hashlib
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Dict, List

KEEP_SECONDS = 600.0
READS_KEPT = 50

ReadCard = Callable[[List[str]], Awaitable[str]]


@dataclass(frozen=True)
class CardRead:
    text: str
    diagnostics: List[str] = field(default_factory=list)


def _photo_key(photo: Path) -> str:
    with open(photo, "rb") as contents:
        return hashlib.file_digest(contents, "sha256").hexdigest()


class CardReads:
    def __init__(self, *, keep_seconds: float = KEEP_SECONDS, most: int = READS_KEPT):
        self._keep_seconds = keep_seconds
        self._most = most
        self._running: Dict[str, "asyncio.Task[CardRead]"] = {}
        self._kept: "OrderedDict[str, CardRead]" = OrderedDict()

    async def read(self, photo: Path, read_card: ReadCard, diagnostics: List[str]) -> str:
        key = await asyncio.to_thread(_photo_key, photo)
        found = self._kept.get(key)
        if found is None:
            running = self._running.get(key)
            if running is None:
                running = self._running[key] = asyncio.create_task(self._run(key, read_card))
            found = await asyncio.shield(running)
        diagnostics.extend(found.diagnostics)
        return found.text

    def forget(self, text: str) -> None:
        text = text.replace("\r\n", "\n")
        for key in [key for key, kept in self._kept.items() if kept.text == text]:
            del self._kept[key]

    async def _run(self, key: str, read_card: ReadCard) -> CardRead:
        try:
            diagnostics: List[str] = []
            done = CardRead(await read_card(diagnostics), diagnostics)
            if done.text.strip():
                self._keep(key, done)
            return done
        finally:
            del self._running[key]

    def _keep(self, key: str, done: CardRead) -> None:
        self._kept[key] = done
        while len(self._kept) > self._most:
            self._kept.popitem(last=False)
        asyncio.get_running_loop().call_later(self._keep_seconds, self._expire, key, done)

    def _expire(self, key: str, done: CardRead) -> None:
        if self._kept.get(key) is done:
            del self._kept[key]
