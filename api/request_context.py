import logging
import re
import uuid
from contextvars import ContextVar

import sentry_sdk
from fastapi import Request

REQUEST_ID_HEADER = "X-Request-ID"
REQUEST_ID_TAG = "request_id"
NO_REQUEST = "-"
_VALID_INCOMING_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
_request_id: ContextVar[str] = ContextVar("request_id", default=NO_REQUEST)


def current_request_id() -> str:
    return _request_id.get()


def bind_request_id(incoming: str | None) -> str:
    request_id = incoming if incoming and _VALID_INCOMING_ID.fullmatch(incoming) else uuid.uuid4().hex
    _request_id.set(request_id)
    sentry_sdk.set_tag(REQUEST_ID_TAG, request_id)
    return request_id


async def request_id_middleware(request: Request, call_next):
    request_id = bind_request_id(request.headers.get(REQUEST_ID_HEADER))
    response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response


class RequestIdLogFilter(logging.Filter):
    def filter(self, record):
        record.request_id = current_request_id()
        return True
