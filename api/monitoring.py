import os

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from api.auth_utils import is_prod_like_runtime
from config import env_float

# Sentry 2.x keeps query strings and Referer URLs even without PII; email links carry tokens there.
URL_HEADERS = {"referer"}
QUERY_FIELDS = ("http.query", "http.fragment")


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


def init_monitoring(transport=None) -> None:
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return
    sentry_sdk.init(
        dsn=dsn,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        environment=os.environ.get("APP_ENV") or os.environ.get("RAILWAY_ENVIRONMENT_NAME") or "development",
        release=os.environ.get("RAILWAY_GIT_COMMIT_SHA") or None,
        traces_sample_rate=env_float("SENTRY_TRACES_SAMPLE_RATE", 0.1 if is_prod_like_runtime() else 1.0),
        integrations=[LoggingIntegration(level=None, event_level=None)],
        before_send=without_url_secrets,
        before_send_transaction=without_url_secrets,
        transport=transport,
    )
