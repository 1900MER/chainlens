"""
横截面排名数据层
- 对指定板块的全部成分股，在同一时点按多个逻辑指标做横向排名
- 数据源：腾讯批量行情（一次拿齐涨幅/换手/量比/振幅/额/PE/PB/市值），Fuyao 兜底
"""
import time
import threading
import statistics
from concurrent.futures import ThreadPoolExecutor
import requests
import fuyao
import boards
import chains as chain_db
import news_engine
import period_returns

# 指标定义：key, 名称, 单位, 方向(1大更好/-1小更好/0中性), 分组, 定义(desc), 读法(guide)
METRICS = [
    {"key": "change",       "label": "涨跌幅",   "unit": "%",  "dir": 1,  "group": "动量",
     "desc": "当日涨跌幅，衡量短期动量强弱。",
     "guide": "红涨绿跌；单日涨幅大不代表趋势能延续，需结合量能与位置。"},
    {"key": "ret_5d",       "label": "5日累计",  "unit": "%",  "dir": 1,  "group": "动量",
     "desc": "近 5 个交易日累计涨跌幅（约 1 周，最新价相对 5 个交易日前收盘，前复权）。",
     "guide": "衡量短线一周动量，最能反映近期资金进攻方向；数值过高需防短线过热。"},
    {"key": "ret_10d",      "label": "10日累计", "unit": "%",  "dir": 1,  "group": "动量",
     "desc": "近 10 个交易日累计涨跌幅（约 2 周，前复权）。",
     "guide": "两周尺度动量，过滤掉 5 日内的偶然噪声，观察短波段持续性。"},
    {"key": "ret_15d",      "label": "15日累计", "unit": "%",  "dir": 1,  "group": "动量",
     "desc": "近 15 个交易日累计涨跌幅（约 3 周，前复权）。",
     "guide": "三周尺度波段趋势，介于短线脉冲与月度趋势之间。"},
    {"key": "ret_30d",      "label": "30日累计", "unit": "%",  "dir": 1,  "group": "动量",
     "desc": "近 30 个交易日累计涨跌幅（约一个半月，前复权）。",
     "guide": "衡量中期波段趋势，适合看中线强弱与板块内趋势分化。"},
    {"key": "ret_60d",      "label": "60日累计", "unit": "%",  "dir": 1,  "group": "动量",
     "desc": "近 60 个交易日累计涨跌幅（约 3 个月，前复权）。",
     "guide": "季度级底色趋势：60日也在涨说明不是短期消息一日游。"},
    {"key": "amplitude",    "label": "振幅",     "unit": "%",  "dir": 0,  "group": "动量",
     "desc": "当日最高最低价差，衡量波动剧烈程度。",
     "guide": "振幅越大说明日内分歧越剧烈，短线波动风险越高。"},
    {"key": "turnover",     "label": "换手率",   "unit": "%",  "dir": 1,  "group": "活跃",
     "desc": "成交股数占流通股本比例，衡量交投活跃度。",
     "guide": "1%以下偏清淡，3%–10%较活跃，过高需警惕短线过热。"},
    {"key": "volume_ratio", "label": "量比",     "unit": "",   "dir": 1,  "group": "活跃",
     "desc": "当前成交量与近期均量之比，衡量放量程度。",
     "guide": "大于1说明当日成交较近期放大，结合价格方向判断资金态度。"},
    {"key": "amount",       "label": "成交额",   "unit": "亿", "dir": 1,  "group": "资金",
     "desc": "当日成交金额，衡量资金关注度与流动性。",
     "guide": "成交额越大流动性越好，但也可能意味着分歧加剧。"},

    {"key": "revenue_yoy",  "label": "营收同比", "unit": "%",  "dir": 1,  "group": "成长",
     "desc": "最近年报营业收入同比增速，衡量业务扩张速度。",
     "guide": "10%–30%为较快增长，30%以上为高增长，负值代表收入收缩。"},
    {"key": "profit_yoy",   "label": "归母净利同比", "unit": "%", "dir": 1, "group": "成长",
     "desc": "最近年报归母净利润同比增速，衡量股东利润增长。",
     "guide": "需与营收增速对比：利润增速持续低于营收，常见于成本费用上升。"},

    {"key": "revenue",      "label": "营业收入", "unit": "亿", "dir": 1,  "group": "盈利",
     "desc": "最近年报营业收入，衡量业务体量。",
     "guide": "体量越大通常行业地位越强，但规模不等于盈利质量。"},
    {"key": "net_profit",   "label": "净利润",   "unit": "亿", "dir": 1,  "group": "盈利",
     "desc": "最近年报净利润（含少数股东），衡量整体盈利。",
     "guide": "为负表示亏损；与归母净利差异大时需关注少数股东损益。"},
    {"key": "parent_net",   "label": "归母净利", "unit": "亿", "dir": 1,  "group": "盈利",
     "desc": "最近年报归属于母公司股东的净利润。",
     "guide": "这是普通股东实际享有的利润，是估值与分红的基数。"},
    {"key": "eps",          "label": "EPS",     "unit": "元", "dir": 1,  "group": "盈利",
     "desc": "最近年报基本每股收益。",
     "guide": "需结合股价看 PE，结合净资产看 ROE，单看 EPS 绝对值意义有限。"},
    {"key": "gross_margin", "label": "毛利率",   "unit": "%",  "dir": 1,  "group": "盈利",
     "desc": "（营收-营业成本）/营收，衡量产品附加值与定价能力。",
     "guide": "30%以上通常较高，15%以下对成本波动敏感；趋势比单期值更重要。"},
    {"key": "net_margin",   "label": "净利率",   "unit": "%",  "dir": 1,  "group": "盈利",
     "desc": "净利润/营业收入，衡量最终盈利转化效率。",
     "guide": "10%以上较好，5%以下偏薄，为负表示亏损。"},
    {"key": "roe",          "label": "ROE",     "unit": "%",  "dir": 1,  "group": "盈利",
     "desc": "归母净利润/平均净资产，衡量股东资本回报率。",
     "guide": "8%–15%为良好，15%以上优秀，3%以下偏弱。"},

    {"key": "rd_ratio",     "label": "研发费用率", "unit": "%", "dir": 0, "group": "财务",
     "desc": "研发费用/营业收入，衡量技术投入强度。",
     "guide": "5%以上投入较高；高研发短期压制利润，但可能形成长期壁垒。"},
    {"key": "debt_ratio",   "label": "资产负债率", "unit": "%", "dir": -1, "group": "财务",
     "desc": "总负债/总资产，衡量财务杠杆与偿债压力。",
     "guide": "30%–50%较稳健，超过65%需关注偿债与利息压力。"},
    {"key": "ocf",          "label": "经营现金流", "unit": "亿", "dir": 1, "group": "财务",
     "desc": "最近年报经营活动现金流净额，衡量主业造血能力。",
     "guide": "为正说明主业能产生现金；为负需关注回款与营运资金占用。"},
    {"key": "ocf_ratio",    "label": "净现比",   "unit": "",   "dir": 1,  "group": "财务",
     "desc": "经营现金流净额/净利润，衡量利润的现金含金量。",
     "guide": "大于1说明利润有现金支撑；长期小于0.8需警惕应收与存货。"},

    {"key": "pe_ttm",       "label": "PE(TTM)",  "unit": "",   "dir": -1, "group": "估值",
     "desc": "滚动市盈率，股价/近四季每股收益；亏损时失效。",
     "guide": "越低越便宜；高 PE 需要高成长消化，亏损公司 PE 无意义。"},
    {"key": "pb",           "label": "PB",       "unit": "",   "dir": -1, "group": "估值",
     "desc": "市净率，股价/每股净资产。",
     "guide": "低于1为破净；轻资产公司 PB 天然偏高，需结合 ROE。"},
    {"key": "ps_ttm",       "label": "PS(TTM)",  "unit": "",   "dir": -1, "group": "估值",
     "desc": "滚动市销率，总市值/近四季营业收入。",
     "guide": "适合亏损或低净利率公司；PS 高但净利率低，估值消化压力大。"},
    {"key": "pcf_ttm",      "label": "PCF(TTM)", "unit": "",   "dir": -1, "group": "估值",
     "desc": "滚动市现率，总市值/近四季经营现金流。",
     "guide": "比 PE 更贴近现金；经营现金流为负时 PCF 失效。"},

    {"key": "float_mv",     "label": "流通市值", "unit": "亿", "dir": 0,  "group": "规模",
     "desc": "流通市值，衡量盘子大小与流动性。",
     "guide": "盘子越大越稳但弹性较小，越小弹性大但波动与流动性风险高。"},
    {"key": "leader",       "label": "产业链龙头", "unit": "", "dir": 1, "group": "产业链",
     "desc": "是否为本知识库认定的产业链环节「最正宗」龙头公司（🏆=龙头，其余=—）。",
     "guide": "龙头身份来自知识库人工梳理，仅作产业链地位参考，不代表推荐。"},
]
METRIC_MAP = {m["key"]: m for m in METRICS}
FUNDAMENTAL_KEYS = {m["key"] for m in METRICS if m["group"] in ("成长", "盈利", "财务", "估值")}

