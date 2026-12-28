"""个股/ETF 时间窗口（5 / 10 / 15 / 30 / 60 个交易日）直观统计指标：

1. ret       区间涨幅（%）：现价/期初收盘 - 1
2. up_ratio  上涨天数占比（%）：窗口内上涨交易日天数 / 窗口交易日天数
3. vol       波动率（%）：窗口内每日涨跌幅（%）的标准差
4. amp       区间振幅（%）：(区间最高价 - 区间最低价) / 期初收盘价
5. mdd       最大回撤（%）：区间峰值到后续低点的最大跌幅深度（正数，越小越抗跌）
6. mvr       动量波动比：区间涨幅 / 日波动率，衡量涨得稳不稳
7. amt_ratio 放量倍数：窗口日均成交额 / 前一等长窗口日均成交额
8. avg_amt   日均成交额（亿元）

数据：腾讯前复权日 K（135 根，覆盖最长 60 日窗口及其前 60 日常量基准；北交所等无 qfq 时用不复权 day 兜底）。
"""
import json
import math
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import period_returns

WINDOW_DAYS = (5, 10, 15, 30, 60)
WINDOW_KEYS = tuple(f"{n}d" for n in WINDOW_DAYS)
VALID_CROSS_WINDOWS = ("1d",) + WINDOW_KEYS

DISK_FILE = Path(__file__).resolve().parent / "data" / "window_metrics_cache.json"
_T_CACHE = {}   # thscode -> {"5": {...}, "10": {...}, "15": {...}, "30": {...}, "60": {...}, "ts": ts}
_LOCK = threading.Lock()
_FETCH_LOCK = threading.Lock()
_DISK_LOADED = False
_LAST_SAVE = [0.0]

T_KLINE = period_returns.T_KLINE

