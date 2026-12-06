# 多源新闻自动化归档与查询

从雅虎新闻、新浪财经、金十数据、财联社、雪球、Stocktwits、Reddit、TradingView、Alpaca News、微软 MSN 抓取资讯，按 **财经新闻 / 英文新闻 / 雪球社区 / Stocktwits 社区 / Reddit 社区** 分类，以 **天** 为单位归档为 JSON，并通过 GitHub Actions 定时自动提交。提供命令行、Python 与 HTTP API 三种查询方式，可按 **日期 + 分类** 精确取数。

## 在线地址

- 主页：https://news.365200.xyz/ （Vercel 备选：`https://news-aggregator-sooty-eight.vercel.app/`）
- 接口示例：`https://news.365200.xyz/api/news?date=2026-11-22&category=finance`
- 原始数据：`https://raw.githubusercontent.com/448776129/news-aggregator/main/data/index.json`

归档日期取新闻站点发布时间，而非采集时间；每 3 分钟采集，重复 id 自动去重。

## 数据源与分类

| 数据源 | 分类代码 | 分类 | 抓取方式 | 凭证 |
| --- | --- | --- | --- | --- |
| 雅虎新闻 / Yahoo Finance | `english` | 英文新闻 | RSS | 无 |
| 新浪财经 | `finance` | 财经新闻 | 滚动新闻 API + RSS 兜底 | 无 |
| 金十数据 | `finance` | 财经新闻 | 开放平台 API / 公开快讯脚本 | 可选 |
| 财联社 | `finance` | 财经新闻 | 电报 nodeapi | 无 |
| 雪球 | `xueqiu` | 雪球社区 | 热帖 JSON（需登录态 Cookie） | `XUEQIU_COOKIE` |
| Stocktwits | `stocktwits` | Stocktwits 社区 | 个股消息流 JSON | 无 |
| Reddit | `reddit` | Reddit 社区 | 官方 `.json`，被 403 时用 Arctic Shift 镜像 | 无 |
| TradingView | `english` | 英文新闻 | 头条 JSON | 无 |
| Alpaca News | `english` | 英文新闻 | `v1beta1/news` | 需要 |
| 微软 MSN | `english` | 英文新闻 | Bing News RSS（微软新闻源） | 无 |
| Finnhub News | `english` | 英文新闻 | `/api/v1/news?category=general` | 需要 |

分类映射可在 `.env` 中用 `NEWS_SOURCE_CATEGORY_MAP` 覆盖，例如：

```bash
NEWS_SOURCE_CATEGORY_MAP={"reddit":"english","xueqiu":"finance"}
```

> 说明：MSN 没有稳定的公开 RSS，使用 Bing News RSS 作为等价入口；金十开放平台与 Alpaca 需要申请密钥，未配置时会自动降级或跳过，不影响其他源。

## 目录结构

```
news-aggregator/
├── app/
│   ├── config.py          # 分类与数据源配置（环境变量覆盖）
│   ├── models.py          # 统一数据结构
│   ├── collectors/        # 各数据源采集器
│   ├── storage.py         # 按天/分类落盘与索引
│   ├── pipeline.py        # 抓取编排
│   ├── query.py           # 查询逻辑（本地 + 远端回退）
│   └── api.py             # FastAPI 接口
├── .github/workflows/daily-news.yml
├── data/                  # 归档数据（自动生成）
│   ├── index.json
│   └── 2026-11-22/
│       ├── finance.json
│       ├── english.json
│       ├── xueqiu.json
│       ├── stocktwits.json
│       └── reddit.json
├── run.py                 # CLI 入口
└── requirements.txt
```

## 本地使用

```bash
cd news-aggregator
pip install -r requirements.txt
cp .env.example .env        # 按需填写密钥，程序会自动加载项目根目录的 .env

# 抓取当天全部数据源
python run.py fetch

# 抓取指定日期 / 指定源 / 指定分类
python run.py fetch --date 2026-11-22 --source sina,cls --category finance

# 查询
python run.py query --date 2026-11-22 --category finance --limit 20
python run.py query --date latest --category reddit --source reddit --keyword AAPL
python run.py dates
python run.py categories --date 2026-11-22
python run.py sources --date 2026-11-22
python run.py doctor        # 逐源连通性自检
```

