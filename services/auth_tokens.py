import asyncio
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Optional

import bcrypt
import jwt

from config import env_int, env_str

ALGORITHM = "HS256"
REQUIRED_CLAIMS = ["exp", "iat", "sub", "iss", "aud", "jti"]


def get_secret_key() -> str:
    key = env_str("SECRET_KEY")
    if not key:
        raise EnvironmentError("SECRET_KEY environment variable is not set")
    return key


def get_jwt_issuer() -> str:
    return env_str("JWT_ISSUER", "scanscorecards-api")


def get_jwt_audience() -> str:
    return env_str("JWT_AUDIENCE", "scanscorecards-users")


def get_access_token_expiry_seconds() -> int:
    minutes = max(env_int("ACCESS_TOKEN_EXPIRE_MINUTES", 60 * 24 * 30), 5)
    return minutes * 60


def get_email_verification_ttl_minutes() -> int:
    return max(env_int("EMAIL_VERIFICATION_TTL_MINUTES", 60 * 24), 5)


def get_password_reset_ttl_minutes() -> int:
    return max(env_int("PASSWORD_RESET_TTL_MINUTES", 30), 5)


def hash_password(plain: str) -> str:
    rounds = max(env_int("BCRYPT_ROUNDS", 12), 12)
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt(rounds=rounds)).decode()


def verify_password(plain: str, hashed: str) -> bool:
    if not plain or not hashed:
        return False
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except ValueError:
        return False


async def hash_password_async(plain: str) -> str:
    return await asyncio.to_thread(hash_password, plain)


async def verify_password_async(plain: str, hashed: str) -> bool:
    return await asyncio.to_thread(verify_password, plain, hashed)


@dataclass(frozen=True)
class AccessToken:
    token: str
    jti: str
    expires_at: datetime


def create_access_token(user_id: str) -> AccessToken:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(seconds=get_access_token_expiry_seconds())
    jti = str(uuid.uuid4())
    payload = {
        "sub": user_id,
        "exp": expire,
        "iat": now,
        "iss": get_jwt_issuer(),
        "aud": get_jwt_audience(),
        "jti": jti,
    }
    return AccessToken(jwt.encode(payload, get_secret_key(), algorithm=ALGORITHM), jti, expire)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(
            token,
            get_secret_key(),
            algorithms=[ALGORITHM],
            audience=get_jwt_audience(),
            issuer=get_jwt_issuer(),
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.PyJWTError:
        return None


def generate_one_time_token() -> str:
    return secrets.token_urlsafe(32)


def hash_one_time_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()
