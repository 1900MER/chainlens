"""
十大因子选股与因子看板（主榜 A 原始公式口径）。

统一选股口径（实时截面）：
- 股票池：全 A 股，默认剔除 ST/退市整理/停牌无报价，可按市场、行业筛选；
- 因子内部各腿先做横截面 cs_zscore（2%/98% 去极值后 (x-mean)/std），再按原公式加权（嵌套复合腿先合成再做一次 cs_zscore）；
- 最终因子提供两种排序口径：
  1) backtest（回测预处理口径）：原始因子 -> 2%/98% 去极值 -> z-score -> 市值(lnmv)+行业(90个同花顺细分行业哑变量) OLS 中性化 -> 残差 z-score；
  2) raw：原始因子值（截面 2%/98% 去极值后 z-score，不做行业/市值中性化），用于对照。

数据与 PIT：
- 行情/总市值/PE：腾讯批量行情 qt.gtimg.cn（market_stocks.quotes_all）
- 后复权日 K：腾讯 newfqkline hfq（σ60=60 日日收益标准差、A=20 日高价5日振幅均值-低价5日振幅均值）
- OCF/Rev/CapEx/归母净利 TTM：同花顺 Fuyao 批量季报（YTD 累计按同财年差分还原单季，再取最近连续四季之和），仅使用公告日 report_date_ms <= 当前时间的行；
- D 股息率：东方财富分红实施明细近 12 个月实际除息税前现金红利（对后续送转股做股本除权调整）/ 最新价，无分红记 0；
- H_q / ΔH：东方财富股东户数明细，按公告日 HOLD_NOTICE_DATE <= 当前日期 PIT 截断，取最近两个季度报告期末户数，ΔH=clip(H_{q-1}/H_q-1,-0.5,0.5)；
- BP/equity：PB(MRQ) 为归母口径市净率，equity=total_mv/PB(MRQ)，BP=equity/total_mv=1/PB(MRQ)。

注意：卡片上的「超额/换手」为用户提供的原策略 2018-05-02 起历史回测参考指标；
本模块实时计算的是当前截面的 TopN 股票池与当前 Top100 等权组合的近期表现，不冒充历史回测净值。
"""
import math
import pickle
import threading
import time
import datetime as _dt
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests

import fuyao
import boards
import market_stocks
import period_returns

BASE_DIR = Path(__file__).resolve().parent
FUND_DISK = BASE_DIR / "data" / "factor_fund_cache.pkl"
MKT_DISK = BASE_DIR / "data" / "factor_mkt_cache.pkl"
CACHE_VER = 1
FUND_TTL = 6 * 3600          # 财报/分红/户数/行业 6 小时刷新
KLINE_TTL_TRADE = 15 * 60    # 盘中 K 线 15 分钟
KLINE_TTL_OFF = 2 * 3600

EM_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
TX_KLINE = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"

_EM_SESSION = requests.Session()

_LOCK = threading.RLock()
_FUND = {"ts": 0.0, "built_at": "", "fin_date_max": "", "codes": [], "data": {}, "industries": []}
_MKT = {"ts": 0.0, "built_at": "", "last_kline_date": "", "data": {}, "bench_20d": None}
_BUILDING = False
_STAGE = {"stage": "未开始", "progress": 0, "error": ""}

# 因子得分缓存（按 universe 参数键缓存，随数据刷新失效）
_RES_CACHE = {}
_RES_CACHE_KEY = (0.0, 0.0, 0.0)


# ==================== 十大因子定义（严格按用户给定公式） ====================
FACTOR_DEFS = [
    {
        "key": "four_low_corr", "rank_no": 1, "name": "four_low_corr", "cn": "红利低波价值市值低相关",
        "backtest_excess": 9.26, "backtest_turnover": 81,
        "formula": "[ z(D) − z(σ₆₀) + z(BP) − z( (lnmv − mean_t(lnmv))² ) ] / 4",
        "meaning": "红利、低波、价值 BP、非线性市值四类低相关稳健风格等权，非线性市值项取负号表示偏离截面均值的平方越大越看空。",
        "legs": [("D", "股息率贡献 z"), ("sig60", "低波贡献 z"), ("BP", "价值BP贡献 z"), ("mv_dev", "非线性市值贡献 z")],
    },
    {
        "key": "amp_cash_holder", "rank_no": 2, "name": "amp_cash_holder", "cn": "振幅现金流户数复合",
        "backtest_excess": 8.30, "backtest_turnover": 158,
        "formula": "[ z(amp_div_lowvol) + z(OCF_TTM / Rev_TTM) + z(ΔH) ] / 3\namp_div_lowvol = [ −z(A) + z(D) − z(σ₆₀) ] / 3",
        "meaning": "红利振幅低波、营收现金含量、股东户数减少三路等权；amp_div_lowvol 先合成后再做一次 z 标准化才进入复合。",
        "legs": [("z_ampdl", "红利振幅低波 z"), ("z_ocf_rev", "现金含量贡献 z"), ("z_dh", "户数减少贡献 z")],
    },
    {
        "key": "amp_div_lowvol", "rank_no": 3, "name": "amp_div_lowvol", "cn": "理想振幅红利低波",
        "backtest_excess": 8.21, "backtest_turnover": 142,
        "formula": "[ −z(A) + z(D) − z(σ₆₀) ] / 3",
        "meaning": "理想振幅取负（低振幅为佳）、股息率、低波动三类等权。",
        "legs": [("neg_zA", "低振幅贡献 z"), ("z_D", "股息率贡献 z"), ("neg_zSig", "低波动贡献 z")],
    },
    {
        "key": "div_lowvol_bp", "rank_no": 4, "name": "div_lowvol_bp", "cn": "红利低波价值",
        "backtest_excess": 8.14, "backtest_turnover": 84,
        "formula": "[ z(D) − z(σ₆₀) + z(BP) ] / 3",
        "meaning": "红利、低波、价值 BP 三类等权。",
        "legs": [("z_D", "股息率贡献 z"), ("neg_zSig", "低波动贡献 z"), ("z_BP", "价值BP贡献 z")],
    },
    {
        "key": "dividend_yield", "rank_no": 5, "name": "dividend_yield", "cn": "股息率单因子",
        "backtest_excess": 8.01, "backtest_turnover": 102,
        "formula": "D = 近12个月每股现金分红(税前) / 最新价（原表 valuation.dividend_rate）",
        "meaning": "估值表原始股息率，单因子无复合。本实现用近 12 个月实际除息税前现金分红/现价计算 TTM 股息率，非分红股记 0。",
        "legs": [("raw_D", "股息率 D")],
    },
    {
        "key": "div_amp_cash", "rank_no": 6, "name": "div_amp_cash", "cn": "红利低波+现金流三剑客",
        "backtest_excess": 7.45, "backtest_turnover": 123,
        "formula": "0.5 · z(amp_div_lowvol) + 0.5 · z(cash_flow_trio)\ncash_flow_trio = [ z(OCF_TTM / Rev_TTM) + z(apr_ttm) + z(fcf_yield) ] / 3",
        "meaning": "红利振幅低波与现金流三剑客各 50% 融合。apr_ttm=(归母净利TTM−OCF_TTM)/平均总资产，fcf_yield=(OCF_TTM−CapEx_TTM)/total_mv。",
        "legs": [("z_ampdl", "红利振幅低波 z"), ("z_cft", "现金流三剑客 z"), ("z_ocf_rev", "现金含量 z"), ("z_fcf", "FCF收益率贡献 z")],
    },
    {
        "key": "quality_div_lowvol", "rank_no": 7, "name": "quality_div_lowvol", "cn": "质量红利低波",
        "backtest_excess": 7.25, "backtest_turnover": 94,
        "formula": "[ z(net_profit_ttm / equity) + z(D) − z(σ₆₀) ] / 3",
        "meaning": "质量 ROE(TTM)、红利、低波三类等权。ROE(TTM)=归母净利TTM/净资产。",
        "legs": [("z_ROE", "ROE贡献 z"), ("z_D", "股息率贡献 z"), ("neg_zSig", "低波动贡献 z")],
    },
    {
        "key": "ocf_rev_ttm", "rank_no": 8, "name": "ocf_rev_ttm", "cn": "营收现金含量",
        "backtest_excess": 7.17, "backtest_turnover": 137,
        "formula": "OCF_TTM / Rev_TTM",
        "meaning": "营收现金含量，经营现金流净额 TTM 除以营业收入 TTM，按两表公告日最大值 PIT 对齐。",
        "legs": [("raw_ocf_rev", "OCF/Rev")],
    },
    {
        "key": "holder_chg1", "rank_no": 9, "name": "holder_chg1", "cn": "股东户数变动",
        "backtest_excess": 7.05, "backtest_turnover": 238,
        "formula": "clip(H_{q−1} / H_q − 1, −0.5, 0.5)",
        "meaning": "股东户数季度变动，户数减少看多（H_{q-1}/H_q−1 为正代表户数减少），按公告日 PIT 对齐。",
        "legs": [("raw_dh", "户数变动 ΔH")],
    },
    {
        "key": "ep_minus_spread", "rank_no": 10, "name": "ep_minus_spread", "cn": "高盈利+高股息",
        "backtest_excess": 6.56, "backtest_turnover": 81,
        "formula": "0.5 · z(1 / pe_ttm, 仅 pe_ttm > 0) + 0.5 · z(D)",
        "meaning": "高盈利（盈利收益率 1/PE）与高股息等权，示例复合因子。PE≤0 的亏损股 EP 腿缺失以截面中性 0 处理。",
        "legs": [("z_EP", "盈利收益率贡献 z"), ("z_D", "股息率贡献 z")],
    },
]
FACTOR_BY_KEY = {f["key"]: f for f in FACTOR_DEFS}


