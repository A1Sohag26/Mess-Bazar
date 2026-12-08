import hmac
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import HTTPException, Request, status

from config.settings import settings


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_admin_token(username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": username, "role": "admin", "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_admin_token(token: str) -> bool:
    """সরাসরি ADMIN_TOKEN অথবা JWT টোকেন নিরাপদভাবে যাচাই করে"""
    if not token or not token.strip():
        return False

    clean_token = token.strip()
    expected_token = (getattr(settings, "ADMIN_TOKEN", "") or "").strip()

    # UTF-8 এনকোড করে তুলনা করলে বাংলা বা ইমোজি অক্ষর এলেও সার্ভার ক্র্যাশ করবে না
    if expected_token and hmac.compare_digest(
        clean_token.encode("utf-8"),
        expected_token.encode("utf-8"),
    ):
        return True

    try:
        payload = jwt.decode(clean_token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return payload.get("role") == "admin" and bool(payload.get("sub"))
    except jwt.PyJWTError:
        return False


class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.request_logs: dict[str, list[float]] = defaultdict(list)

    def _cleanup_stale_keys(self, window_start: float) -> None:
        """মেমোরি (RAM) পরিষ্কার রাখতে পুরনো নিষ্ক্রিয় আইপিগুলো মুছে ফেলে"""
        stale_keys = [
            k for k, timestamps in self.request_logs.items()
            if not timestamps or timestamps[-1] <= window_start
        ]
        for k in stale_keys:
            del self.request_logs[k]

    def is_allowed(self, key: str) -> bool:
        now = time.time()
        window_start = now - self.window_seconds

        if len(self.request_logs) > 2000:
            self._cleanup_stale_keys(window_start)

        valid_timestamps = [ts for ts in self.request_logs.get(key, []) if ts > window_start]
        if len(valid_timestamps) >= self.max_requests:
            self.request_logs[key] = valid_timestamps
            return False

        valid_timestamps.append(now)
        self.request_logs[key] = valid_timestamps
        return True


chat_rate_limiter = RateLimiter(
    max_requests=settings.RATE_LIMIT_MAX_REQUESTS,
    window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
)
review_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)


def check_rate_limit(key: str) -> None:
    if not review_rate_limiter.is_allowed(key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="অতিরিক্ত অনুরোধ পাঠানো হয়েছে। অনুগ্রহ করে ১ মিনিট পর আবার চেষ্টা করুন।",
        )


async def check_chat_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    if not chat_rate_limiter.is_allowed(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="অতিরিক্ত মেসেজ পাঠানো হয়েছে। অনুগ্রহ করে ১ মিনিট পর আবার চেষ্টা করুন।",
        )