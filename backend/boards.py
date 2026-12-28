"""
板块/概念/产业链数据层（基于同花顺 Fuyao）
- 板块清单：本地 board_catalog.json（concept/industry/region）
- 个股→板块反查、板块→成分股、板块行情：Fuyao REST
"""
import json
import time
import threading
from pathlib import Path
import fuyao

BASE = Path(__file__).parent
CATALOG_FILE = BASE / "data" / "board_catalog.json"

# 板块清单（本地缓存 + 内存索引）
_CATALOG = {"by_name": {}, "by_code": {}, "loaded": False}

def _ensure_catalog():
    if _CATALOG["loaded"]:
        return
    try:
        raw = json.load(open(CATALOG_FILE))
        for typ, items in raw.items():
            for x in items:
                name, code = x.get("name"), x.get("code")
                if not name or not code:
                    continue
                _CATALOG["by_name"][name] = {"code": code, "name": name, "type": typ}
                _CATALOG["by_code"][code] = {"code": code, "name": name, "type": typ}
    except Exception:
        pass
    _CATALOG["loaded"] = True


def board_by_name(name: str):
    _ensure_catalog()
    return _CATALOG["by_name"].get(name)


def board_by_code(code: str):
    _ensure_catalog()
    return _CATALOG["by_code"].get(code)


def catalog_items(typ: str = "") -> list:
    """板块清单: typ 为空返回全部，否则 concept/cn_concept/industry/region。"""
    _ensure_catalog()
    alias = {"cn_concept": "concept", "概念": "concept", "行业": "industry", "地域": "region"}
    typ = alias.get(typ, typ)
    out = []
    for name, b in _CATALOG["by_name"].items():
        if typ and b.get("type") != typ:
            continue
        out.append(b)
    return out


# 全量板块行情缓存（榜单用）
_RANK_CACHE = {}
_RANK_TTL = 90


# 个股反查板块缓存
_BY_STOCK_CACHE = {}   # thscode -> {"items":..., "ts":...}
_BY_STOCK_TTL = 1800   # 30分钟（板块归属不频繁变）
_LOCK = threading.Lock()


def boards_by_stock(thscode: str) -> list:
    """个股所属板块: 返回 [{code,name,type}]，type=cn_concept/industry/region。"""
    code = fuyao.to_thscode(thscode)
    if not code:
        return []
    now = time.time()
    c = _BY_STOCK_CACHE.get(code)
    if c and now - c["ts"] < _BY_STOCK_TTL:
        return c["items"]
    data = fuyao._call("/api/a-share-index/constituents/ths-index-list-by-stock", {"thscode": code})
    items = []
    if data:
        for grp in (data.get("item") or []):
            for x in (grp.get("index_list") or []):
                items.append({"code": x.get("thscode"), "name": x.get("name"),
                              "type": x.get("type") or ""})
    with _LOCK:
        _BY_STOCK_CACHE[code] = {"items": items, "ts": now}
    return items


# 板块成分股缓存
_CONST_CACHE = {}
_CONST_TTL = 1800


def board_constituents(thscode: str) -> list:
    """板块成分股: 返回 [{code,ticker,name}]。"""
    if not thscode:
        return []
    now = time.time()
    c = _CONST_CACHE.get(thscode)
    if c and now - c["ts"] < _CONST_TTL:
        return c["items"]
    data = fuyao._call("/api/a-share-index/constituents/ths-stock-list", {"thscode": thscode})
    items = []
    if data:
        for x in (data.get("item") or []):
            items.append({"code": x.get("thscode"), "ticker": x.get("ticker"), "name": x.get("name")})
    with _LOCK:
        _CONST_CACHE[thscode] = {"items": items, "ts": now}
    return items


def board_snapshot(thscodes: list) -> dict:
    """板块行情快照: 返回 {thscode:{change,volume,turnover,price}}，change 为涨跌幅%。"""
    codes = [c for c in thscodes if c]
    if not codes:
        return {}
    out = {}
    # 分批（每批50）
    for i in range(0, len(codes), 50):
        batch = codes[i:i+50]
        data = fuyao._call("/api/a-share-index/prices/snapshot", {"thscodes": ",".join(batch)})
        if not data:
            continue
        for x in (data.get("item") or []):
            out[x.get("thscode")] = {
                "price": x.get("last_price"),
                "change": x.get("price_change_ratio_pct"),
                "volume": x.get("volume"),
                "turnover": x.get("turnover"),
            }
    return out


def board_ranking(typ: str = "", limit: int = 20) -> dict:
    """全市场板块涨跌榜：返回涨幅前/后各 limit 个板块。typ 为空=全部。"""
    now = time.time()
    c = _RANK_CACHE.get(typ or "all")
    if c and now - c["ts"] < _RANK_TTL:
        return c["data"]
    items = catalog_items(typ)
    snaps = board_snapshot([b["code"] for b in items])
    rows = []
    for b in items:
        s = snaps.get(b["code"], {})
        ch = s.get("change")
        if ch is None:
            continue
        rows.append({"code": b["code"], "name": b["name"], "type": b.get("type", ""),
                     "change": round(float(ch), 2), "turnover": s.get("turnover")})
    rows.sort(key=lambda x: x["change"], reverse=True)
    total = len(rows)
    up = sum(1 for r in rows if r["change"] > 0)
    down = sum(1 for r in rows if r["change"] < 0)
    data = {"total": total, "up": up, "down": down,
            "top": rows[:limit], "bottom": rows[-limit:][::-1] if total > limit else [],
            "all": rows}
    with _LOCK:
        _RANK_CACHE[typ or "all"] = {"data": data, "ts": now}
    return data


def stock_rank_in_board(thscode: str, board_code: str) -> dict:
    """个股在指定板块内的今日涨幅排名。"""
    members = board_constituents(board_code)
    if not members:
        return {}
    codes = [m["code"] for m in members if m.get("code")]
    quotes = fuyao.snapshot(codes).get("quotes", {}) if fuyao.has_key() else {}
    rows = []
    for m in members:
        q = quotes.get(m.get("code"), {})
        ch = q.get("change")
        if ch is None:
            continue
        rows.append({"code": m["code"], "name": m.get("name"), "change": round(float(ch), 2)})
    rows.sort(key=lambda x: x["change"], reverse=True)
    target = (fuyao.to_thscode(thscode) or "").upper()
    for i, r in enumerate(rows):
        if (r["code"] or "").upper() == target:
            return {"rank": i + 1, "total": len(rows), "change": r["change"],
                    "top": rows[:5]}
    return {"rank": None, "total": len(rows), "top": rows[:5]}
