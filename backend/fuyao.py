"""
同花顺官方金融数据服务（Fuyao/伏曜）REST 客户端
仓库: https://github.com/Hithink-Tech-Org/Financial-API
文档: https://fuyao.aicubes.cn/docs/
鉴权: HTTP Header X-api-key（环境变量 HITHINK_FINANCE_API_KEY）

设计目标:
1) 有 Key 时调用真实 REST 接口, 统一校验 code 业务码、限流退避、字段解析为应用内结构;
2) 无 Key / 调用失败时返回带 source='demo' 的演示数据, 保证前端所有面板可看可用, 绝不黑屏;
3) 代码归一化: sz002428 <-> 002428.SZ。
"""
import os
import re
import time
import random
import threading
import datetime as _dt
from typing import Optional

import requests


def _load_env_file():
    """从同目录 .env 加载配置（进程环境变量优先），避免把 Key 写进代码。"""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if not _line or _line.startswith("#") or "=" not in _line:
                    continue
                _k, _v = _line.split("=", 1)
                _k, _v = _k.strip(), _v.strip().strip('"').strip("'")
                if _k and _v and _k not in os.environ:
                    os.environ[_k] = _v
    except Exception:
        pass


_load_env_file()

BASE = "https://fuyao.aicubes.cn"
KEY_ENV = "HITHINK_FINANCE_API_KEY"
TIMEOUT = 15

# 代码映射: 内部 sina key -> thscode
_SUFFIX = {"sh": "SH", "sz": "SZ", "bj": "BJ"}


def to_thscode(symbol: str) -> Optional[str]:
    """sz002428 / 002428.SZ / 002428 -> 002428.SZ"""
    if not symbol:
        return None
    s = str(symbol).strip().lower().replace(" ", "")
    m = re.match(r"^(sh|sz|bj)?(\d{6})(?:\.(sh|sz|bj))?$", s)
    if not m:
        return None
    prefix = m.group(1) or m.group(3)
    num = m.group(2)
    if not prefix:
        prefix = "sh" if num.startswith("6") else "sz"
    return f"{num}.{_SUFFIX[prefix]}"


def from_thscode(thscode: str) -> str:
    """002428.SZ -> sz002428"""
    if not thscode or "." not in thscode:
        return str(thscode or "")
    num, suf = thscode.split(".")
    return f"{suf.lower()}{num}"


def has_key() -> bool:
    return bool(os.environ.get(KEY_ENV, "").strip())


def key_masked() -> str:
    k = os.environ.get(KEY_ENV, "").strip()
    if not k:
        return ""
    return k[:4] + "*" * max(0, len(k) - 8) + k[-4:] if len(k) > 8 else "****"


def _headers() -> dict:
    return {"X-api-key": os.environ.get(KEY_ENV, "").strip(),
            "User-Agent": "QuantLab/3.3 (+https://github.com/Hithink-Tech-Org/Financial-API)"}


# ---------- 底层响应缓存（减少对 Fuyao API 的重复请求） ----------
# 按接口路径前缀设定 TTL（秒）：实时行情短、财报/代码表/成分股长
_TTL_RULES = [
    ("/api/a-share/financials/",          6 * 3600),   # 财报（营收/利润/三大表）
    ("/api/a-share/corporate-actions/",   6 * 3600),   # 分红送配
    ("/api/meta/tickers",                 6 * 3600),   # 全量代码表
    ("/api/a-share/calendar/",            3600),       # 交易日历
    ("/api/a-share-index/constituents/",  1800),       # 板块成分股 / 个股所属板块
    ("/api/news/notice/",                 600),        # 公告列表
    ("/api/a-share/prices/historical",    300),        # 历史K线（按天对齐参数）
    ("/api/news/flash/",                  60),         # 快讯
    ("/api/a-share/valuations/",          60),         # 估值快照
    ("/api/a-share/prices/snapshot",      25),         # 个股实时快照
    ("/api/a-share-index/prices/snapshot", 30),        # 板块实时快照
    ("/api/a-share/special-data/",        60),         # 涨停池/龙虎榜/异动等
]
_CACHE_DEFAULT_TTL = 60
_CACHE_MAX = 2000
_CACHE = {}
_CACHE_STATS = {"hits": 0, "misses": 0, "evictions": 0}
_CACHE_LOCK = threading.Lock()


def _cache_ttl(path: str) -> int:
    for prefix, ttl in _TTL_RULES:
        if path.startswith(prefix):
            return ttl
    return _CACHE_DEFAULT_TTL


def _cache_key(path: str, params: Optional[dict]):
    items = tuple(sorted((str(k), str(v)) for k, v in (params or {}).items()))
    return (path, items)


