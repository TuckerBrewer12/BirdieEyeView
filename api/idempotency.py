import asyncio
import hashlib
import json
from typing import Any, AsyncIterator, Optional

from fastapi import Depends, Header, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from api.dependencies import get_current_user, get_db
from api.messages import IDEMPOTENCY_KEY_IN_USE, IDEMPOTENCY_KEY_REUSED
from database.db_manager import DatabaseManager
from models import User


class StoredReply(Exception):
    def __init__(self, status_code: int, body: str):
        self.status_code = status_code
        self.body = body

    def response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status_code, content=json.loads(self.body), headers={"Idempotent-Replayed": "true"}
        )


class IdempotentCreate:
    def __init__(self, db: DatabaseManager, user_id: str, key: str, created_id: Optional[str] = None):
        self._db = db
        self._user_id = user_id
        self._key = key
        self.created_id = created_id

    async def created(self, created_id: str) -> None:
        await self._db.idempotency_keys.keep(self._user_id, self._key, created_id)
        self.created_id = created_id

    async def reply(self, status_code: int, body: Any) -> Any:
        await self._db.idempotency_keys.finish(self._user_id, self._key, status_code, jsonable_encoder(body))
        return body


def _request_hash(signed: bytes) -> str:
    return hashlib.sha256(signed).hexdigest()


async def idempotent_create(
    request: Request,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
) -> AsyncIterator[IdempotentCreate]:
    signed = f"{request.method} {request.url.path}\n".encode() + await request.body()
    digest = await asyncio.to_thread(_request_hash, signed)
    user_id = str(user.id)
    stored = await db.idempotency_keys.claim(user_id, idempotency_key, digest)
    if stored is not None:
        if stored["request_hash"] != digest:
            raise HTTPException(422, IDEMPOTENCY_KEY_REUSED)
        if stored["status_code"] is not None:
            raise StoredReply(stored["status_code"], stored["response"])
        if stored["created_id"] is None:
            raise HTTPException(409, IDEMPOTENCY_KEY_IN_USE)
    create = IdempotentCreate(db, user_id, idempotency_key, None if stored is None else str(stored["created_id"]))
    try:
        yield create
    finally:
        if create.created_id is None:
            await db.idempotency_keys.release(user_id, idempotency_key)

