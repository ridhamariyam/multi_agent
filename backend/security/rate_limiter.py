# Sliding window rate limiter: 10 req/min per IP, backed by Redis sorted sets.
import time
import structlog
import redis as sync_redis

from config import settings

logger = structlog.get_logger(__name__)

_WINDOW_SECONDS = 60
_MAX_REQUESTS = 10

_redis_client: sync_redis.Redis | None = None


def _get_redis() -> sync_redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = sync_redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


def is_allowed(client_ip: str, max_requests: int = _MAX_REQUESTS) -> bool:
    r = _get_redis()
    key = f"rate:{client_ip}"
    now = time.time()
    window_start = now - _WINDOW_SECONDS

    pipe = r.pipeline()
    pipe.zremrangebyscore(key, 0, window_start)   # prune old entries
    pipe.zadd(key, {f"{now:.6f}": now})            # record this request
    pipe.zcard(key)                                 # count in window
    pipe.expire(key, _WINDOW_SECONDS + 5)           # TTL cleanup
    results = pipe.execute()

    count = results[2]
    allowed = count <= max_requests

    if not allowed:
        logger.warning("rate_limit_exceeded", client_ip=client_ip, count=count, window_s=_WINDOW_SECONDS)

    return allowed
