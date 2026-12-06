"""查询层：按日期 + 分类读取数据，支持本地优先、GitHub 远端回退。"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Iterable

from . import storage
from .cache import TTLCache
from .config import (
    CATEGORIES,
    GITHUB_RAW_BASE_URL,
    GITHUB_REPO,
    GITHUB_TOKEN,
    REMOTE_CACHE_TTL,
)
from .http_client import get_text
from .utils import today_str

logger = logging.getLogger("newsagg.query")

# 远端文件缓存：同一 Serverless 实例在 TTL 内重复读取不再走网络。
# 首页一次渲染会读 index.json 3 次 + 5 个分类文件，缓存后只剩 1 次 + 5 次。
_remote_cache = TTLCache(ttl=REMOTE_CACHE_TTL, maxsize=256)


def _remote_text_uncached(rel_path: str) -> str | None:
    if GITHUB_RAW_BASE_URL:
        text = get_text(f"{GITHUB_RAW_BASE_URL}/{rel_path}")
        if text:
            return text
    if GITHUB_REPO and GITHUB_TOKEN:
        url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{rel_path}"
        return get_text(url, headers={"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github.raw+json"})
    return None


def _remote_text(rel_path: str) -> str | None:
    """带 TTL 缓存的远端读取；失败结果不缓存，下次仍会重试。"""
    return _remote_cache.get_or_set(rel_path, lambda: _remote_text_uncached(rel_path))


def _remote_index() -> dict[str, Any] | None:
    """Serverless 环境下读 GitHub 上的最新索引，避免使用部署时打包的旧数据。"""
    if not GITHUB_RAW_BASE_URL:
        return None
    text = _remote_text("data/index.json")
    if not text:
        return None
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def load_payload(date: str, category: str) -> dict[str, Any] | None:
    rel = f"data/{date}/{category}.json"
    # 配置远端地址时优先读远端，保证每 3 分钟更新的数据立即可用。
    if GITHUB_RAW_BASE_URL:
        text = _remote_text(rel)
        if text:
            try:
                data = json.loads(text)
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                pass
    local = storage.load_day(date, category)
    if local is not None:
        return local
    if GITHUB_RAW_BASE_URL:
        return None
    text = _remote_text(rel)
    if not text:
        return None
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def load_payloads(
    date: str,
    categories: Iterable[str],
    max_workers: int = 6,
) -> dict[str, dict[str, Any]]:
    """并行拉取多个分类的数据，把串行的 N 次网络往返压成 1 轮。"""
    cats = [c for c in categories if c]
    if not cats:
        return {}
    workers = max(1, min(max_workers, len(cats)))
    if workers == 1:
        buckets: dict[str, dict[str, Any]] = {}
        for cat in cats:
            payload = load_payload(date, cat)
            if payload:
                buckets[cat] = payload
        return buckets

    buckets = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(load_payload, date, cat): cat for cat in cats}
        for future, cat in futures.items():
            try:
                payload = future.result()
            except Exception as exc:  # 单个分类失败不影响整体
                logger.warning("读取 %s/%s 失败: %s", date, cat, exc)
                continue
            if payload:
                buckets[cat] = payload
    return buckets


def list_dates() -> list[str]:
    if GITHUB_RAW_BASE_URL:
        index = _remote_index()
        if index:
            return index.get("dates", [])
    dates = storage.list_dates()
    if dates:
        return dates
    text = _remote_text("data/index.json")
    if text:
        try:
            return json.loads(text).get("dates", [])
        except json.JSONDecodeError:
            pass
    return []


def resolve_date(date: str | None) -> str:
    if not date or date.lower() in ("latest", "today"):
        dates = list_dates()
        return dates[0] if dates else today_str()
    return date


def list_categories(date: str | None = None) -> list[str]:
    if date:
        index = _remote_index() if GITHUB_RAW_BASE_URL else storage.read_index()
        if index:
            cats = sorted(index.get("entries", {}).get(date, {}).keys())
            if cats:
                return cats
        cats = [c for c in CATEGORIES if load_payload(date, c)]
        if cats:
            return cats
    return sorted(CATEGORIES)


def query_news(
    date: str | None = None,
    category: str | None = None,
    source: str | None = None,
    keyword: str | None = None,
    limit: int | None = None,
) -> dict[str, Any]:
    """核心查询：返回指定日期、指定分类（或全部分类）的新闻。"""
    target_date = resolve_date(date)
    categories = [category] if category else list_categories(target_date)
    payloads = load_payloads(target_date, categories)
    items: list[dict[str, Any]] = []
    keyword_lower = keyword.lower() if keyword else ""
    for cat in categories:
        payload = payloads.get(cat)
        if not payload:
            continue
        for raw in payload.get("items", []) or []:
            if not isinstance(raw, dict):
                continue
            if source and raw.get("source") != source:
                continue
            if keyword_lower:
                haystack = f"{raw.get('title', '')} {raw.get('summary', '')}".lower()
                if keyword_lower not in haystack:
                    continue
            item = dict(raw)
            item.setdefault("category", cat)
            items.append(item)
    items.sort(key=lambda x: (x.get("published_at") or x.get("fetched_at") or ""), reverse=True)
    if limit:
        items = items[:limit]
    return {
        "date": target_date,
        "category": category or "all",
        "count": len(items),
        "items": items,
    }
