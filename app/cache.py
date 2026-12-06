"""进程内 TTL 缓存：Serverless 实例存活期间避免重复回源 GitHub Raw。

一次首页请求原本要串行发起 8 次远端请求（索引被读了 3 次 + 5 个分类各 1 次），
在冷/热实例上都是主要耗时来源。这里做两层收敛：

1. 同一实例内 60 秒内重复读取同一文件直接命中内存；
2. 同一请求内多个分类并行拉取（见 query.load_payloads）。
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Hashable


class TTLCache:
    """极简线程安全 TTL 缓存。

    - 只缓存非 None 的返回值，失败（None）不会被记住，下次请求仍会重试。
    - 线程安全，可配合 ThreadPoolExecutor 使用。
    """

    def __init__(self, ttl: float = 60.0, maxsize: int = 256) -> None:
        self.ttl = max(0.0, float(ttl))
        self.maxsize = max(1, int(maxsize))
        self._data: dict[Hashable, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Hashable) -> Any | None:
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(key)
            if not hit:
                return None
            expire_at, value = hit
            if expire_at <= now:
                self._data.pop(key, None)
                return None
            return value

    def set(self, key: Hashable, value: Any, ttl: float | None = None) -> None:
        if value is None:
            return
        expire_at = time.monotonic() + (self.ttl if ttl is None else max(0.0, ttl))
        with self._lock:
            if len(self._data) >= self.maxsize:
                now = time.monotonic()
                for stale in [k for k, (exp, _) in self._data.items() if exp <= now]:
                    self._data.pop(stale, None)
                if len(self._data) >= self.maxsize:
                    self._data.pop(next(iter(self._data)), None)
            self._data[key] = (expire_at, value)

    def get_or_set(self, key: Hashable, factory: Callable[[], Any], ttl: float | None = None) -> Any:
        cached = self.get(key)
        if cached is not None:
            return cached
        value = factory()
        self.set(key, value, ttl)
        return value

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        return len(self._data)