# 上市板块划分（按交易所/代码前缀），用于横截面按市场分类筛选
def market_of(key: str) -> str:
    """sina key (sh600111/sz000001/bj430047) -> 沪主板/深主板/创业板/科创板/北交所。"""
    s = str(key or "").lower()
    num = "".join(ch for ch in s if ch.isdigit())[-6:]
    if s.startswith("bj") or num.startswith(("43", "83", "87", "92")):
        return "北交所"
    if num.startswith(("688", "689")):
        return "科创板"
    if num.startswith(("300", "301")):
        return "创业板"
    if s.startswith("sh") or num.startswith("6"):
        return "沪主板"
    return "深主板"

MARKETS = ["全部", "沪主板", "深主板", "创业板", "科创板", "北交所"]

_TENCENT = "https://qt.gtimg.cn/q={}"
_CACHE = {}
_TTL = 75
_LOCK = threading.Lock()

# 财报数据缓存（更新慢，TTL 6小时）
_FIN_CACHE = {}       # thscode -> {"vals": {...}, "ts": ...}
_FIN_TTL = 6 * 3600
_FIN_LOCK = threading.Lock()


def _num(row, key):
    try:
        v = (row or {}).get(key)
        if v is None or v == "":
            return None
        v = float(v)
        return v if v == v and abs(v) != float("inf") else None
    except (ValueError, TypeError):
        return None