# ==================== 通用工具 ====================
def _http_em(params, retries=3):
    for i in range(retries):
        try:
            r = _EM_SESSION.get(EM_URL, params=params, timeout=12)
            if r.status_code == 200:
                j = r.json()
                if j.get("success") and j.get("result"):
                    return j["result"]
        except Exception:
            pass
        time.sleep(0.4 * (i + 1))
    return None


def _is_bj(ths):
    return str(ths).endswith(".BJ")


def _sina_prefix(ths):
    code = ths[:6]
    if ths.endswith(".SH"):
        return "sh" + code
    if ths.endswith(".BJ"):
        return "bj" + code
    return "sz" + code


def _market_of(ths):
    c = ths[:6]
    if ths.endswith(".BJ"):
        return "北交所"
    if c.startswith("688"):
        return "科创板"
    if c.startswith(("300", "301")):
        return "创业板"
    return "主板"


# ==================== 财务 TTM（YTD 差分 -> 单季 -> 四季和） ====================
def _prev_q(fy, q):
    return (fy - 1, 4) if q == 1 else (fy, q - 1)


def _extract_ttm_rows(rows, now_ms, keys):
    """将 Fuyao 季报 YTD 累计行按 (fy,q) 去重（公告日<=now_ms），差分出单季，返回最新连续四季 TTM 与公告日信息。"""
    qmap = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "FY": 4}
    by_q = {}
    for r in rows or []:
        rd = r.get("report_date_ms")
        try:
            rd_int = int(rd) if rd else 0
        except Exception:
            rd_int = 0
        # PIT：公告日晚于当前时间的行不使用（0 视为可用，但后面优先有真实公告日的）
        if rd_int and rd_int > now_ms:
            continue
        try:
            fy = int(r.get("fiscal_year"))
        except Exception:
            continue
        q = qmap.get(str(r.get("fiscal_period") or "").upper())
        if not q:
            continue
        pe = r.get("period_end_ms")
        rec = by_q.get((fy, q))
        if rec is None or rd_int >= rec["_rd"]:
            nr = dict(r)
            nr["_rd"] = rd_int
            by_q[(fy, q)] = nr

    def ytd(fy, q, key):
        r = by_q.get((fy, q))
        if not r:
            return None
        v = r.get(key)
        try:
            return float(v) if v is not None else None
        except Exception:
            return None

    def single(fy, q, key):
        cur = ytd(fy, q, key)
        if cur is None:
            return None
        if q == 1:
            return cur
        prev = ytd(fy, q - 1, key)
        return (cur - prev) if prev is not None else None

    ordered = sorted(by_q.keys(), reverse=True)
    for (fy, q) in ordered[:6]:
        qs = []
        cy, cq = fy, q
        for _ in range(4):
            qs.append((cy, cq))
            cy, cq = _prev_q(cy, cq)
        # 最新一期必须对应最近季度末、且距今不能过旧（防止拿老财报冒充 TTM）
        if not qs:
            continue
        sums = {}
        ok = True
        for k in keys:
            vals = [single(a, b, k) for (a, b) in qs]
            if any(v is None for v in vals):
                ok = False
                break
            sums[k] = sum(vals)
        if not ok:
            continue
        rd_max = max(by_q[x].get("_rd", 0) for x in qs)
        pe_latest = by_q[(fy, q)].get("period_end_ms") or 0
        sums["_pe_ms"] = pe_latest
        sums["_rd_ms"] = rd_max
        sums["_q_label"] = f"{fy}Q{q}"
        return sums
    return None


# ==================== 东财：分红股息率 & 股东户数 ====================
def _fetch_dividends(today_str, start_str):
    flt = f"(EX_DIVIDEND_DATE>='{start_str}')(EX_DIVIDEND_DATE<='{today_str}')"
    base = {
        "reportName": "RPT_SHAREBONUS_DET",
        "columns": "SECURITY_CODE,PRETAX_BONUS_RMB,BONUS_RATIO,IT_RATIO,EX_DIVIDEND_DATE",
        "pageSize": 500, "sortColumns": "EX_DIVIDEND_DATE", "sortTypes": "-1", "filter": flt,
    }
    first = _http_em({**base, "pageNumber": 1})
    if not first:
        return {}
    pages = int(first.get("pages") or 1)
    all_rows = list(first.get("data") or [])

    def one(pn):
        r = _http_em({**base, "pageNumber": pn})
        return (r or {}).get("data") or []

    if pages > 1:
        with ThreadPoolExecutor(max_workers=6) as pool:
            for rows in pool.map(one, range(2, pages + 1)):
                all_rows.extend(rows)

    by_code = {}
    for r in all_rows:
        ex = str(r.get("EX_DIVIDEND_DATE") or "")[:10]
        if not ex or ex < start_str or ex > today_str:
            continue
        code = str(r.get("SECURITY_CODE") or "")
        if not code:
            continue
        by_code.setdefault(code, []).append(r)

    dps_sum = {}
    for code, evs in by_code.items():
        evs.sort(key=lambda x: str(x.get("EX_DIVIDEND_DATE") or ""), reverse=True)
        cum_factor = 1.0
        s = 0.0
        for e in evs:
            br = float(e.get("BONUS_RATIO") or 0) + float(e.get("IT_RATIO") or 0)
            cum_factor *= (1.0 + br / 10.0)
            dps = float(e.get("PRETAX_BONUS_RMB") or 0) / 10.0
            if dps > 0:
                s += dps / cum_factor
        dps_sum[code] = s
    return dps_sum