# 指标定义：key, label, short, group, unit, decimals, desc（直观解释）
WINDOW_METRICS = [
    {"key": "ret", "label": "区间涨幅", "short": "涨幅", "group": "base", "unit": "%", "decimals": 2,
     "desc": "区间累计涨跌幅：最新价相对窗口起始日前收盘价的涨跌幅，看这段时间一共涨/跌了多少。"},
    {"key": "up_ratio", "label": "上涨天数占比", "short": "上涨占比", "group": "base", "unit": "%", "decimals": 1,
     "desc": "窗口内收涨的交易日天数占比（如 5 天里 3 天涨 = 60%）。占比高说明是连续稳步上涨，而不是只靠一两根大阳线。"},
    {"key": "vol", "label": "波动率", "short": "波动率", "group": "base", "unit": "%", "decimals": 2,
     "desc": "窗口内每日涨跌幅的标准差。数值越大说明每天上蹿下跳越剧烈；越小说明每天走势平稳。"},
    {"key": "amp", "label": "区间振幅", "short": "区间振幅", "group": "base", "unit": "%", "decimals": 2,
     "desc": "(区间最高价 - 区间最低价) ÷ 起始日前收盘价。衡量这段时间高低点之间总共折腾了多大空间。"},
    {"key": "mdd", "label": "最大回撤", "short": "最大回撤", "group": "base", "unit": "%", "decimals": 2,
     "desc": "窗口内从阶段最高点回落的最大幅度（正数表示回撤深度，如 15% 即最大浮亏 15%）。越小越抗跌，越大中途套牢越深。"},
    {"key": "mvr", "label": "动量波动比", "short": "动量波动比", "group": "base", "unit": "", "decimals": 2,
     "desc": "区间涨幅 ÷ 日波动率。每承受 1% 的日波动换来多少涨幅：正且高说明涨得稳、趋势干净。注意连续一字涨跌停时因每天涨跌幅几乎相同（日波动极小），比值绝对值会异常放大，需结合上涨占比一起看。"},
    {"key": "amt_ratio", "label": "放量倍数", "short": "放量倍数", "group": "base", "unit": "倍", "decimals": 2,
     "desc": "本窗口日均成交额 ÷ 前一个等长窗口日均成交额（5日对比前5日，30日对比前30日，60日对比前60日）。大于1说明近期在放量，小于1说明缩量。"},
    {"key": "avg_amt", "label": "日均成交额", "short": "日均成交", "group": "base", "unit": "亿", "decimals": 2,
     "desc": "窗口内平均每个交易日成交金额（亿元），衡量资金关注度和流动性。"},
    # ---- 趋势质量组：识别「真稳步趋势」vs「消息/单日/爆量脉冲」 ----
    {"key": "ret_no_max", "label": "剔单日涨幅", "short": "剔单日涨幅", "group": "quality", "unit": "%", "decimals": 2,
     "desc": "把窗口内涨得最猛那一天视为平盘（剔除）后，剩余交易日按复利算出的累计涨幅。若5日涨20%主要靠一天+15%，剔掉后只剩约4%；稳步上涨的股票拿掉最猛一天后依然很扎实。"},
    {"key": "top_day_share", "label": "涨幅集中度", "short": "涨幅集中度", "group": "quality", "unit": "%", "decimals": 1,
     "desc": "最大单日涨幅 ÷ 窗口内所有上涨日的涨幅总和。数值越高说明涨幅越集中在个别几天（易受消息刺激）；低于30%说明涨幅分散在很多个交易日里，较为均匀。区间下跌日为负时以上涨日总和为分母。"},
    {"key": "vol_surge", "label": "爆量倍数(对比60日)", "short": "爆量倍数", "group": "quality", "unit": "倍", "decimals": 2,
     "desc": "本窗口日均成交额 ÷ 窗口之前 60 个交易日的日均成交额。和过去两个月的平常量相比放大了几倍：平时1亿、最近10亿就是10倍，专门抓「平时冷门、突然爆量」的异动股。"},
    {"key": "prev_60d_ret", "label": "前60日涨幅(前期底色)", "short": "前60日涨幅", "group": "quality", "unit": "%", "decimals": 2,
     "desc": "本轮窗口开始之前 60 个交易日的区间涨幅（前期底色）。前60日也在稳步上涨属于「趋势延续」；前60日横盘或阴跌、最近才暴涨属于「平地起爆」，持续性往往更依赖消息。"},
    # ---- 抗极值稳健组：不怕一两根极端大阳线/大阴线绑架结论 ----
    {"key": "med_ret", "label": "中位日涨幅", "short": "中位日涨幅", "group": "robust", "unit": "%", "decimals": 2,
     "desc": "窗口内每天涨跌幅排队后最中间那一天的涨幅（如 5 日取第 3 名，30 日取第 15/16 名均值）。不怕单日暴涨暴跌：它代表这段时间「平常一天典型涨多少」，比区间总涨幅更能反映真实趋势。"},
    {"key": "trim_ret", "label": "掐头去尾涨幅", "short": "掐头去尾", "group": "robust", "unit": "%", "decimals": 2,
     "desc": "同时去掉涨最猛的1天和跌最狠的1天，剩余交易日复利计算的涨幅（截尾均值思想）。既剔除利好消息急拉，也剔除单日错杀大阴线，留下的才是大概率可重复的走势。"},
    {"key": "mad", "label": "典型日波幅(MAD)", "short": "典型波幅", "group": "robust", "unit": "%", "decimals": 2,
     "desc": "每日涨跌幅偏离中位数的典型距离（MAD×1.4826，口径与标准差可比）。不像普通波动率会被一次天地板平方放大，衡量「普通一天的典型上下幅度」。越小越稳。"},
    {"key": "rmvr", "label": "稳健动量比", "short": "稳健动量比", "group": "robust", "unit": "", "decimals": 2,
     "desc": "中位日涨幅 ÷ 典型日波幅(MAD)。是「动量波动比」的稳健升级版：分子分母都不怕单日极值。当典型波幅极小（个股<0.3%、ETF<0.08%，如连续一字板或极度冷门）时不计算比值，避免分母趋零虚高。"},
    # ---- 路径与资金组：看过程直不直、量是买出来的还是砸出来的 ----
    {"key": "eff_ratio", "label": "趋势直度(位移效率)", "short": "趋势直度", "group": "path", "unit": "%", "decimals": 0,
     "desc": "区间净对数收益 ÷ 每日对数收益绝对值之和（连续复利位移效率，严格在 -100%~+100%）。+100%＝一路直推毫无回撤，-100%＝一路直跌，0%＝原地来回折返跑。区分干净趋势与反复坐电梯。"},
    {"key": "up_vol_share", "label": "上涨日成交占比(涨跌量能)", "short": "涨日量占比", "group": "path", "unit": "%", "decimals": 1,
     "desc": "上涨日的成交额总和 ÷ 窗口总成交额（涨跌量比的稳健形式，避免全红无下跌日除数为0）。>50%说明成交额主要发生在上涨日（买盘放量、跌时缩量）；<50%说明量能集中在下跌日（拉高派发/出货嫌疑）。"},
    {"key": "dist_high", "label": "距区间高点距离", "short": "距高点距离", "group": "path", "unit": "%", "decimals": 2,
     "desc": "最新收盘价 ÷ 窗口内最高收盘价 − 1（≤0）。专治「区间涨幅好看但已跌下山顶」：若区间涨幅仍+20%，但此项为-16%，说明正在大幅回吐；越接近0说明越贴近近期高点强势区。"},
    {"key": "underwater", "label": "水下时间占比", "short": "水下占比", "group": "path", "unit": "%", "decimals": 1,
     "desc": "窗口内收盘价低于此前最高收盘价（处于回撤套牢状态）的天数占比。最大回撤告诉你最深套多少，它告诉你窗口内有多少天是套着的。越小说明越常创新高、持仓体验越好。"},
    # ---- 相对强弱与分位组：剥掉市场贝塔，跨牛熊可比 ----
    {"key": "excess_ret", "label": "超额收益(对沪深300)", "short": "超额收益", "group": "rel", "unit": "%", "decimals": 2,
     "desc": "标的窗口区间涨幅 − 同期沪深300指数涨幅。剔除大盘普涨/普跌的贝塔影响：大盘涨10%它涨12%，超额只有+2%；大盘跌8%它平盘，超额是+8%。正数越大说明自身驱动越强。"},
    {"key": "win_rate", "label": "跑赢基准天数占比", "short": "跑赢天数", "group": "rel", "unit": "%", "decimals": 1,
     "desc": "窗口内单日涨跌幅跑赢沪深300指数的天数占比（超额胜率/Batting Average）。不靠某一次暴拉跑赢，而是看是不是大多数交易日都稳定比指数强，天然抗单日消息噪声。"},
    {"key": "robust_score", "label": "稳健趋势综合分(0-100)", "short": "稳健综合分", "group": "rel", "unit": "分", "decimals": 1,
     "desc": "在当前筛选范围内，对中位日涨幅(25%)、距区间高点距离(25%)、超额收益(20%)、跑赢天数占比(15%)、趋势直度(15%)分别取横截面分位后加权合成（0~100分）。分位自适应牛熊，越高代表综合走势越稳健。"},
]
METRIC_KEYS = {m["key"] for m in WINDOW_METRICS}
ALL_METRIC_FIELDS = tuple("m_" + m["key"] for m in WINDOW_METRICS)