def _r2(v):
    return round(v, 2) if v is not None else None


def _fundamentals(thscodes):
    """批量取最新年报及上年数据，计算成长/盈利/财务/估值指标，返回 {thscode: {...}}。"""
    now = time.time()
    need = [c for c in thscodes if not (c in _FIN_CACHE and now - _FIN_CACHE[c]["ts"] < _FIN_TTL)]
    if need:
        chunks = [need[i:i + 10] for i in range(0, len(need), 10)]

        def fetch_kind(kind):
            merged = {}
            with ThreadPoolExecutor(max_workers=8) as ex:
                for part in ex.map(lambda ch: fuyao.statement_batch(kind, ch, "annual", 2).get("items", {}), chunks):
                    merged.update(part)
            return merged

        with ThreadPoolExecutor(max_workers=4) as ex:
            f_inc = ex.submit(fetch_kind, "income")
            f_bal = ex.submit(fetch_kind, "balance")
            f_cf = ex.submit(fetch_kind, "cashflow")
            inc, bal, cf = f_inc.result(), f_bal.result(), f_cf.result()

        val_items = {}
        try:
            vchunks = [need[i:i + 50] for i in range(0, len(need), 50)]

            def fetch_val(ch):
                vd = fuyao.valuation(ch)
                return vd.get("items") or {} if vd.get("source") == "real" else {}

            with ThreadPoolExecutor(max_workers=6) as ex:
                for part in ex.map(fetch_val, vchunks):
                    val_items.update(part)
        except Exception:
            pass
        with _FIN_LOCK:
            for code in need:
                ir = inc.get(code) or []
                if not ir:
                    continue
                i0 = ir[0]
                i1 = ir[1] if len(ir) > 1 else {}
                br = bal.get(code) or []
                b0 = br[0] if br else {}
                b1 = br[1] if len(br) > 1 else {}
                cr = cf.get(code) or []
                c0 = cr[0] if cr else {}
                c1 = cr[1] if len(cr) > 1 else {}

                oi = _num(i0, "operating_income")
                oi1 = _num(i1, "operating_income")
                cost = _num(i0, "operating_costs")
                np_total = _num(i0, "net_profit")
                np_prev = _num(i1, "net_profit")
                parent = _num(i0, "parent_holder_net_profit")
                parent_prev = _num(i1, "parent_holder_net_profit")
                eps = _num(i0, "basic_eps")
                rd_exp = _num(i0, "research_and_development_expenses")

                assets = _num(b0, "assets_total")
                debt = _num(b0, "total_debt")
                equity = _num(b0, "holder_equity_total")
                equity_prev = _num(b1, "holder_equity_total")

                ocf_raw = _num(c0, "act_cash_flow_net")

                rev_yoy = ((oi - oi1) / abs(oi1) * 100) if (oi is not None and oi1 not in (None, 0)) else None
                profit_yoy = ((parent - parent_prev) / abs(parent_prev) * 100) if (parent is not None and parent_prev not in (None, 0)) else None
                gross = ((oi - cost) / oi * 100) if (oi not in (None, 0) and cost is not None) else None
                net_margin = (np_total / oi * 100) if (oi not in (None, 0) and np_total is not None) else None
                avg_eq = ((equity + equity_prev) / 2) if (equity is not None and equity_prev is not None) else equity
                roe = (parent / avg_eq * 100) if (parent is not None and avg_eq not in (None, 0) and avg_eq > 0) else None
                rd_ratio = (rd_exp / oi * 100) if (oi not in (None, 0) and rd_exp is not None) else None
                debt_ratio = (debt / assets * 100) if (assets not in (None, 0) and debt is not None) else None
                ocf_ratio = (ocf_raw / np_total) if (ocf_raw is not None and np_total not in (None, 0) and np_total > 0) else None

                vi = val_items.get(code) or {}
                vals = {
                    "revenue": _r2(oi / 1e8) if oi is not None else None,
                    "revenue_yoy": _r2(rev_yoy),
                    "net_profit": _r2(np_total / 1e8) if np_total is not None else None,
                    "parent_net": _r2(parent / 1e8) if parent is not None else None,
                    "profit_yoy": _r2(profit_yoy),
                    "eps": _r2(eps),
                    "gross_margin": _r2(gross),
                    "net_margin": _r2(net_margin),
                    "roe": _r2(roe),
                    "rd_ratio": _r2(rd_ratio),
                    "debt_ratio": _r2(debt_ratio),
                    "ocf": _r2(ocf_raw / 1e8) if ocf_raw is not None else None,
                    "ocf_ratio": _r2(ocf_ratio),
                    "pe_ttm": vi.get("pe_ttm"),
                    "pb": vi.get("pb"),
                    "ps_ttm": vi.get("ps_ttm"),
                    "pcf_ttm": vi.get("pcf_ttm"),
                    "fiscal_year": i0.get("fiscal_year"),
                }
                _FIN_CACHE[code] = {"vals": vals, "ts": now}
    return {c: _FIN_CACHE[c]["vals"] for c in thscodes if c in _FIN_CACHE}