def _fetch_holders(today_str, start_str):
    flt = f"(HOLD_NOTICE_DATE>='{start_str}')(HOLD_NOTICE_DATE<='{today_str}')"
    base = {
        "reportName": "RPT_HOLDERNUM_DET",
        "columns": "SECURITY_CODE,HOLDER_NUM,PRE_HOLDER_NUM,END_DATE,HOLD_NOTICE_DATE",
        "pageSize": 500, "sortColumns": "HOLD_NOTICE_DATE", "sortTypes": "-1", "filter": flt,
    }
    first = _http_em({**base, "pageNumber": 1})
    if not first:
        return {}
    pages = int(first.get("pages") or 1)
    all_rows = list(first.get("data") or [])

    def one(pn):
        r = _http_em({**base, "pageNumber": pn})
        return (r or {}).get("data") or []

    with ThreadPoolExecutor(max_workers=8) as pool:
        for rows in pool.map(one, range(2, min(pages, 80) + 1)):
            all_rows.extend(rows)

    qend_md = {"03-31", "06-30", "09-30", "12-31"}
    by_code = {}
    for r in all_rows:
        nd = str(r.get("HOLD_NOTICE_DATE") or "")[:10]
        ed = str(r.get("END_DATE") or "")[:10]
        if not nd or nd > today_str or ed[5:] not in qend_md:
            continue
        hn = r.get("HOLDER_NUM")
        if not hn or float(hn) <= 0:
            continue
        code = str(r.get("SECURITY_CODE") or "")
        by_code.setdefault(code, {})[ed] = float(hn)   # 同一截止日取最新公告

    out = {}
    for code, dmap in by_code.items():
        dates = sorted(dmap.keys(), reverse=True)
        if not dates:
            continue
        hq = dmap[dates[0]]
        # 上一期：优先用严格相邻上一季度，没有则用再上一期季度
        h_prev = dmap[dates[1]] if len(dates) > 1 else None
        if not h_prev or h_prev <= 0 or hq <= 0:
            continue
        dh = max(-0.5, min(0.5, h_prev / hq - 1.0))
        out[code] = (hq, h_prev, dh, dates[0])
    return out


def _fetch_industries():
    ind_boards = [b for b in boards.catalog_items("industry") if str(b.get("code") or "").startswith("881")]
    out = {}

    def one(b):
        return b["name"], boards.board_constituents(b["code"])

    with ThreadPoolExecutor(max_workers=12) as pool:
        for name, cons in pool.map(one, ind_boards):
            for x in cons or []:
                c = x.get("code")
                if c:
                    out.setdefault(c, name)
    return out


# ==================== 后复权 K 线：σ60 / A / ret_20d ====================
def _kline_features_one(ths):
    s = _sina_prefix(ths)
    for param in (f"{s},day,,,70,hfq", f"{s},day,,,70,qfq", f"{s},day,,,70,"):
        try:
            r = period_returns._HTTP.get(TX_KLINE, params={"param": param}, timeout=8)
            if r.status_code != 200:
                continue
            node = (r.json().get("data") or {}).get(s) or {}
            arr = node.get("hfqday") or node.get("qfqday") or node.get("day") or []
            if not arr:
                continue
            last_date = str(arr[-1][0])[:10]
            # 末根日期过旧（退市/长期停牌）过滤
            try:
                dt_last = _dt.datetime.strptime(last_date, "%Y-%m-%d").date()
                if (_dt.date.today() - dt_last).days > 12:
                    return {"stale": True, "last_date": last_date}
            except Exception:
                pass
            closes, highs, lows = [], [], []
            for x in arr:
                if len(x) < 5 or not x[2]:
                    continue
                c, h, lo = float(x[2]), float(x[3] or x[2]), float(x[4] or x[2])
                if c <= 0 or h <= 0 or lo <= 0:
                    continue
                closes.append(c)
                highs.append(h)
                lows.append(lo)
            if len(closes) < 21:
                return {"stale": True, "last_date": last_date}
            ret_20d = (closes[-1] / closes[-21] - 1.0) * 100 if closes[-21] > 0 else None
            sig60 = None
            if len(closes) >= 61:
                rets = np.diff(np.array(closes[-61:], dtype=float)) / np.array(closes[-61:-1], dtype=float)
                rets = rets[np.isfinite(rets)]
                if len(rets) == 60:
                    sig60 = float(np.std(rets, ddof=1)) * 100.0   # %（截面 z 不受常数倍影响）
            amp_a = None
            if len(closes) >= 20:
                idx = list(range(len(closes) - 20, len(closes)))
                idx.sort(key=lambda i: closes[i])
                low5, high5 = idx[:5], idx[-5:]
                al = np.mean([highs[i] / lows[i] - 1.0 for i in low5]) * 100.0
                ah = np.mean([highs[i] / lows[i] - 1.0 for i in high5]) * 100.0
                amp_a = float(ah - al)
            return {"sig60": sig60, "amp_a": amp_a, "ret_20d": ret_20d, "last_date": last_date, "stale": False,
                    "nbars": len(closes)}
        except Exception:
            continue
    return None