def _cache_put(key, data, ttl: int):
    with _CACHE_LOCK:
        _CACHE[key] = {"data": data, "ts": time.time(), "ttl": ttl}
        if len(_CACHE) > _CACHE_MAX:
            # 超出上限时批量淘汰最旧的 20%
            old = sorted(_CACHE.items(), key=lambda kv: kv[1]["ts"])[: max(1, _CACHE_MAX // 5)]
            for k, _ in old:
                _CACHE.pop(k, None)
            _CACHE_STATS["evictions"] += len(old)


def cache_stats() -> dict:
    """缓存运行状态：条目数、命中率、TTL 规则。"""
    with _CACHE_LOCK:
        hits, misses = _CACHE_STATS["hits"], _CACHE_STATS["misses"]
        total = hits + misses
        return {
            "enabled": True, "entries": len(_CACHE), "max_entries": _CACHE_MAX,
            "hits": hits, "misses": misses,
            "hit_rate": round(hits / total * 100, 1) if total else 0.0,
            "evictions": _CACHE_STATS["evictions"],
            "default_ttl": _CACHE_DEFAULT_TTL,
            "ttl_rules": [{"prefix": p, "ttl": t} for p, t in _TTL_RULES],
        }


def cache_clear() -> int:
    """清空响应缓存，返回清除条数。"""
    with _CACHE_LOCK:
        n = len(_CACHE)
        _CACHE.clear()
        return n


def _call(path: str, params: Optional[dict] = None, retries: int = 2):
    """
    底层 GET。返回 data(dict/list) 表示成功; None 表示不可用(无key/网络/业务错误)。
    仅对 4001 限流与 5xxx 服务端错误做有界退避重试。
    成功响应按接口类型 TTL 缓存（见 _TTL_RULES），失败不缓存。
    """
    if not has_key():
        return None
    key = _cache_key(path, params)
    now = time.time()
    with _CACHE_LOCK:
        ent = _CACHE.get(key)
        if ent and now - ent["ts"] < ent["ttl"]:
            _CACHE_STATS["hits"] += 1
            return ent["data"]
        _CACHE_STATS["misses"] += 1
    url = BASE + path
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, params=params or {}, headers=_headers(), timeout=TIMEOUT)
            body = r.json()
            code = body.get("code")
            if code == 0:
                data = body.get("data")
                if data is not None:
                    _cache_put(key, data, _cache_ttl(path))
                return data
            if code == 4001 and attempt < retries:      # 限流退避
                time.sleep(0.6 * (attempt + 1))
                continue
            if code in (5001, 5002, 5003) and attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            return None
        except Exception:
            if attempt < retries:
                time.sleep(0.4 * (attempt + 1))
                continue
            return None
    return None


def _ts_ms(dt: _dt.datetime) -> int:
    return int(dt.timestamp() * 1000)


def _today_cn():
    return _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=8)))


# ---------- 最近交易日 / 全量代码表（进程内缓存） ----------
_TRADE_DAYS_CACHE = {"days": [], "ts": 0}
_TICKERS_CACHE = {"items": [], "map": {}, "ts": 0}

def trade_days() -> list:
    """近一年交易日 date_ms 列表（升序，缓存1小时）。失败返回空。"""
    now = time.time()
    if _TRADE_DAYS_CACHE["days"] and now - _TRADE_DAYS_CACHE["ts"] < 3600:
        return _TRADE_DAYS_CACHE["days"]
    data = _call("/api/a-share/calendar/trading-days")
    if not data:
        return []
    days = sorted(x.get("date_ms") for x in (data.get("item") or []) if x.get("date_ms"))
    if days:
        _TRADE_DAYS_CACHE.update(days=days, ts=now)
    return days

def recent_trade_day_ms() -> int:
    """返回 <= 今天的最近一个交易日 date_ms（Asia/Shanghai 00:00）。无数据回退今天。"""
    today_ms = _ts_ms(_dt.datetime(_today_cn().year, _today_cn().month, _today_cn().day,
                                   tzinfo=_dt.timezone(_dt.timedelta(hours=8))))
    days = trade_days()
    valid = [d for d in days if d <= today_ms]
    return valid[-1] if valid else today_ms

def tickers_all() -> list:
    """全量 A 股代码表（缓存6小时），失败返回空。"""
    now = time.time()
    if _TICKERS_CACHE["items"] and now - _TICKERS_CACHE["ts"] < 21600:
        return _TICKERS_CACHE["items"]
    data = _call("/api/meta/tickers/list", {"asset_type": "a-share", "limit": 10000, "offset": 0})
    if not data:
        return []
    items = data.get("item") or []
    if items:
        _TICKERS_CACHE.update(items=items, ts=now)
    return items

def name_by_code(key_or_code: str) -> str:
    """按代码/key 反查中文证券简称（复用全量代码表，6小时缓存）。命中返回名称，否则空串。"""
    raw = (key_or_code or "").strip().lower()
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) != 6:
        return ""
    try:
        for x in tickers_all():
            if (x.get("ticker") or "") == digits:
                return (x.get("name") or "").strip()
    except Exception:
        pass
    return ""


