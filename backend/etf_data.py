"""ETF 全市场行情与主要指数：新浪财经 ETF 列表 + 腾讯指数快照。

不使用演示数据；上游失败时返回明确错误，由前端提示重试。
"""
import datetime as dt
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

SINA_LIST = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"
SINA_KLINE = "https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
SINA_KLINE_BACKUP = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
SINA_COUNT = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeStockCount"
TENCENT_QUOTE = "https://qt.gtimg.cn/q={}"
TENCENT_KLINE = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn/"}
T_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
TTL = 60
UNIVERSE_TTL = 12 * 3600
UNIVERSE_FILE = Path(__file__).resolve().parent / "data" / "etf_universe.json"
_CACHE = {"ts": 0, "items": []}
_UNIVERSE = {"ts": 0, "symbols": []}
_LOCK = threading.Lock()
_U_LOCK = threading.Lock()

INDICES = [
    ("sh000001", "上证指数", "沪市整体"), ("sz399001", "深证成指", "深市整体"),
    ("sz399006", "创业板指", "成长风格"), ("sh000300", "沪深300", "大盘核心"),
    ("sh000688", "科创50", "硬科技"), ("sh000852", "中证1000", "小盘风格"),
]


def _num(v, default=None):
    try:
        return float(v) if v is not None and v != "" else default
    except (TypeError, ValueError):
        return default


# 细分主题：按基金简称关键词做多标签归类，用于「找同方向 ETF」，不代表官方指数分类或持仓纯度。
# 名称常带基金公司简称，先剔除易误伤的「中银证券」再匹配。
THEME_RULES = [
    ("机器人", ("机器人", "ROBOT")),
    ("人工智能", ("人工智能", "人工智", "AIGC", "算力", "大模型", "AI", "智能")),
    ("半导体芯片", ("半导体", "半导", "芯片", "集成电路")),
    ("通信", ("通信", "5G", "光模块", "电信")),
    ("软件互联网", ("软件", "创软", "工软", "计算机", "云计算", "云ETF", "云50", "云", "大数据", "数据", "信创", "网络安全", "信息安全", "信息", "信安", "互联网", "互联", "物联网", "物联", "TMT", "线上", "数字")),
    ("传媒游戏", ("传媒", "游戏", "动漫", "影视", "文娱")),
    ("电子", ("消费电子", "消电", "电子")),
    ("金融科技", ("金融科技", "金科", "科技金融")),
    ("创新药", ("创新药",)),
    ("医药医疗", ("医药", "医疗", "生物", "疫苗", "中药", "器械", "健康", "生科", "港医", "药ETF", "医保")),
    ("军工航天", ("军工", "国防", "航天", "航空", "卫星", "船舶", "通航")),
    ("证券", ("证券", "券商")),
    ("银行", ("银行",)),
    ("金融", ("银行", "保险", "金融", "非银")),
    ("新能源", ("新能源", "新能", "碳中和", "绿色能源", "双碳", "低碳", "绿电")),
    ("光伏", ("光伏",)),
    ("电池储能", ("电池", "储能", "锂电")),
    ("电力公用", ("电力", "电网", "绿电", "公用", "水务", "环保", "燃气")),
    ("汽车", ("汽车", "智能车", "整车", "汽零", "智能驾驶", "智车", "车联网", "电动车")),
    ("消费", ("消费", "食品", "饮料", "酒", "家电", "家用电器", "零售", "旅游", "酒店", "商贸", "饮食", "教育", "养老", "国货")),
    ("黄金", ("黄金", "金ETF", "上海金")),
    ("有色资源", ("有色", "稀土", "稀有金属", "稀金属", "稀金", "稀有金", "工业金属", "矿业", "矿ETF", "资源", "矿产", "矿")),
    ("新材料", ("新材料", "新材", "材料")),
    ("煤炭钢铁", ("煤炭", "钢铁")),
    ("化工", ("化工", "化学")),
    ("农业", ("农业", "养殖", "畜牧", "饲料", "农牧", "粮食")),
    ("地产基建", ("地产", "房地产", "基建", "建材", "建筑")),
    ("央企国企", ("央企", "国企", "国资", "中国国企")),
    ("机械制造", ("工程机械", "工业母机", "机床", "高端制造", "高端装备", "机械", "智能制造")),
    ("红利低波", ("红利低波", "低波红利")),
    ("红利", ("红利", "高股息", "股息", "红主动")),
    ("低波", ("低波",)),
    ("自由现金流", ("现金流", "自由现金")),
    ("价值", ("价值",)),
    ("成长", ("成长",)),
    ("质量基本面", ("质量", "基本面", "品质")),
    ("指数增强", ("增强", "指增", "1000增", "创增")),
    ("ESG", ("ESG", "可持续", "责任")),
    ("主动策略", ("主动", "均衡", "景气", "开放共赢")),
    ("科技", ("科技",)),
    ("港股", ("港股", "恒生", "恒指", "恒科", "恒港", "中概", "香港", "H股", "HK", "港车", "港医", "港科", "港信息", "港创", "港低", "港红", "港汽车", "港消费")),
    ("美股", ("纳指", "纳100", "纳斯达克", "标普", "美国", "道琼斯")),
    ("日本", ("日经", "日本", "东证")),
    ("欧洲", ("德国", "法国", "欧洲")),
    ("亚太", ("亚太", "韩国", "中韩")),
    ("新兴市场", ("东南亚", "沙特", "印度", "越南", "巴西", "新兴亚洲")),
    ("全球", ("全球", "海外")),
    ("油气", ("油气", "原油", "石油", "石化", "然气")),
    ("农产品", ("豆粕", "农产品", "饲料")),
    ("利率债", ("国债", "国开", "政金债", "利率债", "地债", "地方债")),
    ("信用债", ("信用债", "公司债", "城投", "信用")),
    ("科创债", ("科创债",)),
    ("可转债", ("转债",)),
    ("短债", ("短融",)),
    ("沪深300", ("300",)),
    ("中证500", ("500",)),
    ("中证1000", ("1000",)),
    ("中证2000", ("2000",)),
    ("中证A500", ("A500",)),
    ("中证A50", ("A50",)),
    ("科创指数", ("科创50", "科创100", "科创200", "科创板", "科创综指")),
    ("创业板", ("创业板", "创业", "创50", "创100", "创200", "创综", "创大盘", "创精选", "创300", "创增")),
    ("上证50", ("上证50",)),
    ("双创", ("双创", "科创创业")),
    ("中证800", ("中证800",)),
    ("深证100", ("深证100", "深100")),
    ("国证2000", ("国证2000", "GZ2000")),
    ("央视50", ("央视50",)),
    ("上证指数", ("上证综指", "上证指数")),
    ("北证50", ("北证50",)),
    ("上证180", ("上证180",)),
    ("上证380", ("上证380",)),
    ("上证580", ("上证580",)),
    ("中证100", ("中证100",)),
    ("A100", ("A100",)),
]