# ==================== 全量基础数据构建 ====================
def _build_fund_bundle():
    now_ms = int(time.time() * 1000)
    today = _dt.date.today()
    today_str = today.strftime("%Y-%m-%d")
    d_start = (today - _dt.timedelta(days=365)).strftime("%Y-%m-%d")
    h_start = (today - _dt.timedelta(days=230)).strftime("%Y-%m-%d")

    tickers = [t for t in fuyao.tickers_all() if t.get("thscode") and t.get("asset_type") == "a-share"]
    codes = [t["thscode"] for t in tickers]
    batches = [codes[i:i + 10] for i in range(0, len(codes), 10)]

    statements = {}
    for kind in ("cashflow", "income", "balance"):
        acc = {}
        with ThreadPoolExecutor(max_workers=20) as pool:
            for part in pool.map(lambda b: fuyao.statement_batch(kind, b, period="quarterly", limit=8)["items"], batches):
                acc.update(part or {})
        statements[kind] = acc

    cf_all, inc_all, bal_all = statements["cashflow"], statements["income"], statements["balance"]
    fin_data = {}
    for c in codes:
        cf_t = _extract_ttm_rows(cf_all.get(c), now_ms, ["act_cash_flow_net", "pay_fixed_assets_etc_cash"])
        inc_t = _extract_ttm_rows(inc_all.get(c), now_ms, ["operating_income", "parent_holder_net_profit"])
        # 平均总资产：用最近 4 个季度末 balance 的 assets_total 均值
        assets_vals = []
        bal_rows = bal_all.get(c) or []
        bmap = {}
        for r in bal_rows:
            rd = int(r.get("report_date_ms") or 0)
            if rd and rd > now_ms:
                continue
            try:
                fy = int(r.get("fiscal_year"))
            except Exception:
                continue
            qm = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "FY": 4}.get(str(r.get("fiscal_period") or "").upper())
            if qm and ((fy, qm) not in bmap or rd >= bmap[(fy, qm)][0]):
                if qm and r.get("assets_total") is not None:
                    bmap[(fy, qm)] = (rd, float(r["assets_total"]))
        if inc_t:
            fy_s, q_s = inc_t["_q_label"][:4], inc_t["_q_label"][-1]
            fy_i, q_i = int(fy_s), int(q_s)
            qs = []
            cy, cq = fy_i, q_i
            for _ in range(4):
                qs.append((cy, cq))
                cy, cq = _prev_q(cy, cq)
            assets_vals = [bmap[k][1] for k in qs if k in bmap]
        assets_avg = sum(assets_vals) / len(assets_vals) if assets_vals else None

        ocf = cf_t["act_cash_flow_net"] if cf_t else None
        capex = cf_t["pay_fixed_assets_etc_cash"] if cf_t else None
        rev = inc_t["operating_income"] if inc_t else None
        np_p = inc_t["parent_holder_net_profit"] if inc_t else None
        fin_rd_ms = max((cf_t or {}).get("_rd_ms", 0), (inc_t or {}).get("_rd_ms", 0))
        pe_ms = max((cf_t or {}).get("_pe_ms", 0), (inc_t or {}).get("_pe_ms", 0))
        fin_data[c] = {
            "ocf_ttm": ocf, "capex_ttm": capex, "rev_ttm": rev, "np_parent_ttm": np_p,
            "assets_avg": assets_avg, "fin_q": (inc_t or cf_t or {}).get("_q_label") or "",
            "fin_report_date": _dt.datetime.fromtimestamp(fin_rd_ms / 1000).strftime("%Y-%m-%d") if fin_rd_ms else "",
            "fin_period_end": _dt.datetime.fromtimestamp(pe_ms / 1000).strftime("%Y-%m-%d") if pe_ms else "",
        }

    dps_map = _fetch_dividends(today_str, d_start)
    holder_map = _fetch_holders(today_str, h_start)
    ind_map = _fetch_industries()

    # 估值 PB(MRQ) 批量补充（Fuyao 估值接口单批 50 只，PB 更精确；同时腾讯行情 pb 兜底）
    out_data = {}
    for t in tickers:
        c = t["thscode"]
        fd = fin_data.get(c) or {}
        hq_info = holder_map.get(t["ticker"])
        out_data[c] = {
            **fd,
            "dps_ttm": dps_map.get(t["ticker"], 0.0),
            "holder_num": hq_info[0] if hq_info else None,
            "holder_prev": hq_info[1] if hq_info else None,
            "dh": hq_info[2] if hq_info else None,
            "holder_date": hq_info[3] if hq_info else "",
            "industry": ind_map.get(c) or "其他",
            "list_date": t.get("list_date") or "",
            "name_base": t.get("name") or "",
        }
    return codes, out_data


def _build_mkt_bundle():
    items = market_stocks.universe()
    quotes = market_stocks.quotes_all(force=True)
    codes = []
    data = {}
    with ThreadPoolExecutor(max_workers=48) as pool:
        results = list(pool.map(_kline_features_one, [it["code"] for it in items]))
    for it, kf in zip(items, results):
        c = it["code"]
        qd = quotes.get(c) or {}
        if kf is None or kf.get("stale"):
            continue
        codes.append(c)
        data[c] = {**kf, "q": qd}

    # 沪深300 近 20 日涨跌幅（基准对照）
    bench_20d = None
    try:
        r = period_returns._HTTP.get(TX_KLINE, params={"param": "sh000300,day,,,25,"}, timeout=8).json()
        arr = ((r.get("data") or {}).get("sh000300") or {}).get("day") or []
        cls = [float(x[2]) for x in arr if len(x) >= 3 and x[2]]
        if len(cls) >= 21:
            bench_20d = round((cls[-1] / cls[-21] - 1.0) * 100, 2)
    except Exception:
        pass
    return codes, data, bench_20d


def _save_pickle(path, obj):
    try:
        tmp = path.with_suffix(".tmp")
        with open(tmp, "wb") as f:
            pickle.dump(obj, f, protocol=4)
        tmp.replace(path)
    except Exception:
        pass


def _load_pickle(path, expect_ver):
    try:
        if path.exists():
            with open(path, "rb") as f:
                obj = pickle.load(f)
            if obj.get("ver") == expect_ver:
                return obj
    except Exception:
        pass
    return None


def _k_ttl():
    return KLINE_TTL_TRADE if period_returns._is_trading_now() else KLINE_TTL_OFF


def ensure_fund(force=False, stage_cb=None):
    now = time.time()
    with _LOCK:
        if _FUND["data"] and (now - _FUND["ts"] < FUND_TTL) and not force:
            return True
    disk = None if force else _load_pickle(FUND_DISK, CACHE_VER)
    if disk and (now - float(disk.get("ts", 0)) < FUND_TTL):
        with _LOCK:
            _FUND.update(disk["fund"])
            _FUND["ts"] = float(disk["ts"])
        return True
    if stage_cb:
        stage_cb("拉取财报 TTM / 分红股息率 / 股东户数 / 行业分类…", 10)
    codes, data = _build_fund_bundle()
    built_at = time.strftime("%Y-%m-%d %H:%M:%S")
    fund = {"built_at": built_at, "codes": codes, "data": data,
            "industries": sorted({v["industry"] for v in data.values() if v.get("industry")}),
            "ts": now}
    with _LOCK:
        _FUND.clear()
        _FUND.update(fund)
    _save_pickle(FUND_DISK, {"ver": CACHE_VER, "ts": now, "fund": {k: v for k, v in fund.items() if k != "ts"}})
    if stage_cb:
        stage_cb("财务与户数数据就绪", 50)
    return True


def ensure_mkt(force=False, stage_cb=None):
    now = time.time()
    with _LOCK:
        if _MKT["data"] and (now - _MKT["ts"] < _k_ttl()) and not force:
            return True
    disk = None if force else _load_pickle(MKT_DISK, CACHE_VER)
    if disk and (now - float(disk.get("ts", 0)) < _k_ttl()):
        with _LOCK:
            _MKT.update(disk["mkt"])
            _MKT["ts"] = float(disk["ts"])
        return True
    if stage_cb:
        stage_cb("拉取全市场后复权日 K 计算 σ60 与理想振幅 A…", 55)
    codes, data, bench_20d = _build_mkt_bundle()
    built_at = time.strftime("%Y-%m-%d %H:%M:%S")
    mkt = {"built_at": built_at, "codes": codes, "data": data, "bench_20d": bench_20d, "ts": now}
    with _LOCK:
        _MKT.clear()
        _MKT.update(mkt)
    _save_pickle(MKT_DISK, {"ver": CACHE_VER, "ts": now, "mkt": {k: v for k, v in mkt.items() if k != "ts"}})
    if stage_cb:
        stage_cb("行情数据就绪，计算十大因子得分…", 90)
    return True