def search_stocks(q: str, limit: int = 10) -> list:
    """按代码/名称模糊检索 A 股。优先本地全量表；无 Key 时返回空由上层兜底。"""
    q = (q or "").strip()
    if not q:
        return []
    all_items = tickers_all()
    ql = q.lower()
    # 常见简称→代码映射（全量表用证券简称如"XD贵州茅"，口语简称命中不到时兜底）
    _ALIAS = {"茅台": "600519", "宁王": "300750", "平安": "601318", "中免": "601888",
              "比亚迪": "002594", "宁德": "300750", "隆基": "601012", "万科": "000002"}
    alias_code = _ALIAS.get(q)
    matched = []
    for x in all_items:
        ticker = (x.get("ticker") or "").lower()
        name = (x.get("name") or "").lower()
        # 去掉名称的 XD/XR/DR 前缀再匹配
        name_clean = name
        for p in ("xd", "xr", "dr"):
            if name_clean.startswith(p):
                name_clean = name_clean[2:]
                break
        if ticker.startswith(ql) or ql in name or ql in name_clean or (alias_code and ticker == alias_code):
            matched.append(x)
    # 代码精确/前缀优先
    matched.sort(key=lambda x: (0 if (x.get("ticker") or "") == alias_code else
                                1 if (x.get("ticker") or "").lower().startswith(ql) else 2,
                                len(x.get("name") or "")))
    out = []
    for x in matched[:limit]:
        ticker = x.get("ticker") or ""
        ex = (x.get("exchange") or "").lower()
        pref = "sh" if ex == "sh" else "sz" if ex == "sz" else "bj" if ex == "bj" else ""
        out.append({"key": (pref + ticker) if pref else ticker,
                    "code": ticker, "name": x.get("name"), "exchange": ex.upper(),
                    "thscode": x.get("thscode")})
    return out


# ============================================================
# 演示数据（无 Key 时保证面板可用）
# ============================================================
_DEMO_NAMES = [
    ("603986.SH", "兆易创新"), ("002428.SZ", "云南锗业"), ("600111.SH", "北方稀土"),
    ("300750.SZ", "宁德时代"), ("600519.SH", "贵州茅台"), ("000725.SZ", "京东方A"),
    ("002407.SZ", "多氟多"), ("603822.SH", "嘉澳环保"), ("300033.SZ", "同花顺"),
    ("601318.SH", "中国平安"), ("600183.SH", "生益科技"), ("000970.SZ", "中科三环"),
    ("300748.SZ", "金力永磁"), ("600010.SH", "包钢股份"), ("002384.SZ", "东山精密"),
    ("000001.SZ", "平安银行"), ("600000.SH", "浦发银行"), ("002594.SZ", "比亚迪"),
]
_DEMO_REASONS = ["存储芯片涨价", "锗价创历史新高", "稀土永磁需求回暖", "固态电池量产在即",
                 "AI算力需求爆发", "国企改革重组预期", "半导体国产替代", "新能源车出海放量",
                 "低空经济政策催化", "军工订单超预期"]
_DEMO_TAGS = ["大涨", "涨停", "快速拉升", "跌停", "大跌"]
_DEMO_NEWS = [
    "公司主营业务订单饱和, 产能利用率维持高位, 市场预期三季度业绩环比改善。",
    "行业供需格局持续优化, 上游原材料价格上行推动产品涨价预期升温。",
    "机构研报上调目标价, 认为新业务放量将打开第二成长曲线。",
    "龙虎榜数据显示机构席位净买入, 北向资金同步增持。",
    "公司公告拟投建新生产线, 达产后有望显著提升市场份额。",
]