# 前端默认展示顺序：优先用户最常按方向查找的赛道与策略，其余可在「更多细分」查看。
THEME_ORDER = [
    "机器人", "人工智能", "半导体芯片", "红利", "红利低波", "自由现金流",
    "创新药", "医药医疗", "军工航天", "新能源", "光伏", "电池储能",
    "港股", "美股", "证券", "消费", "黄金", "沪深300", "中证500", "中证1000",
    "中证A500", "科创指数", "创业板", "上证50", "通信", "软件互联网",
    "传媒游戏", "电子", "银行", "金融", "汽车", "电力公用", "有色资源",
    "新材料", "煤炭钢铁", "化工", "农业", "地产基建", "央企国企", "机械制造",
    "金融科技", "低波", "价值", "成长", "质量基本面", "指数增强", "ESG", "主动策略",
    "科技", "日本", "欧洲", "亚太", "新兴市场", "全球", "油气", "农产品",
    "利率债", "信用债", "科创债", "可转债", "短债", "中证2000", "中证A50",
    "双创", "中证800", "深证100", "国证2000", "央视50", "上证指数", "北证50",
    "上证180", "上证380", "上证580", "中证100", "A100",
]
THEME_ORDER += [name for name, _ in THEME_RULES if name not in THEME_ORDER]


