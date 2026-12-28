"""全市场个股（沪深北 A 股）实时行情 + 今日 / 5日 / 10日 / 15日 / 30日 / 60日窗口指标与跨窗口对比。

- 代码与名称：Fuyao 全量 A 股代码表（6 小时缓存，落盘兜底）
- 实时行情：腾讯 qt.gtimg.cn 批量行情（连接池并发，80 只/批），全市场约 2 秒
- 区间涨跌：period_returns.stock_returns（前复权日 K，后台自动预热全市场）
"""
import json
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter

import fuyao
import period_returns
import window_metrics
from crossrank import market_of

# 各窗口指标双榜的人性化标题（左榜取数值最高20，右榜取数值最低20）
METRIC_RANK_LABELS = {
    "ret": ("领涨", "领跌"),
    "up_ratio": ("红盘最多", "绿盘最多"),
    "vol": ("波动最剧烈", "走势最平稳"),
    "amp": ("振幅最大", "振幅最小"),
    "mdd": ("回撤最深", "最抗跌"),
    "mvr": ("动量波动比最高", "动量波动比最低"),
    "amt_ratio": ("放量最明显", "缩量最明显"),
    "avg_amt": ("日均成交最高", "日均成交最低"),
    "ret_no_max": ("剔单日最高", "剔单日最低"),
    "top_day_share": ("最依赖单日", "涨幅最均匀"),
    "vol_surge": ("爆量最突出", "量能最清淡"),
    "prev_60d_ret": ("前期最强", "前期最弱"),
}
M_SORT_FIELDS = {m["key"]: "m_" + m["key"] for m in window_metrics.WINDOW_METRICS}
METRIC_RANK_LABELS.update({
    "med_ret": ("中位涨幅最高", "中位涨幅最低"),
    "trim_ret": ("去极值涨幅最高", "去极值涨幅最低"),
    "mad": ("典型波幅最大", "典型波幅最小"),
    "rmvr": ("稳健动量比最高", "稳健动量比最低"),
    "eff_ratio": ("涨势最直", "跌势最直"),
    "up_vol_share": ("涨日量占比最高", "涨日量占比最低"),
    "dist_high": ("最接近区间高点", "距高点回落最深"),
    "underwater": ("水下时间最长", "最少时间在水下"),
    "excess_ret": ("超额收益最高", "超额收益最低"),
    "win_rate": ("跑赢天数最多", "跑赢天数最少"),
    "robust_score": ("稳健综合分最高", "稳健综合分最低"),
})
QUALITY_FILTER_MAP = {
    "steady": {"steady_trend", "steady_recent"},
}

UNIVERSE_FILE = Path(__file__).resolve().parent / "data" / "market_universe.json"
UNIVERSE_TTL = 6 * 3600

_U_CACHE = {"ts": 0.0, "items": []}
_Q_CACHE = {"ts": 0.0, "data": {}}
_LOCK = threading.Lock()

TX_QUOTE = "https://qt.gtimg.cn/q={}"


def _make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
        "Referer": "https://gu.qq.com/",
    })
    ad = HTTPAdapter(pool_connections=32, pool_maxsize=32, max_retries=1)
    s.mount("https://", ad)
    s.mount("http://", ad)
    return s


_HTTP = _make_session()


def universe(force=False):
    """返回 [{code: '600000.SH', sina: 'sh600000', name: '浦发银行', market: '沪主板'}]"""
    now = time.time()
    with _LOCK:
        if not force and _U_CACHE["items"] and now - _U_CACHE["ts"] < UNIVERSE_TTL:
            return _U_CACHE["items"]

    items = []
    try:
        for x in fuyao.tickers_all():
            ths = x.get("thscode") or ""
            if not ths or (x.get("asset_type") not in (None, "a-share")):
                continue
            sina = fuyao.from_thscode(ths)
            if not sina or not sina.startswith(("sh", "sz", "bj")):
                continue
            name = (x.get("name") or "").strip()
            if not name:
                continue
            items.append({"code": ths.upper(), "sina": sina.lower(), "name": name,
                          "market": market_of(sina)})
    except Exception:
        items = []

    if not items and UNIVERSE_FILE.exists():
        try:
            saved = json.loads(UNIVERSE_FILE.read_text())
            if isinstance(saved, list):
                items = saved
        except Exception:
            pass

    if items:
        with _LOCK:
            _U_CACHE.update(ts=now, items=items)
        try:
            UNIVERSE_FILE.parent.mkdir(parents=True, exist_ok=True)
            UNIVERSE_FILE.write_text(json.dumps(items, ensure_ascii=False))
        except Exception:
            pass
    return items


