"""Small in-process sliding-window limiter for authentication endpoints."""

import hashlib
import threading
import time
from collections import deque


class SlidingWindowLimiter:
    """线程安全限流器。在多个工作进程之间使用共享存储（例如 Redis）。"""
    def __init__(self, max_keys: int = 10_000):
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._max_keys = max_keys

    def consume(self, key: str, limit: int, window_seconds: int) -> int:
        """记录一次尝试；返回重试等待秒数，允许重试时返回 0。"""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            events = self._events.get(key)
            if events is None:
                if len(self._events) >= self._max_keys:
                    self._prune_all(cutoff)
                if len(self._events) >= self._max_keys:
                    return window_seconds
                events = self._events[key] = deque()

            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return max(1, int(events[0] + window_seconds - now + 0.999))
            events.append(now)
            return 0

    def _prune_all(self, cutoff: float) -> None:
        expired = []
        for key, events in self._events.items():
            while events and events[0] <= cutoff:
                events.popleft()
            if not events:
                expired.append(key)
        for key in expired:
            del self._events[key]


auth_rate_limiter = SlidingWindowLimiter()


def username_rate_key(username: str) -> str:
    """避免在限流器内存或诊断信息中保留原始账户名。"""
    normalized = username.strip().casefold().encode("utf-8")
    digest = hashlib.sha256(normalized).hexdigest()
    return f"auth:login:user:{digest}"
