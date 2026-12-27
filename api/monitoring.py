import ipaddress
import logging
from typing import Literal

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger_for_sentry_logs

from api.auth_utils import is_prod_like_runtime
from config import env_float, env_str

# Sentry 2.x keeps query strings and Referer URLs even without PII; email links carry tokens there.
URL_HEADERS = {"referer"}
QUERY_FIELDS = ("http.query", "http.fragment")
SCAN_PATH_PREFIX = "/api/scan/"
SCAN_OUTCOME_TAG = "scan.outcome"
SCAN_PHOTOS_TAG = "scan.photos"
RAW_URL_LOGGERS = ("uvicorn.access", "httpx", "httpcore")
MASKED_IP = "[ip]"
PARAMETER_PREFIX = "sentry.message.parameter."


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


def is_plain_error_log(event) -> bool:
    return event.get("logger") is not None and "logentry" in event and not event.get("exception")


def scrubbed_event(event, hint):
    if is_plain_error_log(event):
        return None
    entry = event.get("logentry") or {}
    entry["params"], formatted = masked_ip_message(str(entry.get("message", "")), list(entry.get("params") or []))
    if formatted is not None:
        entry["formatted"] = formatted
    return without_url_secrets(event, hint)


def record_scan_outcome(outcome: Literal["passed", "failed", "choose_player"]) -> None:
    sentry_sdk.set_tag(SCAN_OUTCOME_TAG, outcome)


def record_scan_photos(count: int) -> None:
    sentry_sdk.set_tag(SCAN_PHOTOS_TAG, count)


def record_scan_failure(category: str, stage: str) -> None:
    sentry_sdk.set_tags({"scan.failure_category": category, "scan.failure_stage": stage})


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
        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR, sentry_logs_level=logging.INFO)],
        before_send=scrubbed_event,
        before_send_transaction=without_url_secrets,
        transport=transport,
        _experiments={"agent_setup_complete": True},
    )
    for name in RAW_URL_LOGGERS:
        ignore_logger_for_sentry_logs(name)