def _demo(fn: str, symbol: str = "", **kw) -> dict:
    rnd = random.Random(hash(fn + symbol + str(kw)) % (2 ** 32))
    now = _today_cn()
    ts = _ts_ms(now)
    picked = rnd.sample(_DEMO_NAMES, min(12, len(_DEMO_NAMES)))
    base = {"source": "demo", "demo_notice": "演示数据 · 配置同花顺 API Key 后自动切换为实时数据",
            "timestamp": ts, "updated": now.strftime("%Y-%m-%d %H:%M:%S")}

    if fn == "limit_up":
        items = []
        for i, (code, name) in enumerate(picked[:10]):
            days = rnd.choice([1, 1, 2, 3, 5])
            items.append({
                "thscode": code, "ticker": code.split(".")[0], "name": name,
                "last_price": round(rnd.uniform(8, 120), 2),
                "price_change_ratio_pct": round(rnd.uniform(9.9, 10.1), 2),
                "limit_up_time": f"{rnd.choice(['09','10','13','14'])}:{rnd.randint(10,59):02d}",
                "limit_up_reason": rnd.choice(_DEMO_REASONS),
                "continue_day_text": ("首板" if days == 1 else f"{days}连板"),
                "continue_day_cnt": days,
                "seal_money": round(rnd.uniform(2e7, 5e8), 0),
            })
        items.sort(key=lambda x: -x["continue_day_cnt"])
        return {**base, "total": len(items), "items": items,
                "limit_down": [
                    {"thscode": c, "ticker": c.split(".")[0], "name": n,
                     "last_price": round(rnd.uniform(3, 30), 2),
                     "price_change_ratio_pct": round(-rnd.uniform(9.5, 10.1), 2),
                     "turnover_ratio_pct": round(rnd.uniform(1, 12), 2)}
                    for c, n in picked[-2:]
                ],
                "limit_break": [
                    {"thscode": c, "ticker": c.split(".")[0], "name": n,
                     "last_price": round(rnd.uniform(8, 80), 2),
                     "price_change_ratio_pct": round(rnd.uniform(4, 9), 2),
                     "open_times": rnd.randint(1, 5),
                     "turnover_ratio_pct": round(rnd.uniform(3, 15), 2)}
                    for c, n in picked[2:4]
                ]}

    if fn == "ladder":
        dates = [(now - _dt.timedelta(days=i)).strftime("%Y%m%d") for i in range(10)]
        boards = ["two_board", "three_board", "four_board", "five_board"]
        ladders = []
        for d in dates:
            b = {}
            for bi, bd in enumerate(boards):
                cnt = rnd.randint(0, 4) if bi < 2 else rnd.randint(0, 2)
                b[bd] = [{"thscode": c, "name": n, "board_num": bi + 2}
                         for c, n in rnd.sample(_DEMO_NAMES, cnt)]
            ladders.append({"date": d, "boards": b})
        return {**base, "window": {"length": len(dates), "date_list": dates}, "items": ladders}

    if fn == "dragon_tiger":
        items = []
        for c, n in picked[:8]:
            items.append({
                "thscode": c, "ticker": c.split(".")[0], "name": n,
                "change": round(rnd.uniform(-5, 10) / 100, 4),
                "net_value": round(rnd.uniform(-2e8, 5e8), 0),
                "net_rate": round(rnd.uniform(-10, 20) / 100, 4),
                "hot_rank": rnd.randint(1, 20),
                "buy_value": round(rnd.uniform(1e8, 3e9), 0),
                "sell_value": round(rnd.uniform(1e8, 2e9), 0),
                "limit_reason": rnd.choice(_DEMO_REASONS),
            })
        items.sort(key=lambda x: -abs(x["net_value"]))
        return {**base, "board_type": kw.get("board_type", "all"),
                "trade_date": now.strftime("%Y-%m-%d"), "stock_count": len(items), "items": items}

    if fn in ("hot", "skyrocket"):
        items = []
        for i, (c, n) in enumerate(picked[:15]):
            rc = rnd.randint(-6, 12)
            items.append({
                "thscode": c, "ticker": c.split(".")[0], "name": n, "rank": i + 1,
                "heat": str(rnd.randint(100000, 3000000)),
                "rank_change": rc,
                "rank_trend": "up" if rc > 0 else "down" if rc < 0 else "flat",
            })
        return {**base, "period": kw.get("period", "day"), "items": items}

    if fn == "anomaly":
        items = []
        for c, n in picked[:8]:
            items.append({
                "stock_name": n, "thscode": c,
                "analysis_content": rnd.choice(_DEMO_NEWS),
                "keyword_list": rnd.sample(["人工智能", "新能源", "半导体", "央企改革", "涨价"], 2),
                "tag_name": rnd.choice(_DEMO_TAGS),
            })
        return {**base, "items": items}

    if fn == "fundamentals":
        # 占位: 仅供生成统一的 demo_notice 文案
        return {**base, "groups": [], "valuation": {}}

    if fn == "news":
        items = []
        for i in range(10):
            c, n = rnd.choice(_DEMO_NAMES)
            items.append({
                "title": f"{n}: {rnd.choice(['业绩预告超预期', '重大合同落地', '产能扩张', '机构调研纪要'])}",
                "summary": rnd.choice(_DEMO_NEWS),
                "stock_name": n, "thscode": c,
                "publish_time": (now - _dt.timedelta(minutes=rnd.randint(5, 600))).strftime("%m-%d %H:%M"),
                "source": "同花顺快讯",
            })
        return {**base, "items": items}

    return {**base, "items": []}


# ============================================================
# 真实接口封装
# ============================================================
def snapshot(thscodes: list) -> dict:
    """行情快照: 返回 {thscode: {...}}"""
    codes = [c for c in (to_thscode(x) for x in thscodes) if c]
    data = _call("/api/a-share/prices/snapshot", {"thscodes": ",".join(codes)}) if codes else None
    if data is None:
        return {"source": "demo", "quotes": {}, "timestamp": _ts_ms(_today_cn())}
    out = {}
    for it in (data.get("item") or []):
        ths = it.get("thscode", "")
        out[ths] = {
            "name": name_by_code(ths) or ths, "price": it.get("last_price"),
            "change": it.get("price_change_ratio_pct"), "open": it.get("open_price"),
            "high": it.get("high_price"), "low": it.get("low_price"),
            "prev_close": it.get("prev_price"), "volume": it.get("volume"),
            "amount": it.get("turnover"),
        }
    return {"source": "real", "quotes": out, "timestamp": data.get("timestamp")}


