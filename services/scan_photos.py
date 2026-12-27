from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence, Tuple

from models.hole_layout import BACK_NINE, FRONT_NINE
from services.scorecard_sections import NEXT_PHOTO, printed_nines

PairReason = Literal["HOLE_NUMBERS_NOT_FOUND", "TOO_MANY_HOLES", "TWO_FRONT_NINES", "TWO_BACK_NINES"]
BOTH_PHOTOS = (1, 2)
_FRONT, _BACK = FRONT_NINE[0], BACK_NINE[0]


class PhotosDontPair(Exception):
    def __init__(self, reason: PairReason, photos: Sequence[int]):
        super().__init__(reason)
        self.reason: PairReason = reason
        self.photos = tuple(photos)


@dataclass(frozen=True)
class JoinedPhotos:
    text: str
    front: int

    def showing(self, holes: Sequence[int]) -> Tuple[int, ...]:
        back = 2 if self.front == 1 else 1
        photos = {self.front if hole in FRONT_NINE else back for hole in holes}
        return tuple(sorted(photos)) or BOTH_PHOTOS


def without_photo_marker(text: str) -> str:
    if NEXT_PHOTO not in text:
        return text
    return "\n".join(line for line in text.splitlines() if line.strip() != NEXT_PHOTO)


def join_photos(first: str, second: str) -> JoinedPhotos:
    texts = [without_photo_marker(text) for text in (first, second)]
    sides = [list(printed_nines(text.splitlines())) for text in texts]
    unread = [photo for photo, nines in zip(BOTH_PHOTOS, sides) if not nines]
    if unread:
        raise PhotosDontPair("HOLE_NUMBERS_NOT_FOUND", unread)
    if any(len(nines) > 1 for nines in sides):
        raise PhotosDontPair("TOO_MANY_HOLES", BOTH_PHOTOS)
    if sides[0] == sides[1]:
        raise PhotosDontPair("TWO_FRONT_NINES" if sides[0] == [_FRONT] else "TWO_BACK_NINES", BOTH_PHOTOS)
    front = 1 if sides[0] == [_FRONT] else 2
    front_text, back_text = texts if front == 1 else reversed(texts)
    return JoinedPhotos(f"{front_text}\n\n{NEXT_PHOTO}\n\n{back_text}", front)