def _themes(name):
    n = (name or "").upper().replace("中银证券", "")
    out = []
    for theme, keywords in THEME_RULES:
        # 处理简称间的子串冲突：A500 不能再被识别成 A50 / 中证500。
        if theme in ("中证500", "中证A50") and ("A500" in n or (theme == "中证500" and "标普" in n)):
            continue
        if theme == "沪深300" and n.startswith(("创", "深")):
            continue
        # 科创50/科创100 里含「创50/创100」，不能误判为创业板。
        if theme == "创业板" and ("科创" in n or "双创" in n):
            continue
        if theme == "消费" and "货币" in n:
            continue
        if theme == "新材料" and any(k in n for k in ("建材", "建筑")):
            continue
        if any(k in n for k in keywords) and theme not in out:
            out.append(theme)
    return out


def _category(name):
    n = (name or "").upper()
    nn = n.replace("中银证券", "")
    # 「自由现金流」是策略 ETF，不能因为含「现金」被归到货币。
    if any(k in nn for k in ("货币", "添益", "日利", "保证金", "理财金")) or (
        "现金" in nn and "现金流" not in nn and "自由现金" not in nn
    ):
        return "货币"
    if any(k in nn for k in ("债", "国开", "信用", "利率", "城投", "短融")):
        return "债券"
    # 黄金股 / 黄金产业是股票指数，不是黄金商品。
    if any(k in nn for k in ("黄金股", "黄金产业", "黄金股票")):
        return "行业主题"
    if any(k in nn for k in ("黄金", "豆粕", "白银", "饲料", "上海金", "金ETF")):
        return "商品"
    if any(k in nn for k in ("恒生", "恒指", "恒科", "恒港", "港股", "H股", "香港", "HK", "纳指", "纳100", "纳斯达克", "标普", "日经", "德国", "法国", "沙特", "中概", "美国", "海外", "道琼斯", "亚太", "东南亚", "韩国", "中韩", "全球", "港车", "港医", "港科", "港信息", "港创", "港低", "港红", "港汽车", "港消费", "巴西", "新兴亚洲", "印度", "越南")):
        return "跨境"
    if any(k in nn for k in ("红利", "高股息", "股息", "低波", "价值", "成长", "现金流", "自由现金", "质量", "基本面", "品质", "ESG", "可持续", "责任", "主动", "均衡", "景气", "开放共赢")):
        return "策略"
    # 创业板AI / 双创AI 等是行业主题，不应仅因含「创业板 / 双创」被当作宽基。
    industry_hints = (
        "ROBOT", "机器人", "人工智能", "人工智", "AI", "半导体", "半导", "芯片",
        "集成电路", "通信", "5G", "电信", "软件", "创软", "工软", "计算机", "云计算",
        "云ETF", "云50", "大数据", "信创", "互联网", "互联", "物联网", "物联",
        "传媒", "游戏", "影视", "消费电子", "消电", "电子", "金融科技", "金科",
        "医药", "医疗", "生物", "疫苗", "中药", "创新药", "军工", "国防", "航天",
        "航空", "卫星", "船舶", "通航", "证券", "券商", "银行", "保险", "金融",
        "非银", "新能源", "新能", "光伏", "储能", "电池", "锂电", "电力", "电网",
        "绿电", "公用", "环保", "汽车", "智车", "汽车", "消费", "食品", "饮料",
        "家电", "旅游", "黄金", "上海金", "有色", "稀土", "稀金属", "稀金",
        "工业金属", "矿业", "煤炭", "钢铁", "化工", "农业", "养殖", "畜牧",
        "粮食", "农牧", "地产", "房地产", "基建", "建材", "建筑", "新材料",
        "新材", "工程机械", "工业母机", "机床", "高端制造", "高端装备", "机械",
        "智能制造", "石油", "石化", "油气", "教育", "养老",
    )
    if any(k in nn for k in industry_hints):
        return "行业主题"
    if any(k in nn for k in ("沪深300", "中证500", "中证1000", "中证2000", "上证50", "科创50", "科创100", "科创200", "科创创业", "科创板", "创业板", "创业", "创50", "创100", "创200", "创综", "创大盘", "创精选", "创300", "创增", "双创", "中证A50", "中证A500", "A500", "A50", "上证综指", "上证指数", "上证180", "上证380", "上证580", "深证成指", "深证", "深成", "深100", "深300", "深证100", "北证50", "国证2000", "GZ2000", "MSCI", "A股ETF", "沪港深", "央视50", "中证800", "中证100", "中证50", "A100", "300", "500", "1000", "2000")):
        return "宽基"
    return "行业主题"


