from config import env_bool, env_str


def is_prod_like_runtime() -> bool:
    app_env = env_str("APP_ENV", "development").strip().lower()
    if app_env in {"production", "prod", "staging"}:
        return True
    return bool(env_str("RAILWAY_ENVIRONMENT_ID"))


def get_access_token_cookie_name() -> str:
    return env_str("ACCESS_TOKEN_COOKIE_NAME", "golf_access_token")


def get_cookie_secure_flag() -> bool:
    return env_bool("AUTH_COOKIE_SECURE", is_prod_like_runtime())


def get_cookie_samesite() -> str:
    # "none" in production: Lax blocks cross-site fetch and causes "Not authenticated" on mobile Safari after login.
    default = "none" if is_prod_like_runtime() else "lax"
    raw = env_str("AUTH_COOKIE_SAMESITE", default).strip().lower()
    if raw in {"lax", "strict", "none"}:
        return raw
    return default
