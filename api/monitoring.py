import ipaddress
import logging
import re
from threading import Lock
from time import monotonic
from typing import Literal

import sentry_sdk
from botocore.exceptions import ClientError
from fastapi.exceptions import ValidationException
from pydantic import ValidationError
from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger_for_sentry_logs
from sentry_sdk.integrations.starlette import StarletteIntegration

from api.auth_utils import is_prod_like_runtime
from config import env_float, env_str

# Sentry 2.x keeps query strings and Referer URLs even without PII; email links carry tokens there.
URL_HEADERS = {"referer"}
QUERY_FIELDS = ("http.query", "http.fragment")
SCAN_PATH_PREFIX = "/api/scan/"
SCAN_OUTCOME_TAG = "scan.outcome"
RAW_URL_LOGGERS = ("uvicorn.access", "httpx", "httpcore")
MASKED_IP = "[ip]"
PARAMETER_PREFIX = "sentry.message.parameter."
OUTAGE_REPORT_SECONDS = 3600
QUOTED_VALUES = (
    (re.compile(r"\nDETAIL:.*", re.DOTALL), ""),
    (re.compile(r"(invalid input (?:for query argument|syntax for type)[^:]*): .*"), r"\1: [removed]"),
    (re.compile(r"(https?://[^\s'\"?]+)\?[^\s'\"]*"), r"\1"),
)

VALIDATION_TEXT = re.compile(r"\d+ validation errors?\b")
VALIDATION_REMOVED = "validation error [details removed]"
LOCATION_PREFIXES = ("response", "body", "query", "path")

_last_outage_report: dict[str, float] = {}
_outage_lock = Lock()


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


def is_ip_address(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def masked_ip_message(template: str, params: list) -> tuple[list, str | None]:
    masked = [MASKED_IP if is_ip_address(value) else value for value in params]
    if masked == params:
        return params, None
    try:
        return masked, template % tuple(masked)
    except (TypeError, ValueError):
        return masked, template


def without_ip_addresses(log, _hint):
    attributes = log.get("attributes") or {}
    keys = sorted(
        (key for key in attributes if key.startswith(PARAMETER_PREFIX) and key.removeprefix(PARAMETER_PREFIX).isdigit()),
        key=lambda key: int(key.removeprefix(PARAMETER_PREFIX)),
    )
    masked, body = masked_ip_message(str(attributes.get("sentry.message.template", "")), [attributes[k] for k in keys])
    if body is not None:
        attributes.update(zip(keys, masked))
        log["body"] = body
    return log


def _failed_field(location) -> str:
    kept = []
    for part in location:
        kept.append(str(part))
        if part not in LOCATION_PREFIXES and not isinstance(part, int):
            break
    return ".".join(kept)


def _validation_summaries(error: BaseException | None) -> dict[str, str]:
    summaries, seen, waiting = {}, set(), [error]
    while waiting:
        current = waiting.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        waiting += [current.__cause__, current.__context__, *getattr(current, "exceptions", ())]
        if isinstance(current, (ValidationError, ValidationException)):
            fields = ", ".join(f"{_failed_field(item['loc'])} ({item['type']})" for item in current.errors())
            summaries[str(current)] = f"validation error: {fields}"
    return summaries


def without_quoted_values(text: str) -> str:
    for pattern, replacement in QUOTED_VALUES:
        text = pattern.sub(replacement, text)
    return text


def is_plain_error_log(event) -> bool:
    return event.get("logger") is not None and "logentry" in event and not event.get("exception")


def scrubbed_event(event, hint):
    if is_plain_error_log(event):
        return None
    entry = event.get("logentry") or {}
    entry["params"], formatted = masked_ip_message(str(entry.get("message", "")), list(entry.get("params") or []))
    if formatted is not None:
        entry["formatted"] = formatted
    summaries = _validation_summaries((hint.get("exc_info") or (None, None))[1])
    for error in (event.get("exception") or {}).get("values") or []:
        text = str(error.get("value") or "")
        if VALIDATION_TEXT.search(text):
            error["value"] = summaries.get(text, VALIDATION_REMOVED)
        else:
            error["value"] = without_quoted_values(text)
    return without_url_secrets(event, hint)


def record_scan_outcome(outcome: Literal["passed", "failed", "choose_player"]) -> None:
    sentry_sdk.set_tag(SCAN_OUTCOME_TAG, outcome)


def record_scan_failure(category: str, stage: str) -> None:
    sentry_sdk.set_tags({"scan.failure_category": category, "scan.failure_stage": stage})


def report_outage(provider: str, error: Exception) -> None:
    with _outage_lock:
        now, last = monotonic(), _last_outage_report.get(provider)
        if last is not None and now - last < OUTAGE_REPORT_SECONDS:
            return
        _last_outage_report[provider] = now
    sentry_sdk.capture_exception(error)


def record_unsaved_report(cause: BaseException | None) -> None:
    name = type(cause).__name__
    if isinstance(cause, ClientError):
        name = f"{name} {cause.response.get('Error', {}).get('Code')}"
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("scan_report.error", name)
        scope.fingerprint = ["scan-report-not-saved", name]
        scope.capture_message("Scan report not saved", level="error")


def scan_step(step: str):
    return sentry_sdk.start_span(op="scan.step", name=f"scan.{step}")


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
        before_send_log=without_ip_addresses,
        integrations=[
            LoggingIntegration(level=None, event_level=logging.ERROR, sentry_logs_level=logging.INFO),
            StarletteIntegration(failed_request_status_codes=set()),
        ],
        before_send=scrubbed_event,
        before_send_transaction=without_url_secrets,
        transport=transport,
        _experiments={"agent_setup_complete": True},
    )
    for name in RAW_URL_LOGGERS:
        ignore_logger_for_sentry_logs(name)
