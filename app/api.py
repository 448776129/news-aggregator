"""FastAPI 查询接口：GET /api/news?date=YYYY-MM-DD&category=finance。"""
from __future__ import annotations

import os

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from . import query, storage
from .config import CDN_CACHE_SECONDS
from .web import home_html

app = FastAPI(title="新闻聚合查询接口", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _build_sha() -> str:
    """部署时由 CI 写入 build_sha.txt；没有则退回 Vercel 注入的提交号。"""
    sha = os.getenv("VERCEL_GIT_COMMIT_SHA", "").strip()
    if sha:
        return sha
    try:
        with open(os.path.join(_PROJECT_ROOT, "build_sha.txt"), encoding="utf-8") as fh:
            return fh.read().strip() or "unknown"
    except OSError:
        return "unknown"


_BUILD_SHA = _build_sha()


@app.middleware("http")
async def cdn_cache_headers(request: Request, call_next):
    """给可缓存的 GET 响应打 CDN 缓存标记。

    Vercel Edge 见到 s-maxage 才会缓存函数响应：命中时直接由边缘节点返回，
    不再冷启/执行函数，响应从秒级降到几十毫秒。
    """
    response = await call_next(request)
    if request.method != "GET" or response.status_code != 200:
        return response

    path = request.url.path
    if path in ("/health", "/version"):
        # 探活与版本校验必须实时
        response.headers["Cache-Control"] = "no-store"
        return response

    is_api = path.startswith("/api/")
    max_age = CDN_CACHE_SECONDS if is_api else 0
    response.headers["Cache-Control"] = (
        f"public, max-age={max_age}, s-maxage={CDN_CACHE_SECONDS}, "
        f"stale-while-revalidate={CDN_CACHE_SECONDS * 5}"
    )
    response.headers["X-Cache-TTL"] = str(CDN_CACHE_SECONDS)
    return response


@app.get("/", response_class=HTMLResponse)
def home():
    return home_html()


@app.get("/health")
def health():
    return {"status": "ok", "build": _BUILD_SHA, "cache_ttl": CDN_CACHE_SECONDS}


@app.get("/version")
def version():
    return {"build": _BUILD_SHA, "cache_ttl": CDN_CACHE_SECONDS}


@app.get("/api/dates")
def dates():
    return {"dates": query.list_dates()}


@app.get("/api/categories")
def categories(date: str | None = None):
    target = query.resolve_date(date)
    return {"date": target, "categories": query.list_categories(target)}


@app.get("/api/sources")
def sources(date: str | None = None):
    target = query.resolve_date(date)
    result: dict[str, dict] = {}
    payloads = query.load_payloads(target, query.list_categories(target))
    for payload in payloads.values():
        for row in payload.get("sources", []) or []:
            if isinstance(row, dict) and row.get("name"):
                result[row["name"]] = row
    return {"date": target, "sources": sorted(result.values(), key=lambda x: x.get("name", ""))}


@app.get("/api/news")
def news(
    date: str | None = Query(default=None, description="YYYY-MM-DD，默认最新一天"),
    category: str | None = Query(default=None, description="finance / english / xueqiu / stocktwits / reddit，默认全部"),
    source: str | None = Query(default=None, description="数据源代码，如 cls、reddit"),
    keyword: str | None = Query(default=None, description="标题或摘要关键词"),
    limit: int | None = Query(default=None, ge=1, le=1000, description="返回条数上限"),
):
    return query.query_news(date=date, category=category, source=source, keyword=keyword, limit=limit)


@app.get("/api/news/{date}/{category}")
def news_by_path(date: str, category: str, limit: int | None = Query(default=None, ge=1, le=1000)):
    return query.query_news(date=date, category=category, limit=limit)


def run_server(host: str = "0.0.0.0", port: int = 8000) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port)