# 缓存结构版本：字段升级时递增以自动重算旧缓存
CACHE_VER = 7

_BENCH_CACHE = {"ts": 0.0, "map": {}}
_BENCH_LOCK = threading.Lock()


def get_benchmark():
    """返回 (date->close dict, sorted_dates)，基准为沪深300，带 TTL 缓存。"""
    now = time.time()
    ttl = 15 * 60 if period_returns._is_trading_now() else period_returns.OFF_RET_TTL
    with _BENCH_LOCK:
        if _BENCH_CACHE["map"] and now - _BENCH_CACHE["ts"] < ttl:
            mp = _BENCH_CACHE["map"]
            return mp, sorted(mp.keys())
    mp = dict(_BENCH_CACHE["map"])
    try:
        r = period_returns._HTTP.get(T_KLINE, params={"param": "sh000300,day,,,140,qfq"}, timeout=8)
        if r.status_code == 200:
            node = (r.json().get("data") or {}).get("sh000300") or {}
            arr = node.get("qfqday") or node.get("day") or []
            fresh = {str(x[0])[:10]: float(x[2]) for x in arr if len(x) > 2 and x[2]}
            if fresh:
                mp = fresh
                with _BENCH_LOCK:
                    _BENCH_CACHE.update(ts=now, map=mp)
    except Exception:
        pass
    return mp, sorted(mp.keys())


def _bench_close_on_or_before(b_map, b_dates, d):
    from bisect import bisect_right
    i = bisect_right(b_dates, d) - 1
    return b_map[b_dates[i]] if i >= 0 else None


def _is_etf_code(code):
    c = str(code or "").upper()
    num = c.split(".")[0]
    return (c.endswith(".SH") and num.startswith("5")) or (c.endswith(".SZ") and num.startswith("15"))


# 各窗口阈值随窗口长度平滑放大/缩小，避免 5 日过严或 60 日过松
STOCK_FAST_TH = {5: 20, 10: 35, 15: 45, 30: 60, 60: 90}
ETF_FAST_TH = {5: 10, 10: 18, 15: 24, 30: 30, 60: 45}
STOCK_BRK_RET_TH = {5: 10, 10: 14, 15: 18, 30: 22, 60: 32}
ETF_BRK_RET_TH = {5: 5, 10: 7, 15: 8, 30: 10, 60: 15}
STOCK_STEADY_MIN_RET = {5: 2.0, 10: 2.5, 15: 3.0, 30: 4.0, 60: 6.0}
ETF_STEADY_MIN_RET = {5: 1.5, 10: 2.2, 15: 2.8, 30: 4.0, 60: 6.0}
PULSE_SHARE_TH = {5: 55, 10: 50, 15: 50, 30: 50, 60: 50}


def classify_trend(d, n=5, asset="stock"):
    """根据窗口指标给标的打「上涨性质」标签，返回 (tag_key, label, note)。
    ETF 是一篮子证券，整体波动小于个股，阈值按 asset='etf' 单独校准。
    """
    ret = d.get("ret")
    up = d.get("up_ratio")
    share = d.get("top_day_share")
    rnm = d.get("ret_no_max")
    vs = d.get("vol_surge")
    prev = d.get("prev_60d_ret")
    if ret is None:
        return ("none", "", "")

    etf = asset == "etf"
    n = int(n) if int(n) in WINDOW_DAYS else 30
    pulse_ret_th = 2.5 if etf else 3
    pulse_big_th = 5.0 if etf else 8.0
    pulse_share_th = PULSE_SHARE_TH[n]
    fast_th = (ETF_FAST_TH if etf else STOCK_FAST_TH)[n]
    brk_lo, brk_hi = (-6, 8) if etf else (-10, 12)
    brk_ret_th = (ETF_BRK_RET_TH if etf else STOCK_BRK_RET_TH)[n]
    steady_min_ret = (ETF_STEADY_MIN_RET if etf else STOCK_STEADY_MIN_RET)[n]
    reb_prev_th = -6 if etf else -10

    # 1) 脉冲爆发：涨幅高度集中在单日，或剔单日大阳线后大幅缩水
    pulse_reasons = []
    if share is not None and share >= pulse_share_th and ret > pulse_ret_th:
        pulse_reasons.append(f"最大单日占全部上涨幅度{share:.0f}%")
    if rnm is not None and ret >= pulse_big_th and rnm < ret * 0.4:
        pulse_reasons.append(f"剔最猛一日后仅剩{rnm:+.1f}%")
    if pulse_reasons:
        return ("pulse", "脉冲爆发", "；".join(pulse_reasons) + "，上涨主要依赖单日急拉，持续性待验证")

    # 2) 加速急涨：即便天天红，窗口累计涨幅过大（阈值随窗口长度校准）
    if ret >= fast_th:
        vs_txt = f"、爆量{vs:.1f}倍" if (vs is not None and vs >= 1.5) else ""
        return ("surge", "加速急涨", f"区间累计涨幅已达{ret:+.1f}%{vs_txt}，短期涨速过快属加速段而非慢牛，注意追高风险")

    # 3) 平地起爆：前期60日基本没涨（横盘或阴跌），近期突然大涨且明显爆量或红盘少
    if (prev is not None and brk_lo <= prev <= brk_hi and ret >= brk_ret_th
            and ((vs is not None and vs >= 2.0) or (up is not None and up < 50))):
        vs_txt = f"爆量{vs:.1f}倍，" if vs is not None else ""
        return ("breakout", "平地起爆", f"前60日仅{prev:+.1f}%（前期横盘/平淡），{vs_txt}近期急涨{ret:+.1f}%，属短期突然异动")

    # 4) 稳步趋势：涨得好、红盘多、不靠单日独大、剔单日极值保留度高
    keep_ok = (rnm is not None and ret > 0 and rnm >= ret * 0.6)
    share_ok = (share is not None and share < 35)
    if ret >= steady_min_ret and up is not None and up >= 55 and keep_ok and share_ok:
        prev_th = 3 if etf else 5
        if prev is not None and prev > prev_th:
            return ("steady_trend", "趋势延续上涨", f"前60日已涨{prev:+.1f}%，本窗口{up:.0f}%天数收涨、剔最猛一日后仍{ret_no_max_fmt(rnm)}，涨势延续而非偶发脉冲")
        return ("steady_recent", "近期稳步走强", f"窗口内{up:.0f}%天数收涨、剔最猛一日后仍{ret_no_max_fmt(rnm)}、单日最大占比仅{share:.0f}%，涨势均匀持续")

    # 5) 前期阴跌后的普通反弹
    if ret > 0 and prev is not None and prev < reb_prev_th:
        return ("rebound", "弱势区反弹", f"前60日下跌{prev:+.1f}%，本窗口反弹{ret:+.1f}%，暂属下跌后的修复阶段")

    return ("normal", "", "")


