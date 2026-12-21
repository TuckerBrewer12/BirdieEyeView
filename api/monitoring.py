import logging
import re
from typing import Literal

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger_for_sentry_logs

from api.auth_utils import is_prod_like_runtime
from api.request_context import REQUEST_ID_TAG, NO_REQUEST, current_request_id
from config import env_float, env_str

# Sentry 2.x keeps query strings and Referer URLs even without PII; email links carry tokens there.
URL_HEADERS = {"referer"}
QUERY_FIELDS = ("http.query", "http.fragment")
SCAN_PATH_PREFIX = "/api/scan/"
SCAN_OUTCOME_TAG = "scan.outcome"
SCAN_FAILURE_CATEGORY_TAG = "scan.failure_category"
SCAN_FAILURE_STAGE_TAG = "scan.failure_stage"
RAW_URL_LOGGERS = ("uvicorn.access", "httpx", "httpcore")
PERSONAL_LOG_FIELDS = ("ip", "ua", "filename", "email")
REDACTED = "[redacted]"
PARAMETER_PREFIX = "sentry.message.parameter."
_PLACEHOLDER = re.compile(r"%(?:\([^)]*\))?[-#0 +]*(?:\*|\d+)?(?:\.(?:\*|\d+))?[diouxXeEfFgGcrsa%]")
_PERSONAL_FIELD_BEFORE = re.compile(r"\b(?:" + "|".join(PERSONAL_LOG_FIELDS) + r")=$")


def _drop_query(data) -> None:
    if isinstance(data, dict):
        for field in QUERY_FIELDS:
            data.pop(field, None)


def without_url_secrets(event, _hint):
    request = event.get("request") or {}
    request.pop("query_string", None)
    if isinstance(request.get("url"), str):
        request["url"] = request["url"].split("?", 1)[0]
    headers = request.get("headers")
    if isinstance(headers, dict):
        for name in [name for name in headers if name.lower() in URL_HEADERS]:
            del headers[name]
    for crumb in (event.get("breadcrumbs") or {}).get("values", []):
        _drop_query(crumb.get("data"))
    for span in event.get("spans") or []:
        _drop_query(span.get("data"))
    return event


def personal_parameter_positions(template: str) -> set[int]:
    positions, index = set(), 0
    for match in _PLACEHOLDER.finditer(template):
        if match.group() == "%%":
            continue
        if _PERSONAL_FIELD_BEFORE.search(template[: match.start()]):
            positions.add(index)
        index += 1
    return positions


def redact_parameters(template: str, params: list) -> tuple[list, str | None]:
    positions = personal_parameter_positions(template)
    if not positions:
        return params, None
    redacted = [REDACTED if i in positions else value for i, value in enumerate(params)]
    try:
        return redacted, template % tuple(redacted)
    except (TypeError, ValueError):
        return redacted, None


def without_personal_log_fields(log, _hint):
    attributes = log.setdefault("attributes", {})
    template = attributes.get("sentry.message.template")
    if isinstance(template, str):
        keys = sorted(
            (key for key in attributes if key.startswith(PARAMETER_PREFIX) and key[len(PARAMETER_PREFIX):].isdigit()),
            key=lambda key: int(key[len(PARAMETER_PREFIX):]),
        )
        redacted, body = redact_parameters(template, [attributes[key] for key in keys])
        for key, value in zip(keys, redacted):
            attributes[key] = value
        if body is not None:
            log["body"] = body
    request_id = current_request_id()
    if request_id != NO_REQUEST:
        attributes[REQUEST_ID_TAG] = request_id
    return log


def _redact_logentry(event) -> None:
    entry = event.get("logentry")
    if not isinstance(entry, dict) or not isinstance(entry.get("message"), str):
        return
    redacted, formatted = redact_parameters(entry["message"], list(entry.get("params") or []))
    entry["params"] = redacted
    if formatted is not None:
        entry["formatted"] = formatted


def is_plain_error_log(event) -> bool:
    return event.get("logger") is not None and "logentry" in event and not event.get("exception")


def scrubbed_event(event, hint):
    if is_plain_error_log(event):
        return None
    _redact_logentry(event)
    return without_url_secrets(event, hint)


def record_scan_outcome(outcome: Literal["passed", "failed"]) -> None:
    sentry_sdk.set_tag(SCAN_OUTCOME_TAG, outcome)


def record_scan_failure(category: str, stage: str) -> None:
    sentry_sdk.set_tag(SCAN_FAILURE_CATEGORY_TAG, category)
    sentry_sdk.set_tag(SCAN_FAILURE_STAGE_TAG, stage)


def scan_aware_sampler(default_rate: float):
    def sample(context) -> float:
        path = (context.get("asgi_scope") or {}).get("path") or ""
        if path.startswith(SCAN_PATH_PREFIX):
            return 1.0
        parent = context.get("parent_sampled")
        return default_rate if parent is None else float(parent)

    return sample


def init_monitoring(transport=None) -> None:
    dsn = env_str("SENTRY_DSN").strip()
    if not dsn:
        return
    sentry_sdk.init(
        dsn=dsn,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        environment=env_str("APP_ENV") or env_str("RAILWAY_ENVIRONMENT_NAME") or "development",
        release=env_str("RAILWAY_GIT_COMMIT_SHA") or None,
        traces_sampler=scan_aware_sampler(
            env_float("SENTRY_TRACES_SAMPLE_RATE", 0.1 if is_prod_like_runtime() else 1.0)
        ),
        enable_logs=True,
        before_send_log=without_personal_log_fields,
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR, sentry_logs_level=logging.INFO)],
        before_send=scrubbed_event,
        before_send_transaction=without_url_secrets,
        transport=transport,
        _experiments={"agent_setup_complete": True},
    )
    for name in RAW_URL_LOGGERS:
        ignore_logger_for_sentry_logs(name)
