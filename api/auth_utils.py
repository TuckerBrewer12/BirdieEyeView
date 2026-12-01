import os

from config import env_bool


def _is_prod_like_runtime() -> bool:
    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    if app_env in {"production", "prod", "staging"}:
        return True
    return bool(os.environ.get("RAILWAY_ENVIRONMENT_ID"))


def get_access_token_cookie_name() -> str:
    return os.environ.get("ACCESS_TOKEN_COOKIE_NAME", "golf_access_token")


def get_cookie_secure_flag() -> bool:
    return env_bool("AUTH_COOKIE_SECURE", _is_prod_like_runtime())


def get_cookie_samesite() -> str:
    # "none" in production: Lax blocks cross-site fetch and causes "Not authenticated" on mobile Safari after login.
    default = "none" if _is_prod_like_runtime() else "lax"
    raw = os.environ.get("AUTH_COOKIE_SAMESITE", default).strip().lower()
    if raw in {"lax", "strict", "none"}:
        return raw
    return default