## HTTP API

```bash
python run.py serve --port 8000
```

| 接口 | 说明 |
| --- | --- |
| `GET /api/news?date=2026-11-22&category=finance` | 按日期 + 分类查询 |
| `GET /api/news?date=latest&source=cls&keyword=央行&limit=20` | 按来源、关键词过滤 |
| `GET /api/news/2026-11-22/english` | 路径式快捷查询 |
| `GET /api/dates` | 已归档日期列表 |
| `GET /api/categories?date=2026-11-22` | 某天可用分类 |
| `GET /api/sources?date=2026-11-22` | 各源采集状态 |
| `GET /health` | 健康检查 |
| `GET /version` | 线上部署版本（CI 写入的提交号），部署工作流据此判断是否需要重发 |

Python 直接调用：

```python
from app.query import query_news

result = query_news(date="2026-11-22", category="finance", limit=10)
for item in result["items"]:
    print(item["title"], item["url"], item["published_at"])
```

远端查询（本地无数据时回退到 GitHub）：设置 `GITHUB_RAW_BASE_URL=https://raw.githubusercontent.com/<owner>/<repo>/main`；私有仓库可改用 `GITHUB_REPO` + `GITHUB_TOKEN`。

## 数据格式

`data/2026-11-22/finance.json`：

```json
{
  "date": "2026-11-22",
  "category": "finance",
  "category_name": "财经新闻",
  "timezone": "Asia/Shanghai",
  "generated_at": "2026-11-22T12:00:00+08:00",
  "count": 120,
  "sources": [{"name": "cls", "status": "ok", "count": 60, "error": ""}],
  "items": [
    {
      "id": "cls:123456",
      "title": "...",
      "url": "https://www.cls.cn/detail/123456",
      "source": "cls",
      "source_name": "财联社",
      "summary": "...",
      "published_at": "2026-11-22T10:12:00+08:00",
      "published_date": "2026-11-22",
      "fetched_at": "2026-11-22T11:00:00+08:00",
      "crawl_date": "2026-11-22",
      "lang": "zh",
      "category": "finance",
      "extra": {}
    }
  ]
}
```

**日期语义**：目录按 `crawl_date`（抓取归档日）划分；每条新闻同时保留 `published_at` / `published_date`（真实发布时间）。同一天多次运行会在原文件上按 `id` 去重合并，不会覆盖。

## GitHub Actions

1. 把项目推送到 GitHub 仓库。
2. 在 **Settings → Secrets and variables → Actions** 添加需要的密钥：`JIN10_SECRET_KEY`、`ALPACA_API_KEY`、`ALPACA_SECRET_KEY`、`FINNHUB_API_KEY`、`XUEQIU_COOKIE`（均为可选）。
3. `daily-news.yml` 每 3 分钟采集一次，实际由 Cloudflare Worker 触发（见下表），GitHub 侧 `schedule` 仅作兜底；也可在 Actions 页面手动触发并指定日期回填。
4. 仓库需允许 Actions 写入：`Settings → Actions → General → Workflow permissions` 选择 **Read and write permissions**。

### 定时触发说明（重要）

**GitHub 自身的 cron 不可靠**：本仓库的 `schedule` 实测间隔在 5～12 小时之间（409 / 458 / 726 分钟…），账号下老仓库同样被限流到 48～127 分钟一次，新建仓库甚至连 `schedule` 都不注册。因此 3 分钟采集**不依赖 GitHub cron**。

实际触发源是 Cloudflare Worker `news-cron-trigger`：

| 项 | 值 |
| --- | --- |
| 源码 | `deploy/cloudflare_worker.mjs` |
| 触发 | Worker cron `*/3 * * * *` → `POST /repos/448776129/news-aggregator/actions/workflows/daily-news.yml/dispatches` |
| 手动验证 | `GET https://news-cron-trigger.<workers-subdomain>.workers.dev/run`（返回 204 表示已受理） |
| Worker 密钥 | `DISPATCH_TOKEN`（GitHub PAT，`Actions: write` + `Contents: write`） |