def _parse_tx_line(ths_by_sina, line):
    if '"' not in line or "=" not in line:
        return None
    var = line.split("=", 1)[0].strip()
    sina = var.split("_")[-1].lower()
    ths = ths_by_sina.get(sina)
    if not ths:
        return None
    f = line.split('"')[1].split("~")
    if len(f) < 50:
        return None

    def num(idx, default=None):
        try:
            v = f[idx]
            return float(v) if v not in ("", "-") else default
        except (ValueError, IndexError):
            return default

    price = num(3)
    change = num(32)
    if not price or price <= 0:
        price, change = None, None
    return ths, {
        "price": price,
        "change": round(change, 2) if change is not None else None,
        "amplitude": num(43),
        "turnover": num(38),
        "volume_ratio": num(49),
        "amount": round((num(37, 0) or 0) / 10000, 2),   # 万元 -> 亿
        "float_mv": num(44),                              # 亿
        "total_mv": num(45),                              # 亿（总市值）
        "pe_ttm": num(39),
        "pb": num(46),
    }


def _fetch_quotes_uncached(items):
    ths_by_sina = {it["sina"]: it["code"] for it in items}
    batches = [[it["sina"] for it in items[i:i + 80]] for i in range(0, len(items), 80)]

    def fetch(batch):
        out = {}
        for _ in range(2):
            try:
                r = _HTTP.get(TX_QUOTE.format(",".join(batch)), timeout=10)
                r.encoding = "gbk"
                for line in r.text.split(";"):
                    parsed = _parse_tx_line(ths_by_sina, line.strip())
                    if parsed:
                        out[parsed[0]] = parsed[1]
                if out:
                    break
            except Exception:
                continue
        return out

    data = {}
    with ThreadPoolExecutor(max_workers=16) as pool:
        for part in pool.map(fetch, batches):
            data.update(part)
    return data


def quotes_all(force=False):
    now = time.time()
    ttl = 60 if period_returns._is_trading_now() else 10 * 60
    with _LOCK:
        if not force and _Q_CACHE["data"] and now - _Q_CACHE["ts"] < ttl:
            return _Q_CACHE["data"]
    items = universe()
    data = _fetch_quotes_uncached(items) if items else {}
    if data:
        with _LOCK:
            _Q_CACHE.update(ts=time.time(), data=data)
    return data or _Q_CACHE["data"]


def all_codes():
    return [it["code"] for it in universe()]


def _win_num(v, default=30):
    try:
        n = int(v)
        return n if n in window_metrics.WINDOW_DAYS else default
    except Exception:
        return default


RET_FIELDS = tuple(f"ret_{n}d" for n in window_metrics.WINDOW_DAYS)
SORT_KEYS = ({"change", "price", "amount", "turnover", "volume_ratio", "amplitude", "float_mv",
              "pe_ttm", "pb", "cur_pct", "mom_accel", "pos_win_n"}
             | set(RET_FIELDS) | set(M_SORT_FIELDS.values())
             | {f"cw_{n}" for n in window_metrics.WINDOW_DAYS} | {"ref_ret"})


