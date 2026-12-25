import zlib
from collections import OrderedDict
from typing import Any, Hashable, Optional, Tuple

from pydantic_core import to_json

ANSWER_BYTES_KEPT = 16_000_000
BYTES_AROUND_EACH_ANSWER = 1_000


class AnswerCache:
    def __init__(self, bytes_kept: int = ANSWER_BYTES_KEPT):
        self._bytes_kept = bytes_kept
        self._size = 0
        self._kept: "OrderedDict[Tuple[str, Hashable], Tuple[Hashable, bytes]]" = OrderedDict()

    def get(self, user_id: str, question: Hashable, version: Hashable) -> Optional[bytes]:
        kept = self._kept.get((user_id, question))
        if kept is None or kept[0] != version:
            return None
        self._kept.move_to_end((user_id, question))
        return zlib.decompress(kept[1])

    def keep(self, user_id: str, question: Hashable, version: Hashable, answer: Any) -> None:
        replaced = self._kept.pop((user_id, question), None)
        if replaced is not None:
            self._size -= _size(replaced[1])
        packed = zlib.compress(to_json(answer, by_alias=True, inf_nan_mode="null"))
        self._kept[(user_id, question)] = (version, packed)
        self._size += _size(packed)
        while self._size > self._bytes_kept:
            _, (_, dropped) = self._kept.popitem(last=False)
            self._size -= _size(dropped)


def _size(packed: bytes) -> int:
    return len(packed) + BYTES_AROUND_EACH_ANSWER