def refresh_all(force=False, stage_cb=None):
    ensure_fund(force=force, stage_cb=stage_cb)
    ensure_mkt(force=force, stage_cb=stage_cb)


def _bg_build(force=False):
    global _BUILDING
    with _LOCK:
        if _BUILDING:
            return
        _BUILDING = True
        _STAGE["error"] = ""

    def cb(stage, pct):
        with _LOCK:
            _STAGE["stage"] = stage
            _STAGE["progress"] = pct

    try:
        refresh_all(force=force, stage_cb=cb)
        # 触发一次默认口径得分缓存
        _compute_universe(exclude_st=True)
        cb("十大因子看板已就绪", 100)
    except Exception as e:
        with _LOCK:
            _STAGE["error"] = f"{type(e).__name__}: {e}"
            _STAGE["stage"] = "构建失败"
    finally:
        with _LOCK:
            _BUILDING = False


def warm_factor_loop(initial_delay=70, interval=30 * 60):
    """后台定时预热因子基础数据与得分缓存。"""
    def loop():
        time.sleep(initial_delay)
        while True:
            try:
                if not _BUILDING:
                    # 财报缓存过期先拉财报，K 线缓存过期再拉 K 线
                    need_fund = time.time() - _FUND["ts"] >= FUND_TTL
                    need_mkt = time.time() - _MKT["ts"] >= _k_ttl()
                    if need_fund or need_mkt or not _FUND["data"] or not _MKT["data"]:
                        _bg_build(force=False)
            except Exception:
                pass
            time.sleep(interval)
    threading.Thread(target=loop, daemon=True).start()


def _sina_of(ths):
    c = str(ths)[:6]
    if str(ths).endswith(".SH"):
        return "sh" + c
    if str(ths).endswith(".BJ"):
        return "bj" + c
    return "sz" + c


def _bg_mkt_refresh():
    global _BUILDING
    with _LOCK:
        if _BUILDING:
            return
        _BUILDING = True
        _STAGE["error"] = ""
    try:
        _STAGE["stage"] = "正在刷新全市场后复权 K 线与实时行情…"
        _STAGE["progress"] = 30
        ensure_mkt(force=True)
        _compute_universe(exclude_st=True)
        _STAGE["stage"] = "十大因子实时截面已刷新"
        _STAGE["progress"] = 100
    except Exception as e:
        _STAGE["error"] = f"{type(e).__name__}: {e}"
        _STAGE["stage"] = "刷新失败"
    finally:
        with _LOCK:
            _BUILDING = False


def trigger_mkt_refresh_async():
    threading.Thread(target=_bg_mkt_refresh, daemon=True).start()


def trigger_build_async(force=False):
    t = threading.Thread(target=_bg_build, args=(force,), daemon=True)
    t.start()
    return t


# ==================== 因子计算引擎 ====================
def _zscore_valid(x):
    m = ~np.isnan(x)
    n = int(m.sum())
    out = np.full_like(x, np.nan, dtype=float)
    if n < 20:
        return out
    v = x[m]
    mu = v.mean()
    sd = v.std(ddof=0)
    if sd < 1e-12:
        out[m] = 0.0
    else:
        out[m] = (v - mu) / sd
    return out


def cs_zscore(x):
    """横截面 2%/98% 去极值后标准化：(x_clipped − 均值) / 标准差。"""
    m = ~np.isnan(x)
    if int(m.sum()) < 20:
        return np.full_like(x, np.nan, dtype=float)
    lo, hi = np.nanpercentile(x[m], [2, 98])
    xc = x.copy()
    xc[m] = np.clip(xc[m], lo, hi)
    return _zscore_valid(xc)


def _z0(x):
    """复合腿 z 缺失以截面中性 0 填充。"""
    return np.nan_to_num(cs_zscore(x), nan=0.0)