def _scan_universe():
    """枚举沪深 ETF 代码段，用腾讯行情筛出存续 ETF，返回 sh/sz 代码列表。"""
    codes = []
    for pre, lo, hi in (("sh", 510000, 563999), ("sh", 588000, 589999), ("sz", 159000, 159999)):
        codes.extend(f"{pre}{i:06d}" for i in range(lo, hi + 1))

    def fetch(batch):
        for attempt in range(3):
            try:
                r = requests.get(TENCENT_QUOTE.format(",".join(batch)), headers=T_HEADERS, timeout=15)
                r.encoding = "gbk"
                out = []
                for line in r.text.split(";"):
                    m = re.search(r'v_(s[hz]\d{6})="(.*)"', line)
                    if not m:
                        continue
                    f = m.group(2).split("~")
                    if len(f) < 62 or f[61].strip() != "ETF":
                        continue
                    price = _num(f[3])
                    if not price or price <= 0:
                        continue
                    # 剔除早已退市/终止交易但残留最后收盘价的 ETF（行情日期距今天超过 15 天）
                    stamp = f[30] if len(f) > 30 else ""
                    try:
                        qd = dt.datetime.strptime(stamp[:8], "%Y%m%d").date()
                        if abs((dt.date.today() - qd).days) > 15:
                            continue
                    except Exception:
                        pass
                    out.append(m.group(1))
                return out
            except Exception:
                if attempt < 2:
                    time.sleep(0.4 * (attempt + 1))
        return []

    batches = [codes[i:i + 80] for i in range(0, len(codes), 80)]
    symbols = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for rows in pool.map(fetch, batches):
            symbols.extend(rows)
    return sorted(set(symbols))


def _load_universe(force=False):
    now = time.time()
    with _U_LOCK:
        if not force and _UNIVERSE["symbols"] and now - _UNIVERSE["ts"] < UNIVERSE_TTL:
            return list(_UNIVERSE["symbols"])
        disk = None
        try:
            if UNIVERSE_FILE.exists():
                data = json.loads(UNIVERSE_FILE.read_text())
                if data.get("symbols"):
                    disk = data
                    if not force and now - float(data.get("ts") or 0) < UNIVERSE_TTL:
                        _UNIVERSE.update(ts=float(data["ts"]), symbols=list(data["symbols"]))
                        return list(data["symbols"])
                    if not force and now - float(data.get("ts") or 0) >= UNIVERSE_TTL:
                        # 清单过期：先用旧清单提供行情，后台静默扫描补新，避免请求变慢
                        def _bg_refresh():
                            try:
                                syms = _scan_universe()
                                if syms:
                                    ts_new = time.time()
                                    UNIVERSE_FILE.write_text(json.dumps({"ts": ts_new, "symbols": syms}, ensure_ascii=False))
                                    with _U_LOCK:
                                        _UNIVERSE.update(ts=ts_new, symbols=syms)
                            except Exception:
                                pass
                        threading.Thread(target=_bg_refresh, daemon=True).start()
                        _UNIVERSE.update(ts=float(data["ts"]), symbols=list(data["symbols"]))
                        return list(data["symbols"])
        except Exception:
            disk = None
        scanned = []
        try:
            scanned = _scan_universe()
        except Exception:
            scanned = []
        if scanned:
            symbols, ts = scanned, now
            try:
                UNIVERSE_FILE.parent.mkdir(parents=True, exist_ok=True)
                UNIVERSE_FILE.write_text(json.dumps({"ts": ts, "symbols": symbols}, ensure_ascii=False))
            except Exception:
                pass
        elif disk:
            symbols, ts = list(disk.get("symbols") or []), float(disk.get("ts") or 0)
        else:
            raise RuntimeError("ETF 代码清单获取失败")
        _UNIVERSE.update(ts=ts, symbols=symbols)
        return list(symbols)