def ret_no_max_fmt(v):
    return f"{v:+.1f}%" if v is not None else "—"


def _one_window(bars, n, asset="stock", bench=None):
    """bars: 按时间升序 [(close, high, low, amount_yi, date_str), ...]，计算末尾 n 个交易日的指标。"""
    if len(bars) < n + 1:
        return {}
    base_close = bars[-1 - n][0]
    win = bars[-n:]           # 最近 n 个交易日
    closes = [b[0] for b in win]
    last_close = closes[-1]
    if base_close <= 0 or last_close <= 0:
        return {}

    # 日收益序列（n 个）
    prev_seq = [b[0] for b in bars[-1 - n:-1]]
    daily_rets = [(c / p - 1) * 100 for c, p in zip(closes, prev_seq) if p and p > 0]
    ret = (last_close / base_close - 1) * 100
    up_days = sum(1 for r in daily_rets if r > 0)
    up_ratio = up_days / len(daily_rets) * 100 if daily_rets else None
    vol = statistics.pstdev(daily_rets) if len(daily_rets) >= 2 else None

    hi = max(b[1] for b in win if b[1])
    lo = min(b[2] for b in win if b[2])
    amp = (hi - lo) / base_close * 100 if hi and lo else None

    # 最大回撤（以期初收盘为起点）
    peak = base_close
    mdd = 0.0
    for c in closes:
        if c > peak:
            peak = c
        if peak > 0:
            dd = (peak - c) / peak * 100
            if dd > mdd:
                mdd = dd

    mvr = (ret / vol) if (vol is not None and vol > 0.01) else None

    # 剔单日最大涨幅后的复利涨幅：剔除 daily_rets 中最大的一天，其余按 (1+r) 连乘
    ret_no_max = None
    top_day_share = None
    if len(daily_rets) >= 2:
        r_max = max(daily_rets)
        comp = 1.0
        skipped = False
        for r in daily_rets:
            if not skipped and r == r_max:
                skipped = True
                continue
            comp *= (1 + r / 100.0)
        ret_no_max = (comp - 1) * 100
        pos_sum = sum(r for r in daily_rets if r > 0)
        if pos_sum > 0:
            top_day_share = r_max / pos_sum * 100

    # 成交额（亿）与放量指标
    cur_amts = [b[3] for b in win if b[3] is not None and b[3] > 0]
    prev_bars = bars[-1 - 2 * n:-1 - n] if len(bars) >= 2 * n + 1 else []
    prev_amts = [b[3] for b in prev_bars if b[3] is not None and b[3] > 0]
    avg_amt = (sum(cur_amts) / len(cur_amts)) if cur_amts else None
    prev_avg = (sum(prev_amts) / len(prev_amts)) if prev_amts else None
    amt_ratio = (avg_amt / prev_avg) if (avg_amt is not None and prev_avg and prev_avg > 0) else None

    # 60日常量基准（窗口之前的最多 60 个交易日，至少需 20 根）
    hist60 = bars[max(0, len(bars) - n - 60):-n]
    vol_surge = None
    prev_60d_ret = None
    if len(hist60) >= 20:
        h_amts = [b[3] for b in hist60 if b[3] is not None and b[3] > 0]
        h_avg = sum(h_amts) / len(h_amts) if h_amts else None
        vol_surge = (avg_amt / h_avg) if (avg_amt is not None and h_avg and h_avg > 0) else None
        h_start_close = hist60[0][0]
        prev_end_close = bars[-1 - n][0]
        if h_start_close and prev_end_close:
            prev_60d_ret = (prev_end_close / h_start_close - 1) * 100

    # ===== 抗极值稳健指标 =====
    med_ret = statistics.median(daily_rets) if daily_rets else None
    mad = None
    rmvr = None
    if med_ret is not None and daily_rets:
        mad = 1.4826 * statistics.median([abs(r - med_ret) for r in daily_rets])
        if mad > (0.08 if asset == "etf" else 0.3):
            rmvr = med_ret / mad
    trim_ret = None
    if len(daily_rets) >= 3:
        rmax_i = daily_rets.index(max(daily_rets))
        rmin_i = daily_rets.index(min(daily_rets))
        comp_t = 1.0
        for idx, r in enumerate(daily_rets):
            if idx != rmax_i and idx != rmin_i:
                comp_t *= (1 + r / 100.0)
        trim_ret = (comp_t - 1) * 100

    # ===== 路径与资金指标（趋势直度用对数收益，严格满足 -100% ~ +100%）=====
    import math
    log_rets = [math.log(1 + r / 100.0) for r in daily_rets if r > -99.99]
    sum_log_abs = sum(abs(x) for x in log_rets)
    eff_ratio = (sum(log_rets) / sum_log_abs * 100) if sum_log_abs > 1e-9 else 0.0
    up_amt_sum = 0.0
    tot_amt_sum = 0.0
    for i in range(min(len(daily_rets), len(win))):
        a = win[i][3]
        if a is not None and a > 0:
            tot_amt_sum += a
            if daily_rets[i] > 0:
                up_amt_sum += a
    up_vol_share = (up_amt_sum / tot_amt_sum * 100) if tot_amt_sum > 0 else None

    max_close_win = max([base_close] + closes)
    dist_high = (last_close / max_close_win - 1) * 100 if max_close_win > 0 else None
    peak_uw = base_close
    uw_days = 0
    for c in closes:
        if c > peak_uw:
            peak_uw = c
        elif c < peak_uw:
            uw_days += 1
    underwater = uw_days / len(closes) * 100 if closes else None

    # ===== 相对强弱（对齐沪深300基准）=====
    excess_ret = None
    win_rate = None
    if bench:
        b_map, b_dates = bench
        base_d = bars[-1 - n][4]
        b0 = _bench_close_on_or_before(b_map, b_dates, base_d)
        b_last = _bench_close_on_or_before(b_map, b_dates, win[-1][4])
        if b0 and b_last and b0 > 0:
            excess_ret = ret - (b_last / b0 - 1) * 100
        pairs = 0
        wins = 0
        for i in range(min(len(daily_rets), len(win))):
            d_cur = win[i][4]
            d_prev = bars[-1 - n + i][4]
            bc_cur = _bench_close_on_or_before(b_map, b_dates, d_cur)
            bc_prev = _bench_close_on_or_before(b_map, b_dates, d_prev)
            if bc_cur and bc_prev and bc_prev > 0:
                br = (bc_cur / bc_prev - 1) * 100
                pairs += 1
                if daily_rets[i] > br:
                    wins += 1
        if pairs:
            win_rate = wins / pairs * 100

    out = {
        "ret": round(ret, 2),
        "up_ratio": round(up_ratio, 1) if up_ratio is not None else None,
        "vol": round(vol, 2) if vol is not None else None,
        "amp": round(amp, 2) if amp is not None else None,
        "mdd": round(mdd, 2),
        "mvr": round(mvr, 2) if mvr is not None else None,
        "amt_ratio": round(amt_ratio, 2) if amt_ratio is not None else None,
        "avg_amt": round(avg_amt, 2) if avg_amt is not None else None,
        "ret_no_max": round(ret_no_max, 2) if ret_no_max is not None else None,
        "top_day_share": round(top_day_share, 1) if top_day_share is not None else None,
        "vol_surge": round(vol_surge, 2) if vol_surge is not None else None,
        "prev_60d_ret": round(prev_60d_ret, 2) if prev_60d_ret is not None else None,
        "med_ret": round(med_ret, 3) if med_ret is not None else None,
        "trim_ret": round(trim_ret, 2) if trim_ret is not None else None,
        "mad": round(mad, 3) if mad is not None else None,
        "rmvr": round(rmvr, 2) if rmvr is not None else None,
        "eff_ratio": round(eff_ratio, 1),
        "up_vol_share": round(up_vol_share, 1) if up_vol_share is not None else None,
        "dist_high": round(dist_high, 2) if dist_high is not None else None,
        "underwater": round(underwater, 1) if underwater is not None else None,
        "excess_ret": round(excess_ret, 2) if excess_ret is not None else None,
        "win_rate": round(win_rate, 1) if win_rate is not None else None,
        "robust_score": None,  # 横截面分位加权，由 cross_enrich 计算
    }
    tag, tag_label, tag_note = classify_trend(out, n, asset)
    out["tag"] = tag
    out["tag_label"] = tag_label
    out["tag_note"] = tag_note
    return out


