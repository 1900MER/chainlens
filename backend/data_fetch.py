"""
动态行情抓取模块 - 从新浪财经公开接口拉取实时行情与日K线
支持任意 A 股代码，不依赖写死快照
"""
import json
import re
import ssl
import urllib3
from pathlib import Path

import requests

ssl._create_default_https_context = ssl._create_unverified_context
urllib3.disable_warnings()

SINA_HQ = "https://hq.sinajs.cn/list={}"
SINA_KLINE = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
HEADERS = {"Referer": "https://finance.sina.com.cn", "User-Agent": "Mozilla/5.0"}


def normalize_code(raw):
    """输入 002428 / 002428.SZ / sz002428 等，归一化为 sina key"""
    code = str(raw).strip().lower().replace(" ", "")
    m = re.match(r"^(sz|sh|bj)?(\d{6})(?:\.(sz|sh|bj))?$", code)
    if not m:
        return None
    prefix = m.group(1) or m.group(3)
    num = m.group(2)
    if prefix:
        sina = prefix + num
    else:
        if num.startswith("6"):
            sina = "sh" + num
        elif num.startswith(("0", "3")):
            sina = "sz" + num
        elif num.startswith(("4", "8")):
            sina = "bj" + num
        else:
            sina = "sz" + num
    mkt = sina[:2]
    suffix = {"sh": "SH", "sz": "SZ", "bj": "BJ"}[mkt]
    return {"key": sina, "sina": sina, "code": num + "." + suffix, "num": num}


def fetch_realtime(sina_codes):
    """批量实时行情，返回 {sina_key: quote}"""
    if isinstance(sina_codes, str):
        sina_codes = [sina_codes]
    sina_codes = list(dict.fromkeys(sina_codes))
    if not sina_codes:
        return {}
    out = {}
    # 分批，避免 URL 过长
    for i in range(0, len(sina_codes), 50):
        batch = sina_codes[i:i + 50]
        try:
            r = requests.get(SINA_HQ.format(",".join(batch)), headers=HEADERS, verify=False, timeout=15)
            r.encoding = "gbk"
            for line in r.text.strip().split("\n"):
                m = re.match(r'var hq_str_(\w+)="(.*)";', line.strip())
                if not m:
                    continue
                key, vals = m.group(1), m.group(2).split(",")
                if len(vals) < 32 or not vals[0]:
                    continue
                try:
                    name = vals[0]
                    prev = float(vals[2])
                    price = float(vals[3])
                    q = {
                        "name": name,
                        "open": round(float(vals[1]), 2),
                        "prev_close": round(prev, 2),
                        "price": round(price, 2),
                        "high": round(float(vals[4]), 2),
                        "low": round(float(vals[5]), 2),
                        "volume": int(float(vals[8])),
                        "amount": round(float(vals[9]), 2),
                        "date": vals[30],
                        "time": vals[31],
                    }
                    q["change"] = round((price - prev) / prev * 100, 2) if prev else 0.0
                    out[key] = q
                except (ValueError, IndexError):
                    continue
        except Exception:
            continue
    return out


def fetch_kline(sina, datalen=1000):
    """拉取日K线，返回结构化 dict"""
    try:
        r = requests.get(
            SINA_KLINE,
            params={"symbol": sina, "scale": 240, "ma": "no", "datalen": datalen},
            headers=HEADERS, verify=False, timeout=20,
        )
        data = json.loads(r.text)
        if not isinstance(data, list) or not data:
            return None
        dates = [d["day"][:10] for d in data]
        ohlc = [[round(float(d["open"]), 2), round(float(d["close"]), 2),
                 round(float(d["low"]), 2), round(float(d["high"]), 2)] for d in data]
        volume = [int(float(d["volume"])) for d in data]
        return {"dates": dates, "ohlc": ohlc, "volume": volume}
    except Exception:
        return None


TENCENT_QT = "https://qt.gtimg.cn/q={}"
_SHARES_CACHE = {}  # sina_key -> 流通股本(股)，避免重复请求


def fetch_float_shares(sina_codes):
    """
    从腾讯行情接口获取流通股本（股）。用于换手率计算。
    腾讯 qt 接口字段：[72]=流通股本(股)，[44]=流通市值(亿元)，[3]=现价。
    iFinD 快照里没有的新增股票靠这个兜底，否则换手率无法计算。
    """
    if isinstance(sina_codes, str):
        sina_codes = [sina_codes]
    out = {}
    todo = [c for c in sina_codes if c not in _SHARES_CACHE]
    if todo:
        try:
            r = requests.get(TENCENT_QT.format(",".join(todo)),
                             headers={"User-Agent": "Mozilla/5.0"}, verify=False, timeout=15)
            r.encoding = "gbk"
            for line in r.text.strip().split("\n"):
                if '="' not in line:
                    continue
                # 格式：v_sh600183="1~生益科技~600183~..."
                key = line.split("=")[0].strip()
                if key.startswith("v_"):
                    key = key[2:]
                body = line.split('"')[1] if '"' in line else ""
                f = body.split("~")
                if len(f) < 73 or not f[1]:
                    continue
                shares = None
                # 优先用流通股本字段[72]
                try:
                    v = float(f[72])
                    if v > 0:
                        shares = v
                except (ValueError, IndexError):
                    pass
                # 退而求其次：流通市值(亿) / 现价
                if not shares:
                    try:
                        mktcap = float(f[44]) * 1e8
                        price = float(f[3])
                        if mktcap > 0 and price > 0:
                            shares = mktcap / price
                    except (ValueError, IndexError):
                        pass
                if shares:
                    _SHARES_CACHE[key] = shares
        except Exception:
            pass
    for c in sina_codes:
        if c in _SHARES_CACHE:
            out[c] = _SHARES_CACHE[c]
    return out