def _preprocess_final(f_raw, lnmv, ind_codes):
    """回测统一预处理：2%/98% 去极值 -> z-score -> 市值 + 行业哑变量 OLS 中性化 -> 残差 z-score。"""
    wz = cs_zscore(f_raw)   # winsorize + zscore
    out = np.full_like(wz, np.nan, dtype=float)
    m = ~np.isnan(wz)
    n = int(m.sum())
    if n < 50:
        return wz
    inds = sorted({ind_codes[i] for i in np.where(m)[0]})
    # 行业组数过多或样本过少时退化为只做市值中性
    if len(inds) > max(10, n // 4):
        X = np.column_stack([np.ones(n), lnmv[m]])
    else:
        ind_index = {name: j for j, name in enumerate(inds)}
        D_mat = np.zeros((n, len(inds)))
        col_idx = np.array([ind_index[ind_codes[i]] for i in np.where(m)[0]])
        D_mat[np.arange(n), col_idx] = 1.0
        # 去掉一个行业哑变量避免与截距完全共线（lstsq 本身可处理，省略首列更干净）
        X = np.column_stack([np.ones(n), lnmv[m], D_mat[:, 1:]]) if len(inds) > 1 else np.column_stack([np.ones(n), lnmv[m]])
    try:
        beta, *_ = np.linalg.lstsq(X, wz[m], rcond=None)
        resid = wz[m] - X @ beta
        mu = resid.mean()
        sd = resid.std(ddof=0)
        out[m] = (resid - mu) / sd if sd > 1e-12 else 0.0
    except Exception:
        out[m] = wz[m]
    return out


def _compute_universe(exclude_st=True, market="全部"):
    """返回 dict：codes、基本信息矩阵、十个因子的 raw_value / score / raw_z 以及各腿 z 值。"""
    quotes_live = market_stocks.quotes_all() or {}
    q_live_ts = market_stocks._Q_CACHE.get("ts", 0)
    with _LOCK:
        fdata = dict(_FUND["data"])
        mdata = dict(_MKT["data"])
        fund_ts, mkt_ts = _FUND["ts"], _MKT["ts"]

    cache_key = (round(fund_ts, 3), round(mkt_ts, 3), int(exclude_st), market, int(q_live_ts // 30))
    with _LOCK:
        if cache_key in _RES_CACHE:
            return _RES_CACHE[cache_key]

    codes_all = sorted(set(fdata.keys()) & set(mdata.keys()))
    rows_meta = []
    keep_codes = []
    for c in codes_all:
        fd = fdata[c]
        md = mdata[c]
        q = md.get("q") or {}
        name = q.get("name") or fd.get("name_base") or c
        mkt = _market_of(c)
        price = q.get("price")
        if not price or price <= 0:
            continue
        if exclude_st and ("ST" in name.upper() or "退" in name):
            continue
        if market and market != "全部" and mkt != market:
            continue
        mrow = md.copy()
        mrow["q"] = q
        keep_codes.append(c)
        rows_meta.append((name, mkt, fd, q, mrow))

    n = len(keep_codes)
    F = {
        "D": np.full(n, np.nan), "sig60": np.full(n, np.nan), "amp_a": np.full(n, np.nan),
        "lnmv": np.full(n, np.nan), "BP": np.full(n, np.nan), "pe": np.full(n, np.nan),
        "ocf_rev": np.full(n, np.nan), "apr_ttm": np.full(n, np.nan), "fcf_yield": np.full(n, np.nan),
        "roe_ttm": np.full(n, np.nan), "dh": np.full(n, np.nan),
    }
    price_a = np.full(n, np.nan)
    change_a = np.full(n, np.nan)
    ret20_a = np.full(n, np.nan)
    mv_a = np.full(n, np.nan)
    amount_a = np.full(n, np.nan)
    ind_names = []
    fin_qs, fin_dates, holder_dates = [], [], []

    for i, (name, mkt, fd, q, mrow) in enumerate(rows_meta):
        ql = quotes_live.get(keep_codes[i]) or {}
        if ql:
            q = {**q, **{k: v for k, v in ql.items() if v is not None}}
        price = q.get("price")
        if not price or price <= 0:
            price = np.nan
        tmv_yi = q.get("total_mv") or q.get("float_mv")
        tmv_yuan = (float(tmv_yi) * 1e8) if tmv_yi and tmv_yi > 0 else np.nan
        mv_a[i] = tmv_yi if tmv_yi else np.nan
        lnmv = math.log(tmv_yuan) if tmv_yuan and tmv_yuan > 0 else np.nan
        F["lnmv"][i] = lnmv

        # PB(MRQ)：腾讯 q.pb 兜底，优先保证 BP 与 equity 一致
        pb = q.get("pb")
        bp = (1.0 / pb) if pb and pb > 0 else np.nan
        F["BP"][i] = bp
        equity = tmv_yuan * bp if (not math.isnan(bp) and tmv_yuan and tmv_yuan > 0) else np.nan

        F["sig60"][i] = mrow["sig60"] if mrow.get("sig60") is not None else np.nan
        F["amp_a"][i] = mrow["amp_a"] if mrow.get("amp_a") is not None else np.nan
        F["dh"][i] = fd["dh"] if fd.get("dh") is not None else np.nan

        d_val = (fd.get("dps_ttm") or 0.0) / price if price > 0 else np.nan
        F["D"][i] = d_val

        pe = q.get("pe_ttm")
        F["pe"][i] = pe if pe is not None else np.nan

        ocf, capex, rev = fd.get("ocf_ttm"), fd.get("capex_ttm"), fd.get("rev_ttm")
        F["ocf_rev"][i] = (ocf / rev) if (ocf is not None and rev and rev > 0) else np.nan
        F["fcf_yield"][i] = ((ocf - (capex or 0.0)) / tmv_yuan) if (ocf is not None and tmv_yuan and tmv_yuan > 0) else np.nan
        F["apr_ttm"][i] = ((fd["np_parent_ttm"] - ocf) / fd["assets_avg"]) if (fd.get("np_parent_ttm") is not None and ocf is not None and fd.get("assets_avg") and fd["assets_avg"] > 0) else np.nan
        np_p = fd.get("np_parent_ttm")
        F["roe_ttm"][i] = (np_p / equity) if (np_p is not None and not math.isnan(equity) and equity > 0) else np.nan

        price_a[i] = price
        change_a[i] = q.get("change") if q.get("change") is not None else np.nan
        ret20_a[i] = mrow.get("ret_20d") if mrow.get("ret_20d") is not None else np.nan
        amount_a[i] = q.get("amount") if q.get("amount") is not None else np.nan
        ind_names.append(fd.get("industry") or "其他")
        fin_qs.append(fd.get("fin_q") or "")
        fin_dates.append(fd.get("fin_report_date") or "")
        holder_dates.append(fd.get("holder_date") or "")

    # 公共 z 腿
    z_D = _z0(F["D"])
    z_sig60 = _z0(F["sig60"])
    z_neg_sig = -z_sig60
    z_A = cs_zscore(F["amp_a"])
    neg_zA = -np.nan_to_num(z_A, nan=0.0)
    z_BP = _z0(F["BP"])
    lnmv_valid = F["lnmv"][~np.isnan(F["lnmv"])]
    mean_lnmv = float(lnmv_valid.mean()) if len(lnmv_valid) else 0.0
    mv_dev_sq = (np.nan_to_num(F["lnmv"], nan=mean_lnmv) - mean_lnmv) ** 2
    mv_dev_sq[np.isnan(F["lnmv"])] = np.nan
    z_mv_dev = _z0(mv_dev_sq)
    z_ocf_rev = cs_zscore(F["ocf_rev"])
    z_apr = cs_zscore(F["apr_ttm"])
    z_fcf = cs_zscore(F["fcf_yield"])
    z_dh = cs_zscore(F["dh"])
    z_ROE = cs_zscore(F["roe_ttm"])
    ep = np.where((F["pe"] > 0), 1.0 / np.where(F["pe"] > 0, F["pe"], 1.0), np.nan)
    z_EP = cs_zscore(ep)

    # 嵌套复合中间因子：先各自合成，再进入外层时做 z 标准化
    amp_div_lowvol_raw = (-np.nan_to_num(z_A, nan=0.0) + z_D - z_sig60) / 3.0
    # 若 σ60/A 缺失视为中性，不阻断；div_amp_lowvol 复合内部显式权重 /3 与公式一致
    cft_z_ocf = np.nan_to_num(z_ocf_rev, nan=0.0)
    cft_z_apr = np.nan_to_num(z_apr, nan=0.0)
    cft_z_fcf = np.nan_to_num(z_fcf, nan=0.0)
    cash_flow_trio_raw = (cft_z_ocf + cft_z_apr + cft_z_fcf) / 3.0

    z_ampdl_nested = _z0(amp_div_lowvol_raw)
    z_cft_nested = _z0(cash_flow_trio_raw)

    factor_arrays = {}
    # 1 four_low_corr
    factor_arrays["four_low_corr"] = {
        "raw": (z_D - z_sig60 + z_BP - z_mv_dev) / 4.0,
        "legs": {"D": z_D, "sig60": -z_sig60, "BP": z_BP, "mv_dev": -z_mv_dev},
        "require": F["sig60"],
    }
    # 2 amp_cash_holder
    factor_arrays["amp_cash_holder"] = {
        "raw": (z_ampdl_nested + np.nan_to_num(z_ocf_rev, nan=0.0) + np.nan_to_num(z_dh, nan=0.0)) / 3.0,
        "legs": {"z_ampdl": z_ampdl_nested, "z_ocf_rev": np.nan_to_num(z_ocf_rev, nan=0.0), "z_dh": np.nan_to_num(z_dh, nan=0.0)},
        "require": F["sig60"],
    }
    # 3 amp_div_lowvol
    factor_arrays["amp_div_lowvol"] = {
        "raw": amp_div_lowvol_raw,
        "legs": {"neg_zA": -np.nan_to_num(z_A, nan=0.0), "z_D": z_D, "neg_zSig": -z_sig60},
        "require": F["sig60"],
    }
    # 4 div_lowvol_bp
    factor_arrays["div_lowvol_bp"] = {
        "raw": (z_D - z_sig60 + z_BP) / 3.0,
        "legs": {"z_D": z_D, "neg_zSig": -z_sig60, "z_BP": z_BP},
        "require": F["sig60"],
    }
    # 5 dividend_yield
    factor_arrays["dividend_yield"] = {
        "raw": F["D"],
        "legs": {"raw_D": F["D"]},
        "require": F["D"],
    }
    # 6 div_amp_cash
    factor_arrays["div_amp_cash"] = {
        "raw": 0.5 * z_ampdl_nested + 0.5 * z_cft_nested,
        "legs": {"z_ampdl": z_ampdl_nested, "z_cft": z_cft_nested, "z_ocf_rev": np.nan_to_num(z_ocf_rev, nan=0.0), "z_fcf": np.nan_to_num(z_fcf, nan=0.0)},
        "require": F["sig60"],
    }
    # 7 quality_div_lowvol
    factor_arrays["quality_div_lowvol"] = {
        "raw": (np.nan_to_num(z_ROE, nan=0.0) + z_D - z_sig60) / 3.0,
        "legs": {"z_ROE": np.nan_to_num(z_ROE, nan=0.0), "z_D": z_D, "neg_zSig": -z_sig60},
        "require": F["sig60"],
    }
    # 8 ocf_rev_ttm
    factor_arrays["ocf_rev_ttm"] = {
        "raw": F["ocf_rev"],
        "legs": {"raw_ocf_rev": F["ocf_rev"]},
        "require": F["ocf_rev"],
    }
    # 9 holder_chg1
    factor_arrays["holder_chg1"] = {
        "raw": F["dh"],
        "legs": {"raw_dh": F["dh"]},
        "require": F["dh"],
    }
    # 10 ep_minus_spread
    factor_arrays["ep_minus_spread"] = {
        "raw": 0.5 * np.nan_to_num(z_EP, nan=0.0) + 0.5 * z_D,
        "legs": {"z_EP": np.nan_to_num(z_EP, nan=0.0), "z_D": z_D},
        "require": None,
    }

    # 对全部因子统一做最终预处理，并处理 require（单因子或依赖 K 线的因子要求原始输入非空）
    factors_out = {}
    for key, fa in factor_arrays.items():
        raw = fa["raw"].astype(float).copy()
        if fa["require"] is not None:
            raw[np.isnan(fa["require"])] = np.nan
        # raw_z：2/98 去极值 + z-score（未中性化，展示用统一 z 标尺）
        raw_z = cs_zscore(raw)
        score = _preprocess_final(raw, F["lnmv"], ind_names)
        factors_out[key] = {"raw_value": raw, "raw_z": raw_z, "score": score, "legs": fa["legs"]}

    result = {
        "n": n, "codes": keep_codes, "names": np.array([m[0] for m in rows_meta], dtype=object),
        "markets": np.array([m[1] for m in rows_meta], dtype=object), "industries": np.array(ind_names, dtype=object),
        "price": price_a, "change": change_a, "ret20d": ret20_a, "mv_yi": mv_a, "amount": amount_a,
        "D": F["D"], "pe": F["pe"], "BP": F["BP"], "sig60": F["sig60"], "amp_a": F["amp_a"],
        "roe_ttm": F["roe_ttm"], "ocf_rev": F["ocf_rev"], "dh": F["dh"],
        "holder_num": np.array([(m[2].get("holder_num") or np.nan) for m in rows_meta], dtype=float),
        "fin_q": fin_qs, "fin_report_date": fin_dates, "holder_date": holder_dates,
        "factors": factors_out,
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fund_built_at": _FUND.get("built_at", ""), "mkt_built_at": _MKT.get("built_at", ""),
        "bench_20d": _MKT.get("bench_20d"),
    }
    with _LOCK:
        # 只保留最近 6 个参数组合结果，防止内存膨胀
        if len(_RES_CACHE) > 6:
            for k0 in list(_RES_CACHE.keys())[:-3]:
                _RES_CACHE.pop(k0, None)
        _RES_CACHE[cache_key] = result
    return result


def _order_indices(arr, desc=True):
    """NaN 永远沉底的排序索引。"""
    valid = np.where(~np.isnan(arr))[0]
    bad = np.where(np.isnan(arr))[0]
    v = arr[valid]
    order = np.argsort(-v if desc else v, kind="mergesort")
    return np.concatenate([valid[order], bad])


def _top_idx(res, key, pool_n, sort_mode="score"):
    f = res["factors"][key]
    arr = f["score"] if sort_mode == "score" else f["raw_z"]
    order = _order_indices(arr, desc=True)
    order = [int(i) for i in order if not np.isnan(arr[i])]
    return order[:pool_n], order


def _round(v, nd=4):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(float(v), nd)


def build_status():
    with _LOCK:
        return {
            "ready": bool(_FUND["data"] and _MKT["data"]),
            "building": _BUILDING,
            "stage": _STAGE["stage"],
            "progress": _STAGE["progress"],
            "error": _STAGE["error"],
            "fund_ready": bool(_FUND["data"]),
            "mkt_ready": bool(_MKT["data"]),
            "fund_built_at": _FUND.get("built_at", ""),
            "mkt_built_at": _MKT.get("built_at", ""),
        }


def _overlap_matrix(top_lists, keys):
    mat = []
    sets = {k: set(top_lists[k]) for k in keys}
    for a in keys:
        row = []
        for b in keys:
            row.append(len(sets[a] & sets[b]))
        mat.append(row)
    return mat


def build_dashboard(exclude_st=True, market="全部", top_n=100, refresh=False):
    if refresh or not (_FUND["data"] and _MKT["data"]):
        if not _BUILDING:
            trigger_build_async(force=bool(refresh))
        if not (_FUND["data"] and _MKT["data"]):
            return {"ready": False, **build_status(), "factor_defs": FACTOR_DEFS}

    # 如果 K 线缓存过期，后台异步刷新但不阻塞当前看板返回
    if time.time() - _MKT["ts"] > _k_ttl() * 1.5 and not _BUILDING:
        trigger_build_async(force=False)

    res = _compute_universe(exclude_st=exclude_st, market=market)
    n = res["n"]
    if n < 50:
        return {"ready": False, **build_status(), "error": "当前筛选范围内有效股票不足", "factor_defs": FACTOR_DEFS}

    top_lists = {}
    cards = []
    for fd in FACTOR_DEFS:
        k = fd["key"]
        idxs, all_order = _top_idx(res, k, 100, "score")
        top_lists[k] = idxs
        chg_vals = [res["change"][i] for i in idxs if not np.isnan(res["change"][i])]
        r20_vals = [res["ret20d"][i] for i in idxs if not np.isnan(res["ret20d"][i])]
        d_vals = [res["D"][i] * 100 for i in idxs if not np.isnan(res["D"][i])]
        mv_vals = sorted(res["mv_yi"][i] for i in idxs if not np.isnan(res["mv_yi"][i]))
        mv_med = quantile_py(mv_vals, 0.5) if mv_vals else None
        # 行业分布 top3
        ic = {}
        for i in idxs:
            ind = res["industries"][i]
            ic[ind] = ic.get(ind, 0) + 1
        top_inds = sorted(ic.items(), key=lambda x: -x[1])[:4]
        # Top 5 预览（按回测口径得分）
        top5 = [{"name": res["names"][i], "code": res["codes"][i], "key": _sina_of(res["codes"][i]),
                 "change": _round(res["change"][i], 2),
                 "score": _round(res["factors"][k]["score"][i], 2)} for i in idxs[:5]]
        cards.append({
            "key": k, "rank_no": fd["rank_no"], "name": fd["name"], "cn": fd["cn"],
            "backtest_excess": fd["backtest_excess"], "backtest_turnover": fd["backtest_turnover"],
            "formula": fd["formula"], "meaning": fd["meaning"],
            "pool_count": len(all_order),
            "top_n": len(idxs),
            "today_eq": _round(sum(chg_vals) / len(chg_vals), 2) if chg_vals else None,
            "ret20_eq": _round(sum(r20_vals) / len(r20_vals), 2) if r20_vals else None,
            "avg_div": _round(sum(d_vals) / len(d_vals), 2) if d_vals else None,
            "median_mv_yi": _round(mv_med, 0) if mv_med else None,
            "top_industries": [{"name": a, "count": b} for a, b in top_inds],
            "top5": top5,
        })

    keys = [f["key"] for f in FACTOR_DEFS]
    matrix = _overlap_matrix(top_lists, keys)

    # 多因子共振：统计每只股票进入各因子 Top100 的次数
    hit_info = {}
    for k in keys:
        _, all_order = _top_idx(res, k, 100, "score")
        for rank_pos, i in enumerate(all_order[:100], start=1):
            rec = hit_info.setdefault(i, [])
            rec.append((k, rank_pos))
    resonance_rows = []
    for i, hits in hit_info.items():
        if len(hits) < 2:
            continue
        # 同时计算其在各因子中的平均得分分位（越高越强）
        pcts = []
        for k, _ in hits:
            pcts.append(_pct_rank_of(res["factors"][k]["score"], i))
        avg_pct = sum(pcts) / len(pcts) if pcts else 0
        hit_keys = [h[0] for h in sorted(hits, key=lambda x: x[1])]
        resonance_rows.append({
            "code": res["codes"][i], "key": _sina_of(res["codes"][i]), "name": res["names"][i], "industry": res["industries"][i],
            "market": res["markets"][i], "price": _round(res["price"][i], 2),
            "change": _round(res["change"][i], 2), "ret20d": _round(res["ret20d"][i], 2),
            "D": _round(res["D"][i] * 100, 2), "pe": _round(res["pe"][i], 2),
            "mv_yi": _round(res["mv_yi"][i], 0),
            "hits_n": len(hits), "hit_factors": hit_keys, "avg_pct": round(avg_pct, 1),
        })
    resonance_rows.sort(key=lambda r: (-r["hits_n"], -r["avg_pct"]))

    # 行业计数（当前范围）
    ind_cnt = {}
    for ind in res["industries"]:
        ind_cnt[ind] = ind_cnt.get(ind, 0) + 1

    return {
        "ready": True,
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fund_built_at": _FUND.get("built_at", ""),
        "mkt_built_at": _MKT.get("built_at", ""),
        "universe_n": n,
        "exclude_st": exclude_st,
        "market": market,
        "bench_20d": _MKT.get("bench_20d"),
        "factor_defs": FACTOR_DEFS,
        "cards": cards,
        "matrix_keys": keys,
        "overlap_matrix": matrix,
        "resonance_rows": resonance_rows[:600],
        "industries": sorted(ind_cnt.keys()),
        "building": _BUILDING,
    }


def quantile_py(sorted_vals, q):
    if not sorted_vals:
        return None
    pos = (len(sorted_vals) - 1) * q
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _pct_rank_of(arr, idx):
    v = arr[idx]
    if np.isnan(v):
        return 50.0
    valid = arr[~np.isnan(arr)]
    if not len(valid):
        return 50.0
    return float((valid <= v).sum() / len(valid) * 100)


def build_detail(factor_key="div_lowvol_bp", pool_n=100, exclude_st=True, market="全部", refresh=False, sort_mode="score"):
    if factor_key not in FACTOR_BY_KEY:
        factor_key = "div_lowvol_bp"
    if refresh or not (_FUND["data"] and _MKT["data"]):
        if not _BUILDING:
            trigger_build_async(force=bool(refresh))
        if not (_FUND["data"] and _MKT["data"]):
            return {"ready": False, **build_status()}

    res = _compute_universe(exclude_st=exclude_st, market=market)
    fd = FACTOR_BY_KEY[factor_key]
    fobj = res["factors"][factor_key]
    raw_rank_arr = fobj["raw_value"]
    arr = fobj["score"] if sort_mode != "raw" else fobj["raw_value"]
    order = [int(i) for i in _order_indices(arr, desc=True) if not np.isnan(arr[i])]
    pool_n = max(20, min(int(pool_n or 100), 1000))
    idxs = order[:pool_n]

    # 全 TopN 池子统计（不受分页/行业筛选影响，用于卡片下方摘要）
    vals = [fobj["score"][i] for i in idxs if not np.isnan(fobj["score"][i])]
    d_vals = [res["D"][i] * 100 for i in idxs if not np.isnan(res["D"][i])]
    mv_vals = sorted(res["mv_yi"][i] for i in idxs if not np.isnan(res["mv_yi"][i]))
    ic = {}
    for i in idxs:
        ind = res["industries"][i]
        ic[ind] = ic.get(ind, 0) + 1
    top_inds = sorted(ic.items(), key=lambda x: -x[1])[:8]

    leg_keys = [lk for lk, _ in fd["legs"]]
    rows = []
    for pos, i in enumerate(idxs, start=1):
        leg_vals = {}
        for lk in leg_keys:
            la = fobj["legs"].get(lk)
            if la is not None:
                v = float(la[i])
                leg_vals[lk] = _round(v, 3)
        # 原始因子的原始值：单因子给原值，复合因子给合成 z
        raw_v = float(fobj["raw_value"][i])
        rows.append({
            "rank": pos, "code": res["codes"][i], "key": _sina_of(res["codes"][i]), "name": res["names"][i],
            "industry": res["industries"][i], "market": res["markets"][i],
            "price": _round(res["price"][i], 2), "change": _round(res["change"][i], 2),
            "ret20d": _round(res["ret20d"][i], 2), "mv_yi": _round(res["mv_yi"][i], 1),
            "pe": _round(res["pe"][i], 2), "pb": _round(1.0 / res["BP"][i] if res["BP"][i] and not np.isnan(res["BP"][i]) else np.nan, 2),
            "D": _round(res["D"][i] * 100, 2),
            "score": _round(fobj["score"][i], 3), "raw_z": _round(fobj["raw_z"][i], 3),
            "raw_value": _round(raw_v, 4),
            "legs": leg_vals,
            "fin_q": res["fin_q"][i], "fin_report_date": res["fin_report_date"][i], "holder_date": res["holder_date"][i],
        })

    return {
        "ready": True,
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "factor": fd,
        "pool_n": len(rows),
        "total_valid": len(order),
        "universe_n": res["n"],
        "summary": {
            "score_mean": _round(sum(vals) / len(vals), 2) if vals else None,
            "D_median": _round(quantile_py(sorted(d_vals), 0.5), 2) if d_vals else None,
            "mv_median": _round(quantile_py(mv_vals, 0.5), 0) if mv_vals else None,
            "top_industries": [{"name": a, "count": b} for a, b in top_inds],
        },
        "industries": sorted(set(res["industries"].tolist())),
        "rows": rows,
        "sort_mode": "raw" if sort_mode == "raw" else "score",
        "leg_defs": [{"key": lk, "label": lbl} for lk, lbl in fd["legs"]],
        "bench_20d": res.get("bench_20d"),
    }