def _is_fresh_last_date(last_date, max_days=12):
    """最后一根日 K 距今天不能超过 max_days 个自然日，防止退市/长期停牌标的拿旧 K 线冒充近期行情。"""
    if not last_date:
        return False
    try:
        import datetime as _dt
        d = _dt.date.fromisoformat(str(last_date)[:10])
        return 0 <= (_dt.date.today() - d).days <= max_days
    except Exception:
        return False


def _empty_windows():
    return {str(n): {} for n in WINDOW_DAYS}


def _compute_for_code(code, bench=None):
    s = period_returns._sina_key(code)
    if not s:
        return None
    for param in (f"{s},day,,,135,qfq", f"{s},day,,,135,"):
        for _ in range(2 if param.endswith("qfq") else 1):
            try:
                r = period_returns._HTTP.get(T_KLINE, params={"param": param}, timeout=8)
                if r.status_code != 200:
                    continue
                node = (r.json().get("data") or {}).get(s) or {}
                arr = node.get("qfqday") or node.get("day") or []
                if not arr:
                    continue
                last_date = str(arr[-1][0])[:10]
                if not _is_fresh_last_date(last_date):
                    # 已退市或长期停牌：返回空指标并缓存，不再重复拉取
                    return {**_empty_windows(), "last_date": last_date, "stale": True, "v": CACHE_VER}
                bars = []
                for x in arr:
                    if len(x) < 6 or not x[2]:
                        continue
                    c = float(x[2])
                    h = float(x[3]) if x[3] else c
                    lo = float(x[4]) if x[4] else c
                    amt_yi = None
                    if len(x) > 8 and x[8] not in (None, "", "-"):
                        amt_yi = float(x[8]) / 10000.0   # 万元 -> 亿
                    elif len(x) > 5 and x[5]:
                        # 成交量(手) × 100 × 典型价 估算成交额（元）→ 亿
                        amt_yi = float(x[5]) * 100 * (h + lo + c) / 3 / 1e8
                    bars.append((c, h, lo, amt_yi, str(x[0])[:10]))
                if len(bars) >= 6:
                    asset = "etf" if _is_etf_code(code) else "stock"
                    out = {str(n): _one_window(bars, n, asset, bench) for n in WINDOW_DAYS}
                    out.update({"last_date": last_date, "v": CACHE_VER})
                    return out
            except Exception:
                continue
        if not s.startswith("bj"):
            break
    return {**_empty_windows(), "last_date": "", "v": CACHE_VER}


