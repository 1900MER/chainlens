"""区间累计涨跌幅（5 / 10 / 15 / 30 / 60 个交易日）。

口径：ret_n = (最新收盘 / 第 n 个交易日前收盘价 - 1) × 100，即跨越 n 个涨跌区间。
按 A 股一周 5 个交易日对齐：5日≈1周、10日≈2周、15日≈3周、30日≈1.5个月、60日≈3个月。
- 板块指数：同花顺 Fuyao 指数日 K（/api/a-share-index/prices/historical）
- 个股：腾讯前复权日 K（qfqday），失败回退 Fuyao 个股日 K
结果缓存 15 分钟（非交易时段 2 小时），避免频繁重拉历史 K 线。
"""
import datetime as dt
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter

import fuyao


def _make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
        "Referer": "https://gu.qq.com/",
    })
    ad = HTTPAdapter(pool_connections=64, pool_maxsize=64, max_retries=1)
    s.mount("https://", ad)
    s.mount("http://", ad)
    return s


_HTTP = _make_session()

RET_TTL = 15 * 60
OFF_RET_TTL = 2 * 3600
RET_VER = 2
WINDOW_DAYS = (5, 10, 15, 30, 60)
DISK_FILE = Path(__file__).resolve().parent / "data" / "period_returns_cache.json"
_STOCK_RET = {}   # thscode -> {"5": v, "10": v, "15": v, "30": v, "60": v, "ts": float, "v": 2}
_BOARD_RET = {}   # 同上
_LOCK = threading.Lock()
_STOCK_FETCH_LOCK = threading.Lock()
_DISK_LOADED = False


def _is_trading_now():
    try:
        now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
        if now.weekday() >= 5:
            return False
        hm = now.hour * 100 + now.minute
        return 915 <= hm <= 1530
    except Exception:
        return False


def _ttl():
    return RET_TTL if _is_trading_now() else OFF_RET_TTL


def _load_disk():
    global _DISK_LOADED
    if _DISK_LOADED:
        return
    _DISK_LOADED = True
    try:
        if DISK_FILE.exists():
            data = json.loads(DISK_FILE.read_text())
            now = time.time()
            ttl = _ttl()
            with _LOCK:
                for k, v in (data.get("board") or {}).items():
                    if v.get("v") == RET_VER and now - float(v.get("ts") or 0) < ttl:
                        _BOARD_RET[k] = v
                for k, v in (data.get("stock") or {}).items():
                    if v.get("v") == RET_VER and now - float(v.get("ts") or 0) < ttl:
                        _STOCK_RET[k] = v
    except Exception:
        pass


_LAST_DISK_SAVE = [0.0]


def _save_disk(force=False):
    try:
        now0 = time.time()
        if not force and now0 - _LAST_DISK_SAVE[0] < 60:
            return
        with _LOCK:
            now = time.time()
            b = {k: v for k, v in _BOARD_RET.items() if now - v["ts"] < OFF_RET_TTL}
            st = {k: v for k, v in _STOCK_RET.items() if now - v["ts"] < OFF_RET_TTL}
            payload = json.dumps({"board": b, "stock": st}, ensure_ascii=False)
            _LAST_DISK_SAVE[0] = now0
        DISK_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = DISK_FILE.with_suffix(".json.tmp")
        tmp.write_text(payload)
        tmp.replace(DISK_FILE)
    except Exception:
        pass

T_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Referer": "https://gu.qq.com/",
}
T_KLINE = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"


def _sina_key(thscode):
    c = str(thscode or "").upper()
    if "." in c:
        num, mkt = c.split(".")[:2]
        if mkt in ("SH", "SZ", "BJ"):
            return ("sh" if mkt == "SH" else ("sz" if mkt == "SZ" else "bj")) + num
        return None
    s = fuyao.from_thscode(c)
    return s


def _returns_from_closes(closes):
    out = {}
    for n in WINDOW_DAYS:
        if len(closes) >= n + 1 and closes[-1] is not None and closes[-1 - n]:
            base = float(closes[-1 - n])
            last = float(closes[-1])
            out[str(n)] = round((last / base - 1) * 100, 2) if base > 0 else None
        else:
            out[str(n)] = None
    out["v"] = RET_VER
    return out


def _pub_ret(r):
    return {str(n): (r or {}).get(str(n)) for n in WINDOW_DAYS}


def _cache_fresh(it, now, ttl):
    return bool(it and it.get("v") == RET_VER and now - it["ts"] < ttl)


def _stock_closes_tx(thscode):
    s = _sina_key(thscode)
    if not s:
        return []
    for param in (f"{s},day,,,75,qfq", f"{s},day,,,75,"):
        # 第二组（不复权 day）主要兜底北交所等 qfq 无数据的标的
        for _ in range(2 if param.endswith("qfq") else 1):
            try:
                r = _HTTP.get(T_KLINE, params={"param": param}, timeout=8)
                if r.status_code != 200:
                    continue
                node = (r.json().get("data") or {}).get(s) or {}
                arr = node.get("qfqday") or node.get("day") or []
                closes = [float(x[2]) for x in arr if len(x) > 2 and x[2] is not None]
                if len(closes) >= 8:
                    return closes
            except Exception:
                continue
        # 沪深主板优先前复权，不急于使用不复权数据（避免除权误差）
        if not s.startswith("bj"):
            break
    return []


def _stock_closes_fy(thscode):
    try:
        h = fuyao.historical(thscode, 75)
        o = h.get("ohlc") or []
        return [x[1] for x in o if x and x[1]]
    except Exception:
        return []


