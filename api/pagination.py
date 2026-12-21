import base64
import binascii
import json
from typing import Optional

from fastapi import HTTPException, Query

from api.messages import INVALID_CURSOR


class PageCursor:
    def __init__(
        self,
        limit: int = Query(50, ge=1, le=500),
        cursor: Optional[str] = Query(None, max_length=200),
    ):
        self.limit = limit
        self.offset = _decode(cursor) if cursor else 0

    def page(self, fetched: list, items: list) -> dict:
        more = len(fetched) > self.limit
        return {"items": items, "next_cursor": _encode(self.offset + self.limit) if more else None}


def _encode(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode().rstrip("=")


def _decode(cursor: str) -> int:
    try:
        offset = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))["o"]
    except (binascii.Error, ValueError, TypeError, KeyError):
        raise HTTPException(422, INVALID_CURSOR) from None
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise HTTPException(422, INVALID_CURSOR)
    return offset