def _load_disk():
    global _DISK_LOADED
    if _DISK_LOADED:
        return
    _DISK_LOADED = True
    try:
        if DISK_FILE.exists():
            data = json.loads(DISK_FILE.read_text())
            now = time.time()
            ttl = period_returns._ttl()
            with _LOCK:
                for k, v in data.items():
                    if v.get("v") == CACHE_VER and now - float(v.get("ts") or 0) < ttl:
                        _T_CACHE[k] = v
    except Exception:
        pass


def _save_disk(force=False):
    try:
        now0 = time.time()
        if not force and now0 - _LAST_SAVE[0] < 15:
            return
        with _LOCK:
            now = time.time()
            payload = {k: v for k, v in _T_CACHE.items() if now - v["ts"] < period_returns.OFF_RET_TTL}
            _LAST_SAVE[0] = now0
        tmp = DISK_FILE.parent / (DISK_FILE.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False))
        tmp.replace(DISK_FILE)
    except Exception:
        pass


def _fetch_missing(need):
    if not _FETCH_LOCK.acquire(blocking=False):
        return False
    try:
        from itertools import repeat
        now = time.time()
        bench = get_benchmark()
        with ThreadPoolExecutor(max_workers=48) as pool:
            for code, res in zip(need, pool.map(_compute_for_code, need, repeat(bench))):
                item = res or _empty_windows()
                item["ts"] = now
                with _LOCK:
                    _T_CACHE[code] = item
                # 顺手回填区间涨幅缓存（5/10/15/30/60），避免重复拉 K 线
                if not _is_etf_code(code):
                    rets = {str(n): (item.get(str(n)) or {}).get("ret") for n in WINDOW_DAYS}
                    if any(v is not None for v in rets.values()):
                        rets.update({"ts": now, "v": period_returns.RET_VER})
                        with period_returns._LOCK:
                            period_returns._STOCK_RET[code] = rets
        _save_disk(force=True)
        return True
    finally:
        _FETCH_LOCK.release()


def get_metrics(codes, sync=False):
    """返回 {thscode: {"5": {...}, "10": {...}, "15": {...}, "30": {...}, "60": {...}, "stale": bool}}。"""
    codes = list(dict.fromkeys(c for c in codes if c))
    _load_disk()
    now = time.time()
    ttl = period_returns._ttl()

    def _pack(it):
        return {**{str(n): it.get(str(n)) or {} for n in WINDOW_DAYS}, "stale": bool(it.get("stale"))}

    out = {}
    need = []
    with _LOCK:
        for c in codes:
            it = _T_CACHE.get(c)
            if it and it.get("v") == CACHE_VER and now - it["ts"] < ttl and "last_date" in it and (it.get("stale") or _is_fresh_last_date(it.get("last_date"))):
                out[c] = _pack(it)
            else:
                need.append(c)
    if need:
        if sync:
            _fetch_missing(need)
            with _LOCK:
                now2 = time.time()
                for c in need:
                    it = _T_CACHE.get(c)
                    if it and it.get("v") == CACHE_VER and now2 - it["ts"] < ttl:
                        out[c] = _pack(it)
        else:
            threading.Thread(target=_fetch_missing, args=(need,), daemon=True).start()
    return out