def build(window="1d", market="全部", exclude_st=False, exclude_suspended=False,
          q="", sort="", order="desc", page=1, page_size=50, sync_ret=False, metric="ret",
          quality="all", resonance="all", res_short=5, res_long=30, ref_window="30d",
          cw_stage="all", cmp_view="raw"):
    is_compare = window == "compare"
    win = window if window in window_metrics.VALID_CROSS_WINDOWS else "1d"
    win_n = int(win[:-1]) if win != "1d" else None
    ref_n = _win_num(str(ref_window or "30d").replace("d", ""), 30)
    ref_ns = str(ref_n)
    sn, ln = _win_num(res_short, 5), _win_num(res_long, 30)
    cmp_view = "pct" if cmp_view == "pct" else "raw"
    mkey = metric if metric in M_SORT_FIELDS else "ret"
    m_sort_field = M_SORT_FIELDS[mkey]
    has_trend = is_compare or win != "1d"

    items = universe()
    quotes = quotes_all()
    codes = [it["code"] for it in items]

    # 窗口指标统一从 window_metrics 缓存读取（后台已预热/异步补拉），旧涨幅缓存仅作回填兜底
    rets = period_returns.stock_returns_cached(codes)
    wm_map = window_metrics.get_metrics(codes, sync=bool(sync_ret))
    wm_cached_n = sum(1 for c in codes if c in wm_map)
    ret_cached_n = wm_cached_n

    target_ns = ref_ns if is_compare else (str(win_n) if win_n else None)
    rows = []
    for it in items:
        qd = quotes.get(it["code"]) or {}
        rr = rets.get(it["code"]) or {}
        wm_it = wm_map.get(it["code"]) or {}
        w = wm_it.get(target_ns) or {} if target_ns else {}
        row = {
            "code": it["code"],
            "key": it["sina"],
            "name": qd.get("name") or it["name"] or it["code"],
            "market": it["market"],
            "price": qd.get("price"),
            "change": qd.get("change"),
            "amount": qd.get("amount"),
            "turnover": qd.get("turnover"),
            "volume_ratio": qd.get("volume_ratio"),
            "amplitude": qd.get("amplitude"),
            "float_mv": qd.get("float_mv"),
            "pe_ttm": qd.get("pe_ttm"),
            "pb": qd.get("pb"),
            "_wm": wm_it,
        }
        for n in window_metrics.WINDOW_DAYS:
            wn = wm_it.get(str(n)) or {}
            row[f"ret_{n}d"] = wn.get("ret") if wn.get("ret") is not None else rr.get(str(n))
        for f in window_metrics.ALL_METRIC_FIELDS:
            row[f] = w.get(f[2:])
        if has_trend:
            row["m_ret"] = w.get("ret") if w.get("ret") is not None else row.get(f"ret_{ref_n}d" if is_compare else f"ret_{win_n}d")
            row["trend_tag"] = w.get("tag") or ""
            row["trend_label"] = w.get("tag_label") or ""
            row["trend_note"] = w.get("tag_note") or ""
        else:
            row["m_ret"] = row["change"]
        rows.append(row)

    window_metrics.attach_resonance(rows, sn, ln)
    window_metrics.attach_multi_window(rows)

    # 基础范围过滤（市场 + ST + 停牌 + 共振对）
    base_scope = []
    for r in rows:
        if market and market != "全部" and r["market"] != market:
            continue
        if exclude_st and ("ST" in r["name"].upper() or "退" in r["name"]):
            continue
        if exclude_suspended and r["change"] is None and r["price"] is None:
            continue
        if resonance and resonance != "all" and r.get("resonance") != resonance:
            continue
        base_scope.append(r)

    # 稳健综合分：单窗口模式针对当前窗口；跨窗口模式在 fill_compare_values 中按窗口分别计算
    if not is_compare and win != "1d":
        window_metrics.fill_robust_scores(base_scope)

    tag_counts = {}
    if has_trend:
        for r in base_scope:
            tg = r.get("trend_tag")
            if tg:
                tag_counts[tg] = tag_counts.get(tg, 0) + 1

    cw_summary = window_metrics.compute_cw_summary(base_scope) if is_compare else None

    # 性质过滤 + 跨窗口结构过滤
    scope = base_scope
    if has_trend and quality in ("steady", "no_pulse"):
        if quality == "steady":
            allow = {"steady_trend", "steady_recent"}
            scope = [r for r in scope if r.get("trend_tag") in allow]
        else:
            block = {"pulse", "breakout", "surge"}
            scope = [r for r in scope if r.get("trend_tag") not in block]
    if cw_stage and cw_stage != "all":
        scope = [r for r in scope if r.get("cw_stage") == cw_stage]

    if is_compare:
        window_metrics.fill_compare_values(scope, mkey)
        sk = sort if (sort in SORT_KEYS and (sort.startswith("cw_") or sort in ("mom_accel", "pos_win_n", "ref_ret", "price", "change", "amount") or sort in RET_FIELDS)) else f"cw_{ref_n}"
        for r in scope:
            r["_sv"] = window_metrics.compare_sort_value(r, sk, cmp_view, ref_n)
    else:
        default_sk = m_sort_field if win != "1d" else "change"
        sk = sort if (sort in SORT_KEYS and not sort.startswith("cw_") and sort != "ref_ret" and sort != "pos_win_n") else default_sk
        for r in scope:
            r["_sv"] = r.get(sk)

    def sorted_valid(lst, k, reverse=True):
        good = [r for r in lst if r.get(k) is not None]
        bad = [r for r in lst if r.get(k) is None]
        good.sort(key=lambda r: r[k], reverse=reverse)
        return good + bad

    # 概览统计基于当前排序指标的有效样本
    valid_w = [r for r in scope if r.get("_sv") is not None]
    vals = sorted(r["_sv"] for r in valid_w)
    up = sum(1 for v in vals if v > 0)
    down = sum(1 for v in vals if v < 0)
    mx = max(valid_w, key=lambda r: r["_sv"]) if valid_w else None
    mn = min(valid_w, key=lambda r: r["_sv"]) if valid_w else None
    summary = {
        "count": len(vals),
        "scope_count": len(scope),
        "avg": round(sum(vals) / len(vals), 2) if vals else None,
        "median": round(statistics.median(vals), 2) if vals else None,
        "up": up, "down": down, "flat": len(vals) - up - down,
        "up_ratio": round(up / len(vals) * 100, 1) if vals else None,
        "max_item": {"name": mx["name"], "code": mx["code"], "key": mx["key"], "val": mx["_sv"]} if mx else None,
        "min_item": {"name": mn["name"], "code": mn["code"], "key": mn["key"], "val": mn["_sv"]} if mn else None,
        "total_amount": round(sum(r.get("amount") or 0 for r in scope), 1),
        "missing": len(scope) - len(valid_w),
    }
    wk_ret = "change" if (win == "1d" and not is_compare) else f"ret_{ref_n if is_compare else win_n}d"
    ret_valid = [r[wk_ret] for r in scope if r.get(wk_ret) is not None]
    summary["ret_up"] = sum(1 for v in ret_valid if v > 0)
    summary["ret_down"] = sum(1 for v in ret_valid if v < 0)
    summary["ret_avg"] = round(sum(ret_valid) / len(ret_valid), 2) if ret_valid else None
    summary["ret_median"] = round(statistics.median(ret_valid), 2) if ret_valid else None
    summary["m_avg"] = summary["avg"]
    summary["m_median"] = summary["median"]

    window_metrics.fill_current_percentile(scope, "_sv")

    # 双榜：单窗口跟随当前指标；跨窗口对比跟随参考窗口下的当前指标
    if is_compare:
        good_top = sorted([r for r in scope if r.get("cw_val", {}).get(ref_ns) is not None],
                          key=lambda r: r["cw_val"][ref_ns], reverse=True)
    else:
        good_top = [r for r in sorted_valid(scope, "_sv", reverse=True) if r.get("_sv") is not None]
    top = good_top[:20]
    bottom = list(reversed(good_top[-20:]))

    window_stats = window_metrics.compute_window_stats(scope)

    detail = scope
    qs = (q or "").strip().lower()
    if qs:
        detail = [r for r in detail if qs in r["name"].lower() or qs in r["key"].lower() or qs in r["code"].lower()]
    rev = (order or "desc").lower() != "asc"
    detail_sorted = sorted_valid(detail, "_sv", reverse=rev)
    total_filtered = len(detail_sorted)
    ps = max(10, min(int(page_size or 50), 200))
    pg = max(1, int(page or 1))
    pages = max(1, (total_filtered + ps - 1) // ps)
    if pg > pages:
        pg = pages
    start = (pg - 1) * ps
    page_rows = detail_sorted[start:start + ps]

    return {
        "source": "腾讯行情 + Fuyao全量代码表 + 腾讯前复权日K",
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "quote_age": round(time.time() - _Q_CACHE["ts"], 1) if _Q_CACHE["ts"] else None,
        "window": "compare" if is_compare else win,
        "ref_window": f"{ref_n}d",
        "res_short": sn, "res_long": ln, "cw_stage": cw_stage, "cmp_view": cmp_view,
        "universe_total": len(rows),
        "sort": sk,
        "order": "asc" if not rev else "desc",
        "page": pg,
        "page_size": ps,
        "pages": pages,
        "filtered_total": total_filtered,
        "ret_cached": ret_cached_n if has_trend else None,
        "metric": mkey if has_trend else "change",
        "metric_defs": window_metrics.WINDOW_METRICS,
        "rank_labels": METRIC_RANK_LABELS.get(mkey, ("领涨", "领跌")) if has_trend else ["领涨", "领跌"],
        "wm_cached": wm_cached_n if has_trend else None,
        "quality": quality if has_trend else "all",
        "tag_counts": tag_counts if has_trend else {},
        "cw_summary": cw_summary,
        "window_stats": window_stats,
        "summary": summary,
        "top": window_metrics.clean_public(top),
        "bottom": window_metrics.clean_public(bottom),
        "rows": window_metrics.clean_public(page_rows),
    }


_MARKET_WARM_STARTED = False


def warm_market_loop():
    """后台定时刷新全市场行情快照（区间收益预热由 period_returns.warm_stock_cache_loop 负责）。"""
    global _MARKET_WARM_STARTED
    if _MARKET_WARM_STARTED:
        return
    _MARKET_WARM_STARTED = True

    def run():
        time.sleep(6)
        while True:
            try:
                quotes_all()
            except Exception:
                pass
            time.sleep(50 if period_returns._is_trading_now() else 600)

    threading.Thread(target=run, daemon=True).start()