GitHub 侧的 `schedule` 仍保留作为兜底，两边同时触发也不会产生重复数据（按 `id` 去重），并发 push 冲突由“重置到远端 + 按 id 重新合并”（`scripts/merge_data_files.py`）兜住。

采集本身按 `id` 去重、按 `published_date` 归档，重复触发不会产生重复数据。

### 入库去重机制

3 分钟一轮意味着同一条新闻会被反复抓取十几次，去重靠三层：

1. **单源内去重**：`BaseCollector.run()` 用 `seen` 集合丢掉同一批里的重复 `id`。
2. **落库去重**：`storage.merge_items()` 以 `id` 为键合并旧文件与新抓取结果；已存在的 `id` **保留原始记录**，不刷新 `fetched_at`，所以同一条新闻不会被反复改写。
3. **归档日期过滤**：`save_day()` 丢弃 `published_date` 与目标日期不一致的条目，避免旧闻混进当天文件。

`id` 形如 `<source>:<原始 id>`（`stable_id()` 生成），只依赖数据源的天然主键，不含抓取时间，因此跨轮次稳定。文件内容无变化时 `save_day()` / `rebuild_index()` 直接返回，不产生空提交。

体检脚本（发现重复 id 时返回非 0）：

```bash
python scripts/check_duplicates.py            # 全量扫描
python scripts/check_duplicates.py 2026-11-25 # 指定日期
```

采集 workflow 每轮都会跑一次当日体检（`continue-on-error`，只报告不阻断）。

## 缓存策略（响应速度）

页面与接口数据来自 GitHub Raw，每次回源都是几十到几百毫秒，串行拉 5 个分类会让首屏拖到 6~9 秒。现在做了三层收敛：

| 层级 | 做法 | 效果 |
| --- | --- | --- |
| 浏览器 | `/` 用 `max-age=0`，每次校验；`/api/*` 用 `max-age=60` | 一分钟内重复打开不产生请求 |
| **CDN（Vercel Edge）** | 响应头 `Cache-Control: public, s-maxage=60, stale-while-revalidate=300` | 命中时边缘节点直接返回，**不进函数**，耗时几十毫秒 |
| 函数内 | 远端文件 60 秒 TTL 内存缓存 + 分类数据并行拉取 | 冷启动从 8 次串行回源降到 1 轮并行 |

`/health`、`/version` 固定 `no-store`，避免探活与部署校验读到旧值。函数区域固定为 `hkg1`（香港），避免边缘在亚太、函数却在美东的跨洋往返。

验证方式：

```bash
curl -sS -D - -o /dev/null https://news.365200.xyz/ | grep -iE 'cache-control|x-vercel-cache'
# 第一次 MISS，60 秒内再请求为 HIT
```

## 可调参数

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `NEWS_TIMEZONE` | `Asia/Shanghai` | 按天归档时区 |
| `NEWS_MAX_ITEMS` | `50` | 每个源最多保留条数 |
| `NEWS_WORKERS` | `4` | 并发采集线程数 |
| `NEWS_YAHOO_SYMBOLS` | `AAPL,MSFT,NVDA,TSLA,^GSPC` | 雅虎订阅代码 |
| `NEWS_STOCKTWITS_SYMBOLS` | `AAPL,TSLA,NVDA,SPY` | Stocktwits 订阅代码 |
| `NEWS_REDDIT_SUBS` | `stocks,wallstreetbets,investing` | Reddit 板块 |
| `NEWS_TRADINGVIEW_SYMBOLS` | `NASDAQ:AAPL,NASDAQ:NVDA,NASDAQ:TSLA` | TradingView 订阅代码 |
| `NEWS_BING_QUERIES` | `stock market,economy,earnings` | MSN/Bing 查询词 |
| `NEWS_CDN_CACHE_SECONDS` | `60` | 响应头 `s-maxage`，CDN 边缘缓存秒数；设为 0 可关闭 |
| `NEWS_REMOTE_CACHE_TTL` | `60` | 函数内远端文件缓存秒数 |

## 注意事项

- 各站点的公开接口可能调整或限流；单个源失败会记录到 `sources[].status`，不影响其他源与整体归档。
- 仅供个人研究与内部信息聚合使用，请遵守各平台服务条款与版权要求。
