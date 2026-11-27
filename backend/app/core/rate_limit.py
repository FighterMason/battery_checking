"""基础频率限制（需求 §16.1-6）：登录等敏感接口的内存令牌桶。

Demo 单进程部署足够；正式化可平移到 Redis 实现，接口不变。
"""
import threading
import time

from app.core import errors


class RateLimiter:
    def __init__(self, max_calls: int, window_seconds: float):
        self.max_calls = max_calls
        self.window = window_seconds
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = [t for t in self._hits.get(key, []) if now - t < self.window]
            if len(hits) >= self.max_calls:
                raise errors.BizError("RATE_LIMITED", "请求过于频繁，请稍后重试", 429, True)
            hits.append(now)
            self._hits[key] = hits


# 登录：同一来源 IP 每分钟最多 10 次
login_limiter = RateLimiter(max_calls=10, window_seconds=60)