def _sina(codes):
    """thscode 列表 -> 腾讯代码列表"""
    out = []
    for c in codes:
        s = fuyao.from_thscode(c)
        if s:
            out.append(s)
    return list(dict.fromkeys(out))


def _tencent_quotes(ths_codes):
    """腾讯批量行情：返回 {thscode: {各指标}}"""
    sina_codes = _sina(ths_codes)
    # 建立 数字代码 -> ths 反查（腾讯返回 f[2] 是纯数字代码）
    rev = {}
    for c in ths_codes:
        num = c.split(".")[0] if "." in c else str(c)[-6:]
        rev[num] = c
    out = {}
    for i in range(0, len(sina_codes), 50):
        batch = sina_codes[i:i + 50]
        try:
            r = requests.get(_TENCENT.format(",".join(batch)), timeout=15)
            r.encoding = "gbk"
            for line in r.text.split(";"):
                if '"' not in line:
                    continue
                f = line.split('"')[1].split("~")
                if len(f) < 50 or not f[1]:
                    continue
                sina = f[2]
                ths = rev.get(sina)
                if not ths:
                    continue
                def num(idx, default=None):
                    try:
                        v = f[idx]
                        return float(v) if v not in ("", "-") else default
                    except (ValueError, IndexError):
                        return default
                out[ths] = {
                    "name": f[1],
                    "price": num(3),
                    "change": num(32),
                    "amplitude": num(43),
                    "turnover": num(38),
                    "volume_ratio": num(49),
                    "amount": (num(37, 0) or 0) / 10000,  # 万元 -> 亿
                    "pe_ttm": num(39),
                    "pb": num(46),
                    "float_mv": num(44),
                }
        except Exception:
            continue
    return out