def historical(thscode: str, days: int = 300) -> dict:
    """历史日K线 -> {dates, ohlc, volume}"""
    code = to_thscode(thscode)
    end = _today_cn()
    tz = end.tzinfo
    # 起止时间按天对齐，保证同一天内请求参数稳定，可命中缓存
    end_dt = _dt.datetime(end.year, end.month, end.day, 23, 59, 59, tzinfo=tz)
    sd = end - _dt.timedelta(days=int(days * 1.6) + 30)
    start_dt = _dt.datetime(sd.year, sd.month, sd.day, 0, 0, 0, tzinfo=tz)
    params = {"thscode": code, "interval": "1d",
              "start": _ts_ms(start_dt), "end": _ts_ms(end_dt), "adjust": "forward"}
    data = _call("/api/a-share/prices/historical", params)
    if data is None:
        return {"source": "demo", "ok": False}
    items = data.get("item") or []
    if not items:
        return {"source": "real", "ok": False}
    dates, ohlc, volume = [], [], []
    for b in items:
        ms = b.get("date_ms")
        try:
            d = _dt.datetime.fromtimestamp(ms / 1000, _dt.timezone(_dt.timedelta(hours=8))).strftime("%Y-%m-%d")
        except Exception:
            continue
        dates.append(d)
        ohlc.append([round(b.get("open_price") or 0, 2), round(b.get("close_price") or 0, 2),
                     round(b.get("low_price") or 0, 2), round(b.get("high_price") or 0, 2)])
        volume.append(int(b.get("volume") or 0))
    return {"source": "real", "ok": True, "dates": dates, "ohlc": ohlc, "volume": volume,
            "timestamp": data.get("timestamp")}


def valuation(thscodes: list) -> dict:
    """估值快照 PE/PB/PS/PCF"""
    codes = [c for c in (to_thscode(x) for x in thscodes) if c]
    data = _call("/api/a-share/valuations/snapshot", {"thscodes": ",".join(codes)}) if codes else None
    if data is None:
        return {"source": "demo", "items": []}
    out = {}
    for it in (data.get("item") or []):
        out[it.get("thscode")] = {
            "name": it.get("name"), "pe_ttm": it.get("pe_ttm"), "pe_mrq": it.get("pe_mrq"),
            "pb": it.get("pb_mrq"), "ps_ttm": it.get("ps_ttm"), "pcf_ttm": it.get("pcf_ttm"),
        }
    return {"source": "real", "items": out, "timestamp": data.get("timestamp")}


_FIN_LABELS = {
    "total_assets_growth_ratio": "总资产增长率", "net_profit_yoy_growth_ratio": "净利润同比增长率",
    "operating_income_yoy_growth_ratio": "营收同比增长率", "operating_profit_yoy_growth_ratio": "营业利润同比增长率",
    "calculate_operating_income_yoy_growth_ratio": "营业收入同比增长率",
    "calculate_operating_profit_yoy_growth_ratio": "营业利润同比增长率",
    "calculate_parent_holder_net_profit_yoy_growth_ratio": "归母净利润同比增长率",
    "sale_gross_margin": "销售毛利率", "sale_net_interest_ratio": "销售净利率",
    "total_assets_net_ratio": "总资产收益率", "index_deduct_weighted_avg_roe": "扣非ROE",
    "index_weighted_avg_roe": "净资产收益率ROE", "current_ratio": "流动比率", "quick_ratio": "速动比率",
    "assets_debt_ratio": "资产负债率", "cash_ratio": "现金比率", "earned_interest_multiple": "已获利息倍数",
    "total_assets_turnover_ratio": "总资产周转率", "inventory_turnover_ratio": "存货周转率",
    "net_profit_cash_content": "净利润现金含量", "operating_cash_net_yoy_growth_ratio": "现金流净额增长率",
    "long_term_debt_equity_ratio": "长期负债权益比",
    "current_assets_turnover_ratio": "流动资产周转率",
    "receive_account_turnover_ratio": "应收账款周转率",
    "cash_operating_index": "经营现金指数",
    "operating_cash_flow_net_divide_income": "经营现金流/营收",
    "cash_meet_invest_ratio": "现金满足投资比率",
}
_ABILITY_LABELS = {"growth": "成长能力", "profitability": "盈利能力", "solvency": "偿债能力",
                   "operation": "营运能力", "cash-flow": "现金流"}