def warm_window_metrics_loop(get_codes, initial_delay=45):
    """后台定时预热全市场窗口指标（约 10-15 秒/轮）。"""
    def run():
        time.sleep(initial_delay)
        while True:
            try:
                codes = get_codes()
                if codes:
                    _load_disk()
                    now = time.time()
                    ttl = period_returns._ttl()
                    with _LOCK:
                        need = [c for c in codes if not (_T_CACHE.get(c) and _T_CACHE[c].get("v") == CACHE_VER and now - _T_CACHE[c]["ts"] < ttl and "last_date" in _T_CACHE[c] and (_T_CACHE[c].get("stale") or _is_fresh_last_date(_T_CACHE[c].get("last_date"))))]
                    if need:
                        _fetch_missing(need)
            except Exception:
                pass
            time.sleep(20 * 60 if period_returns._is_trading_now() else period_returns.OFF_RET_TTL)

    threading.Thread(target=run, daemon=True).start()


# ===== 横截面稳健加工：分位数、稳健综合分、双窗共振与跨窗口结构 =====

def percentile_ranks(rows, field):
    """返回 {row_index: 0~100 百分位}，越大代表 field 原始值越高。"""
    valid = sorted((r[field], i) for i, r in enumerate(rows) if r.get(field) is not None)
    n = len(valid)
    if not n:
        return {}
    if n == 1:
        return {valid[0][1]: 50.0}
    # 并列值取平均名次，避免同值排序偏差
    out = {}
    idx = 0
    while idx < n:
        j = idx
        while j + 1 < n and valid[j + 1][0] == valid[idx][0]:
            j += 1
        avg_rank = (idx + j) / 2.0
        for k in range(idx, j + 1):
            out[valid[k][1]] = round(avg_rank / (n - 1) * 100, 1)
        idx = j + 1
    return out


ROBUST_WEIGHTS = [
    ("m_med_ret", 0.25),
    ("m_dist_high", 0.25),
    ("m_excess_ret", 0.20),
    ("m_win_rate", 0.15),
    ("m_eff_ratio", 0.15),
]


def fill_robust_scores(rows):
    """在 base_scope（性质过滤前）内计算稳健趋势综合分 m_robust_score。"""
    rank_maps = [(field, w, percentile_ranks(rows, field)) for field, w in ROBUST_WEIGHTS]
    for i, r in enumerate(rows):
        wsum = 0.0
        acc = 0.0
        for field, w, rm in rank_maps:
            if i in rm:
                acc += rm[i] * w
                wsum += w
        r["m_robust_score"] = round(acc / wsum, 1) if wsum > 0 else None


def resonance_of(r_short, r_long):
    if r_short is None or r_long is None:
        return ("none", "")
    if r_short > 0 and r_long > 0:
        return ("res_up", "趋势共振")
    if r_short > 0 and r_long <= 0:
        return ("res_rebound", "超跌反弹")
    if r_short <= 0 and r_long > 0:
        return ("res_pullback", "回调蓄势")
    return ("res_down", "双弱")


def _valid_win_n(n, default):
    try:
        v = int(n)
        return v if v in WINDOW_DAYS else default
    except Exception:
        return default


def attach_resonance(rows, short=5, long=30):
    sn, ln = _valid_win_n(short, 5), _valid_win_n(long, 30)
    for r in rows:
        rk, rl = resonance_of(r.get(f"ret_{sn}d"), r.get(f"ret_{ln}d"))
        r["resonance"] = rk
        r["res_label"] = rl


CW_STAGES = {
    "accel_up": "加速上行",
    "bull_cont": "多头延续",
    "short_reb": "短线反弹",
    "bull_pull": "多头回调",
    "bear": "空头排列",
    "mixed": "震荡分化",
    "insufficient": "数据不足",
}
WIN_SUB = {5: "1周", 10: "2周", 15: "3周", 30: "约1.5月", 60: "约3月"}


def attach_multi_window(rows):
    """附加跨窗口结构字段：上涨窗口数、短长动量加速度、跨窗阶段标签（每行都带）。"""
    for r in rows:
        rets = {n: r.get(f"ret_{n}d") for n in WINDOW_DAYS}
        valid = [v for v in rets.values() if v is not None]
        r["pos_win_n"] = sum(1 for v in valid if v > 0)
        r["valid_win_n"] = len(valid)
        p_short = [math.log1p(rets[n] / 100.0) / n * 100 for n in (5, 10) if rets[n] is not None and rets[n] > -99]
        p_long = [math.log1p(rets[n] / 100.0) / n * 100 for n in (30, 60) if rets[n] is not None and rets[n] > -99]
        accel = (sum(p_short) / len(p_short) - sum(p_long) / len(p_long)) if (p_short and p_long) else None
        r["mom_accel"] = round(accel, 3) if accel is not None else None

        r5, r30, r60 = rets[5], rets[30], rets[60]
        if r5 is None or r30 is None or r60 is None or len(valid) < 3:
            st = "insufficient"
        elif r5 > 0 and r30 > 0 and r60 > 0 and (accel is not None and accel > 0):
            st = "accel_up"
        elif r5 > 0 and r30 > 0 and r60 > 0:
            st = "bull_cont"
        elif r5 > 0 and (r30 < 0 or r60 < 0):
            st = "short_reb"
        elif r5 <= 0 and r30 > 0 and r60 > 0:
            st = "bull_pull"
        elif r5 < 0 and r30 < 0 and r60 < 0:
            st = "bear"
        else:
            st = "mixed"
        r["cw_stage"] = st
        r["cw_stage_label"] = CW_STAGES.get(st, "")