def _tencent_items(symbols):
    """腾讯批量行情：一次 80 只，取 ETF 全部字段。"""
    def fetch(batch):
        try:
            r = requests.get(TENCENT_QUOTE.format(",".join(batch)), headers=T_HEADERS, timeout=20)
            r.encoding = "gbk"
            rows = []
            for line in r.text.split(";"):
                m = re.search(r'v_(s[hz]\d{6})="(.*)"', line)
                if not m:
                    continue
                f = m.group(2).split("~")
                if len(f) < 62 or not f[1].strip():
                    continue
                rows.append((m.group(1), f))
            return rows
        except Exception:
            return []

    raw = []
    batches = [symbols[i:i + 80] for i in range(0, len(symbols), 80)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for rows in pool.map(fetch, batches):
            raw.extend(rows)
    items = []
    for sym, f in raw:
        price, prev = _num(f[3]), _num(f[4])
        if not price or price <= 0:
            continue
        high, low = _num(f[33]), _num(f[34])
        amount = (_num(f[37], 0) or 0) * 10000
        volume = (_num(f[6], 0) or 0) * 100
        cap = (_num(f[44], 0) or 0) * 1e8
        amp = _num(f[43])
        if amp is None and high is not None and low is not None and prev:
            amp = round((high - low) / prev * 100, 2)
        stamp = f[30] if len(f) > 30 else ""
        try:
            t = dt.datetime.strptime(stamp, "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            t = stamp
        name = f[1].strip()
        cat = _category(name)
        themes = _themes(name)
        items.append({
            "symbol": sym, "code": f[2], "name": name,
            "category": cat, "theme": themes[0] if themes else cat, "themes": themes,
            "price": price,
            "change": _num(f[31]), "change_pct": _num(f[32], 0),
            "open": _num(f[5]), "high": high, "low": low, "prev_close": prev,
            "volume": volume, "amount": amount,
            "turnover": _num(f[38]),
            "amplitude": amp,
            "market_cap": cap,
            "time": t,
        })
    return items


def _sina_items():
    """新浪 ETF 列表（备用源）。"""
    cr = requests.get(SINA_COUNT, params={"node": "etf_hq_fund"}, headers=HEADERS, timeout=15)
    cr.raise_for_status()
    total = int(cr.text.strip().strip('"'))
    pages = (total + 99) // 100

    def fetch_page(page):
        r = requests.get(SINA_LIST, params={"page": page, "num": 100, "sort": "amount", "asc": 0, "node": "etf_hq_fund"}, headers=HEADERS, timeout=25)
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else []

    raw = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for rows in pool.map(fetch_page, range(1, pages + 1)):
            raw.extend(rows)
    items = []
    for x in raw:
        price, prev = _num(x.get("trade")), _num(x.get("settlement"))
        high, low = _num(x.get("high")), _num(x.get("low"))
        amount = _num(x.get("amount"), 0) or 0
        cat = _category(x.get("name"))
        themes = _themes(x.get("name"))
        items.append({
            "symbol": x.get("symbol"), "code": x.get("code"), "name": x.get("name"),
            "category": cat, "theme": themes[0] if themes else cat, "themes": themes, "price": price,
            "change": _num(x.get("pricechange")), "change_pct": _num(x.get("changepercent"), 0),
            "open": _num(x.get("open")), "high": high, "low": low, "prev_close": prev,
            "volume": _num(x.get("volume"), 0), "amount": amount,
            "turnover": _num(x.get("turnoverratio")),
            "amplitude": round((high - low) / prev * 100, 2) if high is not None and low is not None and prev else None,
            "market_cap": (_num(x.get("mktcap"), 0) or 0) * 10000,
            "time": x.get("ticktime") or "",
        })
    return items


def fetch_etfs(force=False):
    now = time.time()
    with _LOCK:
        if not force and _CACHE["items"] and now - _CACHE["ts"] < TTL:
            return _CACHE["items"]
    items, err = [], None
    try:
        symbols = _load_universe(force=False)
        items = _tencent_items(symbols)
    except Exception as e:
        err = e
    if not items:
        try:
            items = _sina_items()
        except Exception as e2:
            err = e2
    if not items:
        raise RuntimeError(f"ETF 行情获取失败：{err}")
    with _LOCK:
        _CACHE.update(items=items, ts=now)
    return items


def fetch_indices():
    try:
        r = requests.get(TENCENT_QUOTE.format(",".join(x[0] for x in INDICES)), headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.encoding = "gbk"
        out = {}
        for line in r.text.split(";"):
            if '="' not in line:
                continue
            key, payload = line.split('="', 1)
            symbol = key.strip().replace("v_", "")
            f = payload.rstrip('"').split("~")
            if len(f) < 44:
                continue
            stamp = f[30]
            try:
                updated = dt.datetime.strptime(stamp, "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                updated = stamp
            out[symbol] = {
                "symbol": symbol, "code": f[2], "name": f[1], "price": _num(f[3]),
                "prev_close": _num(f[4]), "open": _num(f[5]), "change": _num(f[31]),
                "change_pct": _num(f[32]), "high": _num(f[33]), "low": _num(f[34]),
                "amount": (_num(f[37], 0) or 0) * 10000, "updated": updated,
            }
        return [{**out.get(symbol, {}), "symbol": symbol, "name": out.get(symbol, {}).get("name", name), "style": style} for symbol, name, style in INDICES if symbol in out]
    except Exception:
        return []


def market(force=False):
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_etfs = pool.submit(fetch_etfs, force)
        f_indices = pool.submit(fetch_indices)
        items = f_etfs.result()
        indices = f_indices.result()
    valid = [x for x in items if x.get("price") is not None]
    up = sum(1 for x in valid if (x.get("change_pct") or 0) > 0)
    down = sum(1 for x in valid if (x.get("change_pct") or 0) < 0)
    equity = [x for x in valid if x["category"] not in ("货币", "债券")]
    return {
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sources": {"etf": "腾讯行情", "index": "腾讯行情"}, "ttl": TTL,
        "theme_order": THEME_ORDER,
        "indices": indices, "items": items,
        "stats": {
            "total": len(items), "up": up, "down": down, "flat": len(valid) - up - down,
            "amount": sum(x.get("amount") or 0 for x in valid),
            "equity_amount": sum(x.get("amount") or 0 for x in equity),
        },
    }


def _kline_tencent(symbol, days):
    r = requests.get(TENCENT_KLINE, params={"param": f"{symbol},day,,,{days},qfq"}, headers=T_HEADERS, timeout=20)
    r.raise_for_status()
    data = (r.json().get("data") or {}).get(symbol) or {}
    rows = data.get("qfqday") or data.get("day") or []
    dates, ohlc, volume = [], [], []
    for x in rows:
        if len(x) < 6:
            continue
        dates.append(str(x[0])[:10])
        ohlc.append([_num(x[1], 0), _num(x[2], 0), _num(x[4], 0), _num(x[3], 0)])
        volume.append((_num(x[5], 0) or 0) * 100)
    if not dates:
        raise RuntimeError("暂无ETF历史行情")
    return dates, ohlc, volume, "腾讯行情"


def _kline_sina(symbol, days, url):
    r = requests.get(url, params={"symbol": symbol, "scale": 240, "ma": "no", "datalen": days}, headers=HEADERS, timeout=20)
    r.raise_for_status()
    raw = r.json()
    if not isinstance(raw, list) or not raw:
        raise RuntimeError("暂无ETF历史行情")
    dates, ohlc, volume = [], [], []
    for x in raw:
        dates.append(str(x.get("day", ""))[:10])
        ohlc.append([_num(x.get("open"), 0), _num(x.get("close"), 0), _num(x.get("low"), 0), _num(x.get("high"), 0)])
        volume.append(_num(x.get("volume"), 0))
    return dates, ohlc, volume, "新浪财经"


def kline(symbol, days=120):
    symbol = (symbol or "").lower().strip()
    if len(symbol) != 8 or symbol[:2] not in ("sh", "sz") or not symbol[2:].isdigit():
        raise ValueError("ETF 代码格式不正确")
    days = max(30, min(int(days or 120), 300))
    err = None
    dates = ohlc = volume = source = None
    for fn in (lambda: _kline_tencent(symbol, days),
               lambda: _kline_sina(symbol, days, SINA_KLINE_BACKUP),
               lambda: _kline_sina(symbol, days, SINA_KLINE)):
        try:
            dates, ohlc, volume, source = fn()
            break
        except Exception as e:
            err = e
    if not dates:
        raise RuntimeError(f"ETF 历史行情获取失败：{err}")
    closes = [x[1] for x in ohlc]

    def ma(n):
        return [round(sum(closes[i - n + 1:i + 1]) / n, 4) if i >= n - 1 else None for i in range(len(closes))]

    return {"symbol": symbol, "dates": dates, "ohlc": ohlc, "volume": volume,
            "ma": {"ma5": ma(5), "ma20": ma(20)}, "source": source, "updated": time.strftime("%Y-%m-%d %H:%M:%S")}