def financials(thscode: str, report: str = "") -> dict:
    """财务指标: 返回分组指标 [{ability, ability_name, indicators:[{id,label,value}]}]"""
    code = to_thscode(thscode)
    candidates = []
    if report:
        candidates = [report]
    else:
        now = _today_cn()
        y, m = now.year, now.month
        if m >= 11:
            yy, qq = y, 3
        elif m >= 9:
            yy, qq = y, 2
        elif m >= 5:
            yy, qq = y, 1
        else:
            yy, qq = y - 1, 4
        for _ in range(6):
            candidates.append(f"{yy}-{qq}")
            qq -= 1
            if qq == 0:
                qq, yy = 4, yy - 1
    data = None
    for rep in candidates:
        d = _call("/api/a-share/financials/indicators", {"thscode": code, "report": rep})
        if d is not None and (d.get("abilities") or []):
            data, report = d, rep
            break
    if data is None:
        return {"source": "demo", "groups": []}
    groups = []
    for ab in (data.get("abilities") or []):
        key = ab.get("ability")
        inds = []
        for x in (ab.get("indicators") or []):
            iid = x.get("index_id")
            inds.append({"id": iid, "label": _FIN_LABELS.get(iid, iid), "value": x.get("value")})
        groups.append({"ability": key, "ability_name": _ABILITY_LABELS.get(key, key), "indicators": inds})
    return {"source": "real", "report": report, "groups": groups}


def limit_up_pools() -> dict:
    def fetch(date_ms):
        params = {"page": 1, "size": 200, "sort_field": "continue_day_cnt", "sort_dir": "desc"}
        if date_ms:
            params["date_ms"] = date_ms
        return _call("/api/a-share/special-data/limit-up-pool", params)
    data = fetch(None)
    used_day = None
    # 非交易日/当日无数据：回退最近交易日
    if data is not None and not (data.get("item") or []):
        rd = recent_trade_day_ms()
        if rd:
            data2 = fetch(rd)
            if data2 is not None and (data2.get("item") or []):
                data, used_day = data2, rd
    if data is None:
        return {**_demo("limit_up"), "items": _demo("limit_up")["items"],
                "limit_down": _demo("limit_up")["limit_down"],
                "limit_break": _demo("limit_up")["limit_break"]}
    items = [{"thscode": x.get("thscode"), "ticker": x.get("ticker"), "name": x.get("name"),
              "last_price": x.get("last_price"), "price_change_ratio_pct": x.get("price_change_ratio_pct"),
              "limit_up_time": x.get("limit_up_time"), "limit_up_reason": x.get("limit_up_reason"),
              "continue_day_text": x.get("continue_day_text"), "continue_day_cnt": x.get("continue_day_cnt"),
              "seal_money": x.get("seal_money")} for x in (data.get("item") or [])]
    return {"source": "real", "timestamp": data.get("timestamp"),
            "total": (data.get("pagination") or {}).get("total"), "items": items,
            "trade_date_ms": used_day}


def limit_down_pool() -> dict:
    def fetch(date_ms):
        params = {"page": 1, "size": 200, "sort_field": "last_limit_time", "sort_dir": "desc"}
        if date_ms:
            params["date_ms"] = date_ms
        return _call("/api/a-share/special-data/limit-down-pool", params)
    data = fetch(None)
    if data is not None and not (data.get("item") or []):
        rd = recent_trade_day_ms()
        if rd:
            data2 = fetch(rd)
            if data2 is not None and (data2.get("item") or []):
                data = data2
    if data is None:
        return {"source": "demo", "items": _demo("limit_up")["limit_down"]}
    items = [{"thscode": x.get("thscode"), "ticker": (x.get("thscode") or "").split(".")[0],
              "name": x.get("name"),
              "last_price": x.get("last_price"), "price_change_ratio_pct": x.get("price_change_ratio_pct"),
              "turnover_ratio_pct": x.get("turnover_ratio_pct")} for x in (data.get("item") or [])]
    return {"source": "real", "timestamp": data.get("timestamp"),
            "total": (data.get("pagination") or {}).get("total", len(items)), "items": items}


def limit_break_pool() -> dict:
    def fetch(date_ms):
        params = {"page": 1, "size": 200, "sort_field": "open_times", "sort_dir": "desc"}
        if date_ms:
            params["date_ms"] = date_ms
        return _call("/api/a-share/special-data/limit-break-pool", params)
    data = fetch(None)
    if data is not None and not (data.get("item") or []):
        rd = recent_trade_day_ms()
        if rd:
            data2 = fetch(rd)
            if data2 is not None and (data2.get("item") or []):
                data = data2
    if data is None:
        return {"source": "demo", "items": _demo("limit_up")["limit_break"]}
    items = [{"thscode": x.get("thscode"), "ticker": (x.get("thscode") or "").split(".")[0],
              "name": x.get("name"),
              "last_price": x.get("last_price"), "price_change_ratio_pct": x.get("price_change_ratio_pct"),
              "open_times": x.get("open_times"), "turnover_ratio_pct": x.get("turnover_ratio_pct")}
             for x in (data.get("item") or [])]
    return {"source": "real", "timestamp": data.get("timestamp"),
            "total": (data.get("pagination") or {}).get("total", len(items)), "items": items}


def ladder() -> dict:
    data = _call("/api/a-share/special-data/limit-up-ladder")
    if data is None:
        d = _demo("ladder")
        return {"source": "demo", "window": d["window"], "items": d["items"]}
    return {"source": "real", "timestamp": data.get("timestamp"),
            "window": data.get("window") or {}, "items": data.get("item") or []}