def compute_window_stats(scope):
    """五个窗口在当前筛选范围内的横向统计对比（读取行内临时 _wm，不输出到接口）。"""
    out = []
    for n in WINDOW_DAYS:
        ns = str(n)
        rets, vols, mdds, exs = [], [], [], []
        steady_n = pulse_n = risk_n = 0
        for r in scope:
            w = (r.get("_wm") or {}).get(ns) or {}
            rv = w.get("ret")
            if rv is not None:
                rets.append(rv)
            if w.get("vol") is not None:
                vols.append(w["vol"])
            if w.get("mdd") is not None:
                mdds.append(w["mdd"])
            if w.get("excess_ret") is not None:
                exs.append(w["excess_ret"])
            tg = w.get("tag")
            if tg in ("steady_trend", "steady_recent"):
                steady_n += 1
            if tg == "pulse":
                pulse_n += 1
            if tg in ("pulse", "breakout", "surge"):
                risk_n += 1
        cnt = len(rets)
        up = sum(1 for v in rets if v > 0)
        down = sum(1 for v in rets if v < 0)
        avg = round(sum(rets) / cnt, 2) if cnt else None
        med = round(statistics.median(rets), 2) if cnt else None
        pace = round(math.log1p(med / 100.0) / n * 100, 3) if (med is not None and med > -99) else None
        out.append({
            "window": f"{n}d", "days": n, "label": f"{n}日", "sub": WIN_SUB[n],
            "count": cnt,
            "avg": avg, "median": med, "daily_pace": pace,
            "up": up, "down": down, "flat": cnt - up - down,
            "up_ratio": round(up / cnt * 100, 1) if cnt else None,
            "beat_idx": round(sum(1 for v in exs if v > 0) / len(exs) * 100, 1) if exs else None,
            "vol_med": round(statistics.median(vols), 2) if vols else None,
            "mdd_med": round(statistics.median(mdds), 2) if mdds else None,
            "steady_n": steady_n, "pulse_n": pulse_n, "risk_n": risk_n,
        })
    return out


def compute_cw_summary(base_scope):
    """跨窗口结构分布（在性质/结构过滤前的基础范围统计，供可点击分布卡片使用）。"""
    keys = ("accel_up", "bull_cont", "short_reb", "bull_pull", "bear", "mixed", "insufficient")
    counts = {k: 0 for k in keys}
    accs = []
    for r in base_scope:
        st = r.get("cw_stage") or "insufficient"
        counts[st] = counts.get(st, 0) + 1
        if r.get("mom_accel") is not None:
            accs.append(r["mom_accel"])
    return {
        "counts": counts,
        "all_up_n": sum(1 for r in base_scope if r.get("pos_win_n") == r.get("valid_win_n") and (r.get("valid_win_n") or 0) >= 3 and r.get("pos_win_n", 0) > 0),
        "accel_avg": round(sum(accs) / len(accs), 3) if accs else None,
        "scope_count": len(base_scope),
    }


def fill_compare_values(scope, metric_key):
    """对当前过滤后的 scope 计算每只股票 5 个窗口下指定指标的值 cw_val 与横截面分位 cw_pct。"""
    for r in scope:
        r["cw_val"] = {}
        r["cw_pct"] = {}
    for n in WINDOW_DAYS:
        ns = str(n)
        if metric_key == "robust_score":
            tmp = []
            for r in scope:
                w = (r.get("_wm") or {}).get(ns) or {}
                tmp.append({
                    "m_med_ret": w.get("med_ret"), "m_dist_high": w.get("dist_high"),
                    "m_excess_ret": w.get("excess_ret"), "m_win_rate": w.get("win_rate"),
                    "m_eff_ratio": w.get("eff_ratio"),
                })
            fill_robust_scores(tmp)
            vals = [t.get("m_robust_score") for t in tmp]
        else:
            vals = [((r.get("_wm") or {}).get(ns) or {}).get(metric_key) for r in scope]
        rm = percentile_ranks([{"v": v} for v in vals], "v")
        for i, r in enumerate(scope):
            r["cw_val"][ns] = vals[i]
            r["cw_pct"][ns] = rm.get(i)


def compare_sort_value(r, sk, cmp_view="raw", ref_num=30):
    """跨窗口对比表排序取值：cw_5..cw_60 跟随 raw/pct 口径，其余取行内标量字段。"""
    if isinstance(sk, str) and sk.startswith("cw_") and sk[3:].isdigit() and int(sk[3:]) in WINDOW_DAYS:
        ns = sk[3:]
        src = r.get("cw_pct") if cmp_view == "pct" else r.get("cw_val")
        return (src or {}).get(ns)
    if sk == "ref_ret":
        return r.get(f"ret_{ref_num}d")
    return r.get(sk)


def clean_public(rows):
    """去掉以 _ 开头的内部临时字段（如 _wm、_sv），再输出给接口。"""
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]


def fill_current_percentile(rows, sort_field):
    """当前筛选范围内，当前排序指标的横截面分位 cur_pct（0~100，越高值越大）。"""
    rm = percentile_ranks(rows, sort_field)
    for i, r in enumerate(rows):
        r["cur_pct"] = rm.get(i)
