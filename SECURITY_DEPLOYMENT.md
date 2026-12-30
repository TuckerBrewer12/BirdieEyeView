# Secure Deployment Checklist

This app now includes runtime security controls, but infra hardening still matters.

## 1) Enforce HTTPS

- Terminate TLS at your load balancer/reverse proxy.
- Set:
  - `APP_ENV=production`
  - `ENFORCE_HTTPS=true`
  - `ALLOW_LOCAL_HTTP=false`
  - `AUTH_COOKIE_SECURE=true`
  - `AUTH_COOKIE_SAMESITE=lax` (or `strict` if UX allows)
- Set `ALLOWED_HOSTS` to your real API domains only (comma-separated).

## 2) Store Secrets Securely

- Do not commit `.env` files with secrets.
- Use a secret manager (AWS Secrets Manager, GCP Secret Manager, Vault, etc.).
- Inject secrets as environment variables at runtime.
- Rotate at least:
  - `SECRET_KEY`
  - `DATABASE_URL` credentials
  - `GOOGLE_API_KEY`
  - `MISTRAL_API_KEY`
  - `GOLFCOURSE_API_KEY`
- Run `bash scripts/security/scan_secrets.sh` before push.
- CI also enforces secret scanning via `.github/workflows/secret-scan.yml`.

## 3) Restrict Direct Database Exposure

- Keep DB in a private subnet/VPC network segment.
- Block public ingress (`0.0.0.0/0`) to DB port.
- Only allow app runtime security group/subnet to reach DB.
- Use private DB endpoint where possible.
- Runtime guardrails:
  - `REQUIRE_PRIVATE_DB_HOST=true`
  - `REQUIRE_DB_SSL=true`
  - `DB_HOST_ALLOWLIST` only when you intentionally use a non-private hostname.

## 4) Logging & Detection

The app logs:
- Authentication attempts (success/failure/rate-limit) with email fingerprinting.
- API errors and unhandled exceptions.
- Unusual traffic spikes and repeated auth failure patterns.

