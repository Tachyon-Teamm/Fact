"""Per-IP hourly rate limiting."""

import os
import threading
import time
from collections import defaultdict

from backend.common.config import load


def max_per_hour() -> int:
    return int(load("limits")["per_ip_checks_per_hour"])


def _hour() -> str:
    return time.strftime("%Y%m%d%H", time.gmtime())


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._d: dict[str, int] = defaultdict(int)
        self._lock = threading.Lock()

    def allow(self, ip: str) -> bool:
        if os.environ.get("FC_LOCAL") or max_per_hour() <= 0:
            return True  # local demo, or limit 0 = unlimited
        key = f"rate#{ip}#{_hour()}"
        with self._lock:
            self._d[key] += 1
            return self._d[key] <= max_per_hour()


class DynamoRateLimiter:
    def allow(self, ip: str) -> bool:
        if max_per_hour() <= 0:
            return True  # 0 = unlimited
        from backend.api.jobs import _table

        r = _table().update_item(
            Key={"pk": f"rate#{ip}#{_hour()}"},
            UpdateExpression="ADD n :one SET #t = :ttl",
            ExpressionAttributeNames={"#t": "ttl"},
            ExpressionAttributeValues={":one": 1, ":ttl": int(time.time()) + 7200},
            ReturnValues="UPDATED_NEW",
        )
        return int(r["Attributes"]["n"]) <= max_per_hour()


_limiter = None


def get_limiter():
    global _limiter
    if _limiter is None:
        _limiter = DynamoRateLimiter() if os.environ.get("STORE") == "dynamo" else MemoryRateLimiter()
    return _limiter


def reset() -> None:
    global _limiter
    _limiter = None