def dragon_tiger(board_type: str = "all") -> dict:
    data = _call("/api/a-share/special-data/dragon-tiger-list", {"board_type": board_type})
    if data is None:
        d = _demo("dragon_tiger", board_type=board_type)
        return {"source": "demo", "board_type": board_type, "trade_date": d["trade_date"],
                "stock_count": d["stock_count"], "items": d["items"]}
    items = []
    for x in (data.get("stock_items") or []):
        items.append({
            "thscode": x.get("thscode"), "name": x.get("name"),
            "change": x.get("change"), "net_value": x.get("net_value"), "net_rate": x.get("net_rate"),
            "hot_rank": x.get("hot_rank"), "buy_value": x.get("buy_value"), "sell_value": x.get("sell_value"),
            "limit_reason": x.get("limit_reason"), "org_net_value": x.get("org_net_value"),
        })
    return {"source": "real", "timestamp": data.get("timestamp"), "board_type": board_type,
            "trade_date": data.get("trade_date"), "stock_count": data.get("stock_count"), "items": items}


def hot_list(kind: str = "hot", period: str = "day") -> dict:
    path = "/api/a-share/special-data/hot-stock-list" if kind == "hot" else "/api/a-share/special-data/skyrocket-list"
    data = _call(path, {"period": period, "limit": 50})
    if data is None:
        d = _demo("hot", period=period)
        return {"source": "demo", "kind": kind, "period": period, "items": d["items"]}
    items = [{"thscode": x.get("thscode"), "ticker": x.get("ticker"), "name": x.get("name"),
              "rank": x.get("rank"), "heat": x.get("heat"), "rank_change": x.get("rank_change"),
              "rank_trend": x.get("rank_trend")} for x in (data.get("item") or [])]
    return {"source": "real", "timestamp": data.get("timestamp"), "kind": kind, "period": period,
            "items": items}


def _parse_anomaly(data: dict) -> dict:
    items = [{"stock_name": x.get("stock_name"), "thscode": x.get("thscode"),
              "analysis_content": x.get("analysis_content"),
              "keyword_list": x.get("keyword_list") or [], "tag_name": x.get("tag_name")}
             for x in (data.get("item") or [])]
    return {"source": "real", "timestamp": data.get("timestamp"), "items": items}


def anomaly_list(tag_codes: str = "") -> dict:
    """当日全部个股异动原因(可按标签过滤)"""
    params = {"tag_codes": tag_codes} if tag_codes else {}
    data = _call("/api/a-share/special-data/anomaly-analysis-list", params)
    if data is None:
        d = _demo("anomaly")
        return {"source": "demo", "items": d["items"]}
    return _parse_anomaly(data)


def anomaly_stock(thscodes: list = None) -> dict:
    """按代码批量查询当日个股异动原因"""
    codes = [c for c in (to_thscode(x) for x in (thscodes or [])) if c]
    if not codes:
        return {"source": "demo", "items": []}
    data = _call("/api/a-share/special-data/anomaly-analysis-stock", {"thscodes": ",".join(codes)})
    if data is None:
        d = _demo("anomaly")
        return {"source": "demo", "items": d["items"]}
    return _parse_anomaly(data)


def news_flash(limit: int = 12) -> dict:
    # A股栏目 tag_id=21103，首屏 seq="0"
    data = _call("/api/news/flash/list", {"tag_id": 21103, "seq": "0"})
    if data is None:
        d = _demo("news")
        return {"source": "demo", "items": d["items"][:limit]}
    items = []
    for x in (data.get("item") or data.get("items") or []):
        ts = x.get("create_time_ms") or x.get("publish_time_ms")
        ptime = ""
        if ts:
            try:
                ptime = _dt.datetime.fromtimestamp(int(ts) / 1000).strftime("%m-%d %H:%M")
            except Exception:
                ptime = ""
        tags = x.get("tags") or []
        tag_names = [t.get("name") for t in tags if isinstance(t, dict) and t.get("name")]
        items.append({
            "title": x.get("title") or x.get("content", ""),
            "summary": (x.get("summary") or x.get("content") or "")[:160],
            "publish_time": ptime or x.get("publish_time") or x.get("time") or "",
            "source": "同花顺快讯" + ("·" + "/".join(tag_names[:2]) if tag_names else ""),
            "url": x.get("encoded_url") or "",
        })
    return {"source": "real", "timestamp": data.get("timestamp"), "items": items[:limit]}


def notice_list(thscode: str, limit: int = 30) -> dict:
    """个股公告列表: 返回 [{seq,title,date,note_type,url}]。"""
    code = to_thscode(thscode)
    if not code:
        return {"source": "demo", "items": []}
    data = _call("/api/news/notice/list", {"thscode": code})
    if data is None:
        return {"source": "demo", "items": []}
    items = []
    for x in (data.get("items") or data.get("item") or []):
        items.append({
            "seq": x.get("seq"), "guid": x.get("guid"),
            "title": x.get("title") or "",
            "date": x.get("date") or "",
            "note_type": x.get("note_type") or "",
            "url": x.get("pc_url") or "",
        })
    return {"source": "real", "items": items[:limit]}