Error monitoring (Sentry, [monitoring.py](api/monitoring.py)) is on when `SENTRY_DSN` is set on the backend service, and off otherwise:
- Every unhandled exception, including a `DatabaseFaultError`, is reported once from the app-wide catch-all; 4xx answers are not.
- It sends the exception, stack trace with source lines, route, status, `environment` (`APP_ENV`, else Railway's environment name) and `release` (`RAILWAY_GIT_COMMIT_SHA`).
- It sends no request bodies, cookies or auth headers (filtered), user or IP, or local variables. Database breadcrumbs carry SQL text without parameter values.
- Log lines at INFO and above go to Sentry Logs. An ERROR line that carries an exception (`logger.exception`) also opens an issue; a plain error line stays a log, so a 500 opens one issue, not one per log line. Any log parameter that is an IP address is replaced with `[ip]` in both (`without_ip_addresses`, `scrubbed_event`). User agents stay, as Sentry keeps them by default. `uvicorn.access` and `httpx` lines stay out, because they carry raw query strings and outbound URLs.
- Every response carries `X-Request-ID` ([asgi-correlation-id](https://github.com/snok/asgi-correlation-id); a valid incoming UUID is kept). The same id is the `transaction_id` tag on Sentry events and the third field of each stdout log line. Sentry logs link to their request through the trace instead.
- No URL secrets: `without_url_secrets` drops query strings, trims URLs to their path and drops `Referer` from both error events and traces, and removes query fields from breadcrumbs and spans. Email links carry their token in the query string, and SDK 2.x keeps those even with personal data off.
- `SENTRY_TRACES_SAMPLE_RATE` sets the share of requests traced: 0.1 in production by default, 1.0 elsewhere.
- Sentry derives a rough location from the address that sends the event: on Railway that's the server, not the golfer.

The web app reports to Sentry ([monitoring.ts](frontend/src/platform/monitoring.ts)) when `VITE_SENTRY_DSN` is set at build time on the frontend service:
- Uncaught errors and React render errors, page loads and route changes (named by route, such as `/rounds/:roundId`), and `console.warn`/`console.error` lines as Sentry logs.
- Calls to the API carry `sentry-trace`/`baggage`, so a page's trace continues into the backend's.
- `release` is `RAILWAY_GIT_COMMIT_SHA` and `environment` is Railway's environment name, both read at build time, so the web app and the backend share a release.
- `VITE_SENTRY_TRACES_SAMPLE_RATE` sets the share of page loads traced (default 1.0). An API call from a traced page is traced on the backend too.
- It sends the signed-in user's id only. It sends no IP, cookies, headers, request or response bodies, and no query strings from page URLs, breadcrumbs or spans (`dataCollection`).
- With `SENTRY_AUTH_TOKEN` set on the frontend service (an org token with release and source map scopes), the build uploads source maps to `birdieeyeview-frontend`, links the release to its commit and records a deploy. The maps are never written to `dist`, so they are not served. An upload failure prints a warning and never fails the build.

Recommended:
- Ship logs to a central destination (CloudWatch/Datadog/ELK/SIEM).
- Alert on:
  - spikes in 401/403/429
  - spikes in 5xx
  - unusual request volume per IP

## 5) Abuse Protection / Bot Throttling

Rate limiting is enforced in three places:
- Login attempts (`/api/auth/login`) with lockout behavior.
- Account creation (`/api/auth/register`) with IP + email-fingerprint limits.
- Global API middleware limits (including stricter unauthenticated and scrape-heavy GET limits), and the scan quota on `POST /api/scan/ocr` and `/api/scan/extract` (`API_SCAN_LIMIT_*`: signed in, or the stricter anonymous quota the landing page's try-it uses).

The middleware treats a request as signed in only when its bearer token or session cookie is a token this API signed (valid signature, expiry, issuer and audience). A junk `Authorization` header on its own gets the anonymous limits.

Each sign-in has its own global and scrape-heavy limits, so golfers sharing one address, such as clubhouse Wi-Fi or a phone network, don't use up each other's. Two sign-ins of the same golfer count separately, and a stolen or signed-out token can't use up its owner's limit. `API_RATE_LIMIT_MAX_ADDRESS_REQUESTS` caps all signed-in requests from one address together. Signed-out, scan and bot limits stay per address.

The per-IP limits are keyed by the client IP (`client_ip` in `api/dependencies.py`); the per-email signup and auth limits use an email fingerprint instead. Behind a proxy, set `TRUST_PROXY_HEADERS=true` and `TRUSTED_PROXY_CIDRS` to the address range the proxy connects from; the IP is then read from `X-Forwarded-For` right to left, skipping trusted proxies, so a client can't choose its own. On Railway, check both settings: if trust is off and the app sees Railway's proxy as every request's peer, all visitors share one set of limits.

### Serving the API from the web app's address

Set `API_PROXY_URL` on the web service and it passes `/api/` on to the API, so browsers skip the second connection and the CORS preflights. Do it in this order:

1. On the API service, add the private network's range to `TRUSTED_PROXY_CIDRS`, with `TRUST_PROXY_HEADERS=true`. Without this, all visitors share one set of limits.
2. Make sure the API listens on the private network. Railway environments made before October 16, 2025 use IPv6 only there, and `--host 0.0.0.0` listens on IPv4 only.
3. On the web service, set `API_PROXY_URL=http://<api>.railway.internal:<port>`. Check that `/api/health` on the web app's address answers, and that the API's logs show visitors' addresses.
4. Remove `VITE_API_BASE_URL` from the web service and redeploy it. To go back, set it again.

The web server passes on the `X-Forwarded-For` it receives, which Railway's edge writes itself. Don't expose the web server without a proxy that does the same.

The limiters keep their counts in memory, per process. That's correct for the single uvicorn process the app runs as; running more processes or replicas would give each its own counts.

Key environment controls:
- `API_RATE_LIMIT_*`
- `API_SCRAPE_LIMIT_*`
- `API_BOT_LIMIT_*`
- `LOGIN_RATE_LIMIT_*`
- `REGISTER_RATE_LIMIT_*`
- `FORGOT_PASSWORD_RATE_LIMIT_*`
- `API_SCAN_LIMIT_*`, `TRUST_PROXY_HEADERS`, `TRUSTED_PROXY_CIDRS`

## 6) Baseline Production Environment

- `APP_ENV=production`
- `LOAD_DOTENV=false`
- `ENFORCE_HTTPS=true`
- `ALLOW_LOCAL_HTTP=false`
- `AUTH_COOKIE_SECURE=true`
- `REQUIRE_PRIVATE_DB_HOST=true`
- `REQUIRE_DB_SSL=true`
- `CORS_ALLOW_ORIGINS=https://your-frontend-domain`
- `ALLOWED_HOSTS=api.your-domain.com`
- `API_RATE_LIMIT_MAX_UNAUTH_REQUESTS=60` (or lower for public deployments)