def stock_returns(thscodes, force=False):
    """返回 {thscode: {"5":.., "10":.., "15":.., "30":.., "60":..}}，仅对缓存内没有的代码发起请求。"""
    codes = list(dict.fromkeys(c for c in thscodes if c))
    _load_disk()
    now = time.time()
    ttl = _ttl()
    out = {}
    with _LOCK:
        need = []
        for c in codes:
            it = _STOCK_RET.get(c)
            if _cache_fresh(it, now, ttl):
                out[c] = _pub_ret(it)
            else:
                need.append(c)

    if need:
        if not _STOCK_FETCH_LOCK.acquire(blocking=False):
            return out  # 已有其他线程在批量拉取，直接返回当前已命中部分
        try:
            # 二次检查缓存（可能刚被另一线程写入）
            still_need = []
            with _LOCK:
                for c in need:
                    it = _STOCK_RET.get(c)
                    if _cache_fresh(it, time.time(), ttl):
                        out[c] = _pub_ret(it)
                    else:
                        still_need.append(c)
            if not still_need:
                return out

            def one(code):
                closes = _stock_closes_tx(code)
                if len(closes) < 8:
                    closes = _stock_closes_fy(code)
                r = _returns_from_closes(closes)
                r["ts"] = now
                return code, r

            with ThreadPoolExecutor(max_workers=48) as pool:
                for code, r in pool.map(one, still_need):
                    # 若完全取不到，给短缓存避免连续打上游
                    if all(r.get(str(n)) is None for n in WINDOW_DAYS):
                        r["ts"] = now - ttl + 180
                    with _LOCK:
                        _STOCK_RET[code] = r
                    out[code] = _pub_ret(r)
            _save_disk()
        finally:
            _STOCK_FETCH_LOCK.release()
    return out


def stock_returns_cached(thscodes):
    """只读缓存（不触发网络拉取），用于后台预热期间快速返回部分结果。"""
    codes = list(dict.fromkeys(c for c in thscodes if c))
    _load_disk()
    now = time.time()
    ttl = _ttl()
    out = {}
    with _LOCK:
        for c in codes:
            it = _STOCK_RET.get(c)
            if _cache_fresh(it, now, ttl):
                out[c] = _pub_ret(it)
    return out


def cached_stock_count(thscodes):
    return len(stock_returns_cached(thscodes))


def _board_closes(code):
    end = fuyao._today_cn()
    tz = end.tzinfo
    end_dt = dt.datetime(end.year, end.month, end.day, 23, 59, 59, tzinfo=tz)
    sd = end - dt.timedelta(days=105)
    start_dt = dt.datetime(sd.year, sd.month, sd.day, 0, 0, 0, tzinfo=tz)
    params = {
        "thscode": code, "interval": "1d",
        "start": fuyao._ts_ms(start_dt), "end": fuyao._ts_ms(end_dt), "adjust": "forward",
    }
    d = fuyao._call("/api/a-share-index/prices/historical", params, retries=2)
    items = (d or {}).get("item") or []
    items = sorted(items, key=lambda x: x.get("date_ms") or 0)
    return [float(x["close_price"]) for x in items if x.get("close_price")]


def board_returns(board_codes, force=False):
    """板块指数 5/10/15/30/60 日累计涨跌幅，返回 {board_code: {"5":.., "10":.., ...}}。"""
    codes = list(dict.fromkeys(c for c in board_codes if c))
    _load_disk()
    now = time.time()
    ttl = _ttl()
    out = {}
    with _LOCK:
        need = []
        for c in codes:
            it = _BOARD_RET.get(c)
            if _cache_fresh(it, now, ttl):
                out[c] = _pub_ret(it)
            else:
                need.append(c)

    if need and fuyao.has_key():
        def one(code):
            r = _returns_from_closes(_board_closes(code))
            r["ts"] = now
            return code, r

        with ThreadPoolExecutor(max_workers=18) as pool:
            for code, r in pool.map(one, need):
                if all(r.get(str(n)) is None for n in WINDOW_DAYS):
                    r["ts"] = now - ttl + 300
                with _LOCK:
                    _BOARD_RET[code] = r
                out[code] = _pub_ret(r)
        _save_disk()
    return out


_WARM_STARTED = False


def warm_board_cache_loop(get_codes, interval_trading=20 * 60, interval_off=2 * 3600):
    """后台定时预热全板块多窗口收益，避免用户首次切换等待。"""
    global _WARM_STARTED
    if _WARM_STARTED:
        return
    _WARM_STARTED = True

    def run():
        import random
        time.sleep(5 + random.randint(0, 5))
        while True:
            try:
                codes = get_codes()
                if codes:
                    board_returns(codes)
            except Exception:
                pass
            time.sleep(interval_trading if _is_trading_now() else interval_off)

    threading.Thread(target=run, daemon=True).start()


_WARM_STOCK_STARTED = False


def warm_stock_cache_loop(get_codes, initial_delay=180):
    """后台兜底预热全市场个股多窗口收益（主力窗口指标缓存已同步回填该缓存）。"""
    global _WARM_STOCK_STARTED
    if _WARM_STOCK_STARTED:
        return
    _WARM_STOCK_STARTED = True

    def run():
        time.sleep(initial_delay)
        while True:
            try:
                codes = get_codes()
                if codes:
                    stock_returns(codes)
            except Exception:
                pass
            time.sleep(20 * 60 if _is_trading_now() else OFF_RET_TTL)

    threading.Thread(target=run, daemon=True).start()