def _fuyao_quotes(ths_codes):
    """Fuyao 兜底快照：返回 {thscode: {...}}"""
    if not fuyao.has_key():
        return {}
    try:
        q = fuyao.snapshot(ths_codes).get("quotes", {})
    except Exception:
        return {}
    out = {}
    for ths, x in q.items():
        ch = x.get("change")
        try:
            ch = float(ch) if ch is not None else None
        except (ValueError, TypeError):
            ch = None
        price, prev = x.get("price"), x.get("prev_close")
        amp = None
        try:
            if x.get("high") and x.get("low") and prev:
                amp = (float(x["high"]) - float(x["low"])) / float(prev) * 100
        except (ValueError, TypeError):
            pass
        out[ths] = {
            "name": x.get("name"), "price": price, "change": ch, "amplitude": amp,
            "turnover": None, "volume_ratio": None,
            "amount": (float(x.get("amount")) / 1e8) if x.get("amount") else None,
            "pe_ttm": None, "pb": None, "float_mv": None,
        }
    return out


def build_crossrank(board_code: str, force: bool = False) -> dict:
    """构建板块横截面排名。返回指标定义 + 每只股票的各指标值与名次。"""
    now = time.time()
    if not force:
        c = _CACHE.get(board_code)
        if c and now - c["ts"] < _TTL:
            return c["data"]

    b = boards.board_by_code(board_code) or {"code": board_code, "name": board_code, "type": ""}
    members = boards.board_constituents(board_code)
    codes = [m["code"] for m in members if m.get("code")]

    # 腾讯主源 + Fuyao 兜底补缺
    quotes = _tencent_quotes(codes)
    missing = [c for c in codes if c not in quotes]
    if missing:
        fq = _fuyao_quotes(missing)
        for c, v in fq.items():
            # 用板块成分表的名字兜底
            if not v.get("name"):
                v["name"] = next((m.get("name") for m in members if m["code"] == c), c)
            quotes[c] = v

    # 基本面：批量取最新年报（营收/净利润/归母/EPS/净利率），小时级缓存
    fundamentals = _fundamentals(codes) if fuyao.has_key() else {}
    # 5/10/15/30/60 日累计涨跌幅（15 分钟缓存；交易时段外缓存更久）
    try:
        period_rets = period_returns.stock_returns(codes)
    except Exception:
        period_rets = {}
    try:
        board_rets = period_returns.board_returns([board_code]).get(board_code, {})
    except Exception:
        board_rets = {}

    rows = []
    name_map = {m["code"]: m.get("name") for m in members}
    for c in codes:
        q = quotes.get(c)
        if not q:
            continue
        skey = fuyao.from_thscode(c)
        vals = {m["key"]: q.get(m["key"]) for m in METRICS}
        pr = period_rets.get(c) or {}
        for n in period_returns.WINDOW_DAYS:
            vals[f"ret_{n}d"] = pr.get(str(n))
        fin = fundamentals.get(c, {})
        for k, fv in fin.items():
            if k == "fiscal_year":
                continue
            if vals.get(k) is None and fv is not None:
                vals[k] = fv
        # 产业链身份：是否某环节的「最正宗」龙头
        roles = chain_db.LEADER_INDEX.get(c.upper(), [])
        core_roles = [x for x in roles if x.get("core")]
        vals["leader"] = 1 if core_roles else 0
        rows.append({
            "code": c,
            "key": skey,
            "name": q.get("name") or name_map.get(c) or c,
            "market": market_of(skey),
            "fiscal_year": fin.get("fiscal_year"),
            "vals": vals,
            "chain_roles": roles,
        })

    # 逐指标计算名次（1=该指标最优）+ 分位（0-100）
    # 估值指标(PE/PB/PS/PCF)的负值为亏损/异常，视为无效不参与排名
    def valid_for(m, r):
        v = r["vals"].get(m["key"])
        if v is None:
            return False
        if m["key"] in ("pe_ttm", "pb", "ps_ttm", "pcf_ttm") and v <= 0:
            return False
        return True
    valid_cnt = {}
    for m in METRICS:
        k = m["key"]
        pool = [r for r in rows if valid_for(m, r)]
        pool.sort(key=lambda r: r["vals"][k], reverse=(m["dir"] >= 0))
        valid_cnt[k] = len(pool)
        for i, r in enumerate(pool):
            r.setdefault("rank", {})[k] = i + 1
            r.setdefault("pct", {})[k] = round((1 - i / max(1, len(pool) - 1)) * 100) if len(pool) > 1 else 50

    # 板块整体涨跌
    bs = boards.board_snapshot([board_code]).get(board_code, {})
    bc = bs.get("change")
    try:
        bc = round(float(bc), 2) if bc is not None else None
    except (ValueError, TypeError):
        bc = None

    up = sum(1 for r in rows if (r["vals"].get("change") or 0) > 0)
    down = sum(1 for r in rows if (r["vals"].get("change") or 0) < 0)

    # 各指标冠军
    leaders = {}
    for m in METRICS:
        k = m["key"]
        top = sorted([r for r in rows if valid_for(m, r)],
                     key=lambda r: r["vals"][k], reverse=(m["dir"] >= 0))
        if top:
            leaders[k] = {"name": top[0]["name"], "code": top[0]["code"], "val": top[0]["vals"][k]}

    # 指标现状摘要：中位数 + 状态 + 意味着什么
    metric_summary = {}
    for m in METRICS:
        k = m["key"]
        pool = [r["vals"][k] for r in rows if valid_for(m, r)]
        if not pool:
            continue
        med = round(statistics.median(pool), 2)
        item = {"median": med, "count": len(pool), "top": leaders.get(k)}
        unit = m.get("unit", "")
        med_txt = f"{med:.2f}{unit}"
        if k in ("revenue", "net_profit", "parent_net", "eps", "amount", "float_mv"):
            top = leaders.get(k)
            item.update({
                "status": "规模", "tone": "neutral",
                "meaning": (f"板块中位数 {med_txt}；最高 {top['val']:.2f}{unit}（{top['name']}）。"
                            if top else f"板块中位数 {med_txt}。"),
            })
        elif k.startswith("ret_") and k.endswith("d"):
            days = int(k[4:-1])
            label = f"{days}日"
            sc = {5: 0.4, 10: 0.6, 15: 0.75, 30: 1.0, 60: 1.5}.get(days, 1.0)
            hi_th, up_th = 5 * sc, 1.5 * sc
            if med > hi_th:
                status, tone = f"{label}涨幅明显", "warn"
                base = "近段累计涨幅偏高，板块短线存在过热与获利兑现压力"
            elif med > up_th:
                status, tone = f"{label}趋势偏强", "good"
                base = "区间内多数成分股重心上移，区间趋势偏强"
            elif med < -hi_th:
                status, tone = f"{label}跌幅较深", "bad"
                base = "区间内板块整体回调较多，关注超跌修复或趋势走弱风险"
            elif med < -up_th:
                status, tone = f"{label}趋势偏弱", "bad"
                base = "区间内多数成分股重心下移，偏弱趋势延续"
            else:
                status, tone = f"{label}区间震荡", "neutral"
                base = "区间内整体涨跌幅度不大，以横盘震荡为主"
            top = leaders.get(k)
            item.update({"status": status, "tone": tone,
                         "meaning": (f"板块{label}涨跌幅中位数 {med:+.2f}%，{base}。"
                                    + (f"区间最强 {top['name']}（{top['val']:+.2f}%）。" if top else ""))})
        elif k == "leader":
            cnt = sum(1 for r in rows if r["vals"].get("leader") == 1)
            item.update({"status": f"{cnt} 家龙头", "tone": "neutral",
                         "meaning": f"板块内共 {cnt} 家被知识库认定为产业链环节龙头，其余为环节成员。"})
        else:
            status, tone, base = news_engine.read_metric(k, med)
            item.update({
                "status": status, "tone": tone,
                "meaning": f"板块中位数 {med_txt}，{base}" if base else f"板块中位数 {med_txt}。",
            })
        metric_summary[k] = item

    def med_of(k):
        return (metric_summary.get(k) or {}).get("median")

    # 板块基本面总览：把关键中位数串成一句现状判断
    ov_parts = []
    for k, label, fmt in [
        ("revenue_yoy", "营收同比", "{:+.1f}%"),
        ("profit_yoy", "归母净利同比", "{:+.1f}%"),
        ("gross_margin", "毛利率", "{:.1f}%"),
        ("net_margin", "净利率", "{:.1f}%"),
        ("roe", "ROE", "{:.1f}%"),
        ("debt_ratio", "资产负债率", "{:.1f}%"),
        ("pe_ttm", "PE(TTM)", "{:.1f}倍"),
    ]:
        v = med_of(k)
        if v is not None:
            ov_parts.append(f"{label} {fmt.format(v)}")
    traits = []
    ry, py, nm, roe_m, debt_m, pe_m, ocf_m = (med_of("revenue_yoy"), med_of("profit_yoy"),
                                               med_of("net_margin"), med_of("roe"),
                                               med_of("debt_ratio"), med_of("pe_ttm"), med_of("ocf"))
    if ry is not None and ry >= 10 and ((nm is not None and nm < 5) or (roe_m is not None and roe_m < 3)):
        traits.append("收入增长但盈利偏弱")
    elif ry is not None and ry >= 10 and py is not None and py > 15:
        traits.append("成长与利润同步改善")
    elif ry is not None and ry < 0:
        traits.append("收入端整体承压")
    if ocf_m is not None and ocf_m < 0:
        traits.append("经营现金流整体偏弱")
    if roe_m is not None and roe_m >= 8:
        traits.append("资本回报良好")
    if debt_m is not None and debt_m >= 65:
        traits.append("杠杆偏高")
    if pe_m is not None and (pe_m > 50 or pe_m <= 0):
        traits.append("估值对成长预期依赖较大")
    if not traits:
        traits.append("基本面整体中性、分化不明显")
    fundamental_overview = (("板块基本面中位数：" + "、".join(ov_parts) + "。整体看，" + "、".join(traits) + "。")
                            if ov_parts else "暂无足够财报数据形成板块基本面判断。")

    # 财报年度（取有值的最新年度）
    fy = next((r["fiscal_year"] for r in rows if r.get("fiscal_year")), None)
    data = {
        "code": board_code, "name": b["name"],
        "type_label": {"concept": "概念", "cn_concept": "概念", "industry": "行业",
                       "region": "地域", "": "其他"}.get(b.get("type"), "其他"),
        "source": "腾讯行情+同花顺Fuyao", "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fundamental_period": f"{fy}年报" if fy else "最近年报",
        "board_change": bc,
        "board_ret_5d": board_rets.get("5"), "board_ret_10d": board_rets.get("10"),
        "board_ret_15d": board_rets.get("15"), "board_ret_30d": board_rets.get("30"),
        "board_ret_60d": board_rets.get("60"),
        "total": len(rows), "up": up, "down": down,
        "metrics": METRICS, "markets": MARKETS, "rows": rows, "leaders": leaders, "valid_cnt": valid_cnt,
        "metric_summary": metric_summary, "fundamental_overview": fundamental_overview,
    }
    with _LOCK:
        _CACHE[board_code] = {"data": data, "ts": now}
    return data