def financial_statements(thscode: str, period: str = "annual", limit: int = 5) -> dict:
    """三大财务报表多期序列: income/balance/cashflow。period=annual|quarterly。"""
    code = to_thscode(thscode)
    if not code:
        return {"source": "demo", "period": period, "income": [], "balance": [], "cashflow": []}
    out = {"source": "demo", "period": period, "income": [], "balance": [], "cashflow": []}
    mapping = [("/api/a-share/financials/income-statements", "income"),
               ("/api/a-share/financials/balance-sheets", "balance"),
               ("/api/a-share/financials/cash-flow-statements", "cashflow")]
    got = False
    for path, key in mapping:
        data = _call(path, {"thscode": code, "period": period, "limit": limit})
        if data is not None:
            out[key] = data.get("item") or []
            got = True
    if got:
        out["source"] = "real"
    return out


def income_batch(thscodes: list, period: str = "annual", limit: int = 1) -> dict:
    """批量利润表: 一次最多10只, 返回 {thscode: 最新一期核心指标}。

    供横截面排名批量补充基本面数据(营收/净利润/归母净利/EPS/净利率)。
    """
    codes = [c for c in (to_thscode(x) for x in thscodes) if c]
    if not codes:
        return {"source": "demo", "items": {}}
    out = {}
    for i in range(0, len(codes), 10):
        batch = codes[i:i + 10]
        data = _call("/api/a-share/financials/income-statements-batch",
                     {"thscodes": ",".join(batch), "period": period, "limit": limit})
        if not data:
            continue
        for grp in (data.get("item") or []):
            rows = grp.get("item") or []
            if not rows:
                continue
            r = rows[0]  # 最新一期
            def num(k):
                v = r.get(k)
                try:
                    return float(v) if v is not None else None
                except (ValueError, TypeError):
                    return None
            out[grp.get("thscode")] = {
                "fiscal_year": r.get("fiscal_year"),
                "fiscal_period": r.get("fiscal_period"),
                "operating_income": num("operating_income"),
                "net_profit": num("net_profit"),
                "parent_net_profit": num("parent_holder_net_profit"),
                "basic_eps": num("basic_eps"),
            }
    return {"source": "real" if out else "demo", "items": out}


_BATCH_STATEMENT_PATHS = {
    "income": "/api/a-share/financials/income-statements-batch",
    "balance": "/api/a-share/financials/balance-sheets-batch",
    "cashflow": "/api/a-share/financials/cash-flow-statements-batch",
}


def statement_batch(kind: str, thscodes: list, period: str = "annual", limit: int = 2) -> dict:
    """批量三大报表原始行（最新在前），供横截面批量计算基本面指标。"""
    path = _BATCH_STATEMENT_PATHS.get(kind)
    codes = [c for c in (to_thscode(x) for x in thscodes) if c]
    if not path or not codes:
        return {"source": "demo", "items": {}}
    out = {}
    for i in range(0, len(codes), 10):
        batch = codes[i:i + 10]
        data = _call(path, {"thscodes": ",".join(batch), "period": period, "limit": limit})
        if not data:
            continue
        for grp in (data.get("item") or []):
            rows = grp.get("item") or []
            if rows:
                out[grp.get("thscode")] = rows[:limit]
    return {"source": "real" if out else "demo", "items": out}


def corporate_actions(thscode: str) -> dict:
    """公司行动: 现金分红/送股事件流。"""
    code = to_thscode(thscode)
    if not code:
        return {"source": "demo", "items": []}
    data = _call("/api/a-share/corporate-actions/adjustment-factors", {"thscode": code})
    if data is None:
        return {"source": "demo", "items": []}
    items = []
    for x in (data.get("item") or []):
        ex = x.get("ex_date_ms")
        ex_date = ""
        if ex:
            try:
                ex_date = _dt.datetime.fromtimestamp(int(ex) / 1000).strftime("%Y-%m-%d")
            except Exception:
                pass
        items.append({"ex_date": ex_date,
                      "dividend": x.get("dividend_per_share") or 0,
                      "bonus": x.get("per_share_bonus") or 0})
    return {"source": "real", "items": items}


def status() -> dict:
    return {
        "configured": has_key(),
        "key_masked": key_masked(),
        "base": BASE,
        "source": "real" if has_key() else "demo",
        "repo": "https://github.com/Hithink-Tech-Org/Financial-API",
        "docs": "https://fuyao.aicubes.cn/docs/",
        "admin": "https://fuyao.aicubes.cn/admin/",
        "capabilities": ["行情快照", "历史K线", "估值PE/PB/PS/PCF", "财务指标", "三大财务报表", "分红送配",
                         "个股公告", "涨停/跌停/炸板/连板天梯", "龙虎榜", "热榜/飙升榜", "个股异动解读", "资讯快讯"],
    }
