"""
技术指标 / 量价 / 筹码分布计算引擎
所有指标基于日K线(ohlc=[open,close,low,high], volume)计算，纯 Python 无额外依赖。
"""
import math


# ---------- 基础工具 ----------
def sma(vals, n):
    out = []
    for i in range(len(vals)):
        if i < n - 1:
            out.append(None)
        else:
            out.append(round(sum(vals[i - n + 1:i + 1]) / n, 4))
    return out


def ema(vals, n):
    k = 2 / (n + 1)
    out = [vals[0]]
    for i in range(1, len(vals)):
        out.append(vals[i] * k + out[-1] * (1 - k))
    return [round(v, 4) for v in out]


def wilder(vals, n):
    """Wilder 平滑：首值用简单平均，之后 (prev*(n-1)+cur)/n"""
    out = [None] * len(vals)
    if len(vals) < n:
        return out
    seed = sum(vals[:n]) / n
    out[n - 1] = seed
    for i in range(n, len(vals)):
        seed = (seed * (n - 1) + vals[i]) / n
        out[i] = seed
    return [round(v, 4) if v is not None else None for v in out]


def cn_sma(vals, n, m):
    """通达信/同花顺式 SMA(X,N,M) = (M*X + (N-M)*Y')/N"""
    out = [vals[0]]
    for i in range(1, len(vals)):
        out.append((m * vals[i] + (n - m) * out[-1]) / n)
    return [round(v, 4) for v in out]


def rnd(x, d=2):
    return None if x is None else round(x, d)


# ---------- 各指标 ----------
def calc_ma(closes):
    return {f'ma{n}': sma(closes, n) for n in (5, 10, 20, 60)}


def calc_macd(closes):
    e12, e26 = ema(closes, 12), ema(closes, 26)
    dif = [a - b for a, b in zip(e12, e26)]
    dea = ema(dif, 9)
    hist = [(a - b) * 2 for a, b in zip(dif, dea)]
    return {'dif': [rnd(v, 3) for v in dif], 'dea': [rnd(v, 3) for v in dea],
            'macd': [rnd(v, 3) for v in hist]}


def calc_rsi(closes, n=14):
    gains, losses = [0.0], [0.0]
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    ag, al = wilder(gains, n), wilder(losses, n)
    out = []
    for g, l in zip(ag, al):
        if g is None or l is None:
            out.append(None)
        elif l == 0:
            out.append(100.0)
        else:
            out.append(round(100 - 100 / (1 + g / l), 2))
    return out


def calc_kdj(highs, lows, closes, n=9, m1=3, m2=3):
    rsv = []
    for i in range(len(closes)):
        s = max(0, i - n + 1)
        hh, ll = max(highs[s:i + 1]), min(lows[s:i + 1])
        rsv.append(50.0 if hh == ll else (closes[i] - ll) / (hh - ll) * 100)
    k = cn_sma(rsv, m1 * 2 - 1, 1)
    d = cn_sma(k, m2 * 2 - 1, 1)
    j = [3 * a - 2 * b for a, b in zip(k, d)]
    return {'k': [rnd(x) for x in k], 'd': [rnd(x) for x in d], 'j': [rnd(x) for x in j]}


def calc_boll(closes, n=20, k=2):
    mid = sma(closes, n)
    upper, lower = [], []
    for i in range(len(closes)):
        if mid[i] is None:
            upper.append(None); lower.append(None); continue
        sl = closes[i - n + 1:i + 1]
        m = mid[i]
        sd = math.sqrt(sum((x - m) ** 2 for x in sl) / n)
        upper.append(round(m + k * sd, 3))
        lower.append(round(m - k * sd, 3))
    return {'upper': upper, 'mid': mid, 'lower': lower}


def calc_atr(highs, lows, closes, n=14):
    tr = []
    for i in range(len(closes)):
        if i == 0:
            tr.append(highs[i] - lows[i]); continue
        tr.append(max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])))
    return [rnd(v, 3) for v in wilder(tr, n)]


def calc_obv(closes, volumes):
    out = [0.0]
    for i in range(1, len(closes)):
        if closes[i] > closes[i - 1]:
            out.append(out[-1] + volumes[i])
        elif closes[i] < closes[i - 1]:
            out.append(out[-1] - volumes[i])
        else:
            out.append(out[-1])
    return [round(v) for v in out]


def calc_wr(highs, lows, closes, n=10):
    out = []
    for i in range(len(closes)):
        s = max(0, i - n + 1)
        hh, ll = max(highs[s:i + 1]), min(lows[s:i + 1])
        out.append(50.0 if hh == ll else (hh - closes[i]) / (hh - ll) * 100)
    return [rnd(v) for v in out]


def calc_cci(highs, lows, closes, n=14):
    tp = [(h + l + c) / 3 for h, l, c in zip(highs, lows, closes)]
    out = []
    for i in range(len(tp)):
        if i < n - 1:
            out.append(None); continue
        sl = tp[i - n + 1:i + 1]
        m = sum(sl) / n
        mad = sum(abs(x - m) for x in sl) / n
        out.append(0.0 if mad == 0 else round((tp[i] - m) / (0.015 * mad), 2))
    return out


def calc_bias(closes, n=6):
    ma = sma(closes, n)
    return [None if ma[i] is None else round((closes[i] - ma[i]) / ma[i] * 100, 2) for i in range(len(closes))]


def calc_turnover(volumes, float_shares):
    """换手率% = 成交量(股) / 流通股本 * 100；volumes 来自新浪，单位为股"""
    if not float_shares or float_shares <= 0:
        return [None] * len(volumes)
    return [round(v / float_shares * 100, 3) for v in volumes]


def calc_volume_ratio(volumes, n=5):
    """量比：当日成交量 / 前n日平均成交量"""
    out = []
    for i in range(len(volumes)):
        if i < n or sum(volumes[i - n:i]) == 0:
            out.append(None)
        else:
            out.append(round(volumes[i] / (sum(volumes[i - n:i]) / n), 3))
    return out


# ---------- 多指标共振打分 ----------
def resonance(closes, ind, volume, turnover_series, vr_series):
    """每个维度给 -1/0/+1 分，加权成 -100~100 综合分。
    每条解读含三部分：text(看到的现象) + why(为什么会这样) + meaning(这意味着什么)，
    避免只给结论不讲原因。"""
    last = len(closes) - 1
    price = closes[last]
    ma = ind['ma']; macd = ind['macd']; rsi = ind['rsi']; kdj = ind['kdj']
    boll = ind['boll']; obv = ind['obv']; wr = ind['wr']; cci = ind['cci']
    details = []
    score = 0.0

    def add(dim, s, weight, text, why, meaning):
        nonlocal score
        score += s * weight
        details.append({
            'dim': dim, 'score': s, 'weight': weight, 'text': text, 'why': why, 'meaning': meaning,
            'signal': '偏多' if s > 0 else '偏空' if s < 0 else '中性',
        })

    # 1. 均线趋势 (权重 20)
    ma5, ma10, ma20, ma60 = (ma[f'ma{n}'][last] for n in (5, 10, 20, 60))
    if ma5 and ma20 and ma60:
        spread = round((ma5 - ma60) / ma60 * 100, 1)
        if ma5 > ma20 > ma60 and price > ma5:
            add('均线趋势', 1, 20,
                f'MA5({ma5}) > MA20({ma20}) > MA60({ma60})，现价 {price} 站上 MA5',
                f'均线是过去 N 天买入者的平均成本。短期成本高于长期成本 {abs(spread)}%，说明近几个月进场的人成本更高且仍愿意持有，没有被套牢割肉。',
                '这是典型的多头排列：上升趋势中回调通常在 MA20 附近获得支撑，趋势延续概率较高，跌破 MA60 才算趋势真正转坏。')
        elif ma5 < ma20 < ma60 and price < ma5:
            add('均线趋势', -1, 20,
                f'MA5({ma5}) < MA20({ma20}) < MA60({ma60})，现价 {price} 压在 MA5 下方',
                f'短期平均成本比长期低 {abs(spread)}%，意味着近几个月买入的人普遍处于浮亏，套牢盘形成上方抛压。',
                '空头排列：每次反弹到 MA20/MA60 都可能遇到解套卖盘，趋势转强需要先收复 MA60 并站稳。')
        else:
            add('均线趋势', 0, 20,
                f'均线交织（MA5={ma5}, MA20={ma20}, MA60={ma60}），无明确排列',
                '短中长期成本接近，说明近期多空力量均衡，股价在某个区间内反复换手，谁也没占上风。',
                '震荡整理阶段：均线信号失效，此时更适合看区间上下沿突破，而非依赖均线方向做决策。')
    else:
        add('均线趋势', 0, 20, '数据不足，均线信号缺失', '样本天数不够，无法计算长周期均线。', '该维度暂不参与判断。')

    # 2. MACD (权重 15)
    dif, dea, hist = macd['dif'][last], macd['dea'][last], macd['macd'][last]
    prev_hist = macd['macd'][last - 1] if last > 0 else hist
    if dif > dea and hist > 0:
        add('MACD', 1, 15,
            f'DIF({dif}) 在 DEA({dea}) 上方，红柱 {hist}',
            'DIF 是短期均线减长期均线，衡量短期涨幅相对长期的偏离速度；DEA 是 DIF 的平滑值。DIF 上穿 DEA 说明上涨动能在加速而非衰减。',
            '动能占优阶段：趋势有惯性，但注意红柱若开始缩短，是动能见顶的先行信号，比死叉更早。')
    elif dif < dea and hist < 0:
        add('MACD', -1, 15,
            f'DIF({dif}) 在 DEA({dea}) 下方，绿柱 {hist}',
            '短期均线回落快于长期均线，说明下跌动能在累积。DIF 在 DEA 下方代表当前跌势尚未结束。',
            '下跌动能占优：反弹若无量能配合，容易在 DIF 附近受阻，绿柱缩短才是止跌的早期迹象。')
    elif hist > prev_hist:
        add('MACD', 0, 15,
            f'MACD 柱由 {prev_hist} 变为 {hist}，向零轴收敛',
            '柱状体反映动能的变化速度。负值收窄说明下跌速度在放缓，虽然价格可能还在跌，但卖压的边际强度在减弱。',
            '底部改善迹象：属于左侧信号，需等 DIF 真正上穿 DEA 才算确认，过早介入容易接飞刀。')
    else:
        add('MACD', 0, 15,
            f'DIF({dif}) 与 DEA({dea}) 接近，信号中性',
            '快慢线靠拢说明短期与长期趋势差异很小，市场缺乏方向性驱动。',
            '等待方向确认：MACD 在横盘时频繁假交叉，此时信号应忽略，等柱状体明显放大再关注。')

    # 3. RSI (权重 12)
    v = rsi[last]
    if v is not None:
        if v > 70:
            add('RSI动量', -1, 12,
                f'RSI(14) = {v}，进入超买区',
                'RSI 统计近 14 天上涨幅度占总波动的比例。超过 70 意味着近期几乎全是买方在推升价格，涨速远超历史常态。',
                '短期过热：并不必然马上下跌，但此时追高的风险收益比很差，回调概率上升。强趋势中 RSI 可能长期钝化在超买区，这是它最大的陷阱。')
        elif v < 30:
            add('RSI动量', 1, 12,
                f'RSI(14) = {v}，进入超卖区',
                '低于 30 说明近 14 天下跌幅度占绝对主导，卖方力量已被充分释放，继续下跌需要新的利空驱动。',
                '存在反弹机会：超卖只代表跌得多，不代表见底。若无止跌形态配合，可能持续低位钝化。')
        elif v > 55:
            add('RSI动量', 1, 12,
                f'RSI(14) = {v}，位于 50 轴上方',
                'RSI 在 50 上方表示近两周上涨天数与幅度略占优势，多头力量温和占优但未到极端。',
                '健康上涨区间：动能充足且未过热，是相对舒适的持仓状态，跌破 50 则需重新评估。')
        else:
            add('RSI动量', 0, 12,
                f'RSI(14) = {v}，处于 50 下方中性区',
                '买卖力量接近均衡，没有明显的单边动能。',
                '观望信号：RSI 在 40-55 之间来回摆动时发出的信号胜率最低，建议结合趋势指标判断。')
    else:
        add('RSI动量', 0, 12, 'RSI 数据不足', '样本天数不够。', '该维度暂不参与判断。')

    # 4. KDJ (权重 10)
    k, d, j = kdj['k'][last], kdj['d'][last], kdj['j'][last]
    if k > d and k < 80:
        add('KDJ随机', 1, 10,
            f'K({k}) 上穿 D({d})，且 K 未超买',
            'KDJ 衡量收盘价在近 9 天最高最低区间中的相对位置。K 上穿 D 说明价格重心在快速上移，且尚未涨到区间顶部。',
            '短线金叉偏多：KDJ 比 MACD 灵敏但假信号也多，建议只在趋势明确时采用，横盘期容易反复打脸。')
    elif k < d and k > 20:
        add('KDJ随机', -1, 10,
            f'K({k}) 在 D({d}) 下方，且 K 未超卖',
            '价格重心下移且未跌到区间底部，说明下跌仍有空间。',
            '短线死叉偏空：下跌趋势中每次 KDJ 金叉都可能是反弹陷阱，需等 K 站上 50 之上才算转强。')
    elif k > 80:
        add('KDJ随机', -1, 10,
            f'K({k}) > 80，高位钝化',
            '收盘价接近近 9 天最高点，短线涨幅已充分。',
            '警惕短线见顶：但强趋势中 KDJ 会在高位长期钝化，此时反向做空风险极大，只宜减仓不宜反手。')
    elif k < 20:
        add('KDJ随机', 1, 10,
            f'K({k}) < 20，低位超卖',
            '收盘价接近近 9 天最低点，短线跌幅已充分。',
            '超卖反弹概率增加：同样存在低位钝化风险，需配合放量止跌形态确认。')
    else:
        add('KDJ随机', 0, 10,
            f'K({k}) 与 D({d}) 纠缠，短线信号不明',
            '两条线靠拢说明近期价格在区间中部反复，无明确重心移动方向。',
            '短线信号失效：等待 K/D 明显分离并伴随成交量配合再行动。')

    # 5. 布林带位置 (权重 10)
    up, mid, low = boll['upper'][last], boll['mid'][last], boll['lower'][last]
    if up and low and up > low:
        pb = (price - low) / (up - low)
        bandwidth = (up - low) / mid * 100
        pb_r = round(pb, 2); bw_r = round(bandwidth, 1)
        if pb > 0.9:
            add('布林带', 1, 10,
                f'价格贴近上轨（%B={pb_r}），带宽 {bw_r}%',
                '布林带是 20 日均线加减 2 倍标准差，覆盖约 95% 的价格波动。贴近上轨说明价格已处于统计上的极端高位。',
                '强势但需防冲高回落：突破上轨后若成交量跟不上，往往回到带内。上轨本身是动态压力位，斜率向上时压力也在上移。')
        elif pb < 0.1:
            add('布林带', -1, 10,
                f'价格贴近下轨（%B={pb_r}），带宽 {bw_r}%',
                '价格跌到统计极端低位，说明当前跌速远超正常波动范围，属于情绪性抛售。',
                '弱势但有超跌反弹可能：贴近下轨不等于见底，下轨开口向下时代表下跌趋势仍在加速，此时抄底风险高。')
        elif pb > 0.5:
            add('布林带', 1, 10,
                f'价格位于中轨上方（%B={pb_r}），带宽 {bw_r}%',
                '%B 大于 0.5 表示价格高于 20 日均价，处于布林带的强势半区。',
                '运行于强势区：中轨（20日均线）是重要分水岭，回调不破中轨属于正常整理。带宽收窄则提示变盘临近。')
        else:
            add('布林带', -1, 10,
                f'价格位于中轨下方（%B={pb_r}），带宽 {bw_r}%',
                '%B 小于 0.5 表示价格低于 20 日均价，买方力量偏弱。',
                '运行于弱势区：反弹到中轨附近常遇阻力，需放量突破中轨才能确认转强。带宽极度收窄时警惕方向选择。')
    else:
        add('布林带', 0, 10, '布林带数据不足', '样本天数不够。', '该维度暂不参与判断。')

    # 6. OBV 量能 (权重 10)
    if last >= 5:
        obv_chg = obv[last] - obv[last - 5]
        px_chg = price - closes[last - 5]
        if obv_chg > 0 and px_chg > 0:
            add('OBV量能', 1, 10,
                f'近 5 日 OBV 上升 {round(obv_chg)}，价格同步上涨 {round(px_chg, 2)}',
                'OBV 把上涨日成交量记为正、下跌日记为负并累加，反映资金净流向。量价同涨说明上涨有真实资金推动，而非无量虚涨。',
                '量价配合健康：资金持续流入，趋势可靠性高。这种形态下持有比频繁交易更划算。')
        elif obv_chg > 0 and px_chg < 0:
            add('OBV量能', 1, 10,
                f'近 5 日价格下跌 {round(abs(px_chg), 2)}，但 OBV 反而上升 {round(obv_chg)}',
                '价格跌而资金净流入，说明有人在下跌中持续接货——通常是机构或大资金在低位吸筹，散户恐慌卖出时他们买入。',
                '底背离信号：属于主力吸筹迹象，但背离可能持续很久，需等价格止跌确认后再介入。')
        elif obv_chg < 0 and px_chg > 0:
            add('OBV量能', -1, 10,
                f'近 5 日价格上涨 {round(px_chg, 2)}，但 OBV 下降 {round(abs(obv_chg))}',
                '价涨量缩意味着上涨缺乏资金承接，多为存量资金博弈或大资金借拉升出货——买盘跟进不足，涨势虚浮。',
                '顶背离信号：上攻动能存疑，这种上涨往往难以持续，需警惕随时回调。')
        else:
            add('OBV量能', -1, 10,
                f'近 5 日 OBV 与价格同步走弱',
                '资金持续净流出且价格下跌，说明卖方主导且缺乏承接力量。',
                '缺乏承接：下跌趋势中无资金抄底，通常需要更长时间或更低价格才能吸引买盘。')
    else:
        add('OBV量能', 0, 10, 'OBV 数据不足', '样本天数不够。', '该维度暂不参与判断。')

    # 7. CCI / W%R 辅助 (权重 8)
    c = cci[last]; w = wr[last]
    if c is not None and w is not None:
        c_r = round(c); w_r = round(w)
        if c > 100 and w < 20:
            add('超买超卖', -1, 8,
                f'CCI({c_r}) > 100 且 W%R({w_r}) < 20，双重超买',
                'CCI 衡量价格偏离典型均价的程度，W%R 衡量收盘价在区间内的高位程度。两个独立指标同时指向极端高位，信号可靠性高于单一指标。',
                '双重超买：短期涨幅透支，回调概率较高。但注意这两个指标在强趋势中会长期钝化，不宜据此反手做空。')
        elif c < -100 and w > 80:
            add('超买超卖', 1, 8,
                f'CCI({c_r}) < -100 且 W%R({w_r}) > 80，双重超卖',
                '价格同时偏离均价过远且处于区间低位，说明卖压释放较为充分。',
                '双重超卖：反弹概率上升，但同样存在钝化风险，需等价格止跌企稳信号配合。')
        else:
            add('超买超卖', 0, 8,
                f'CCI({c_r})、W%R({w_r}) 均处于常态区间',
                '两个指标都没有触及极端阈值，说明当前涨跌幅度在正常波动范围内。',
                '无极端信号：这一维度不构成方向判断依据，可重点关注其他趋势类指标。')
    else:
        add('超买超卖', 0, 8, 'CCI/W%R 数据不足', '样本天数不够。', '该维度暂不参与判断。')

    # 8. 换手率/量能活跃度 (权重 15)
    t = turnover_series[last] if turnover_series else None
    vr = vr_series[last] if vr_series else None
    if t is not None:
        if t > 10:
            add('换手活跃', 0, 15,
                f'换手率 {t}%（极高）',
                '换手率是当日成交量占流通股本的比例，代表筹码换手的剧烈程度。超过 10% 意味着一天内就有十分之一的流通股易手。',
                '交投异常活跃：高位可能是主力派发（筹码大量转移给散户），低位可能是恐慌割肉或游资抢筹。方向需结合股价位置判断，此时波动风险显著放大。')
        elif t > 5:
            add('换手活跃', 1, 15,
                f'换手率 {t}%（偏高）',
                '明显高于日常水平，说明有增量资金积极参与，筹码在较高价位快速换手。',
                '资金参与积极：若伴随股价上涨，是量能有效放大的健康信号；若股价滞涨则需警惕派发。')
        elif t > 1.5:
            add('换手活跃', 1, 15,
                f'换手率 {t}%（合理活跃）',
                '处于 A 股正常的活跃区间，筹码换手节奏健康，既不冷清也不过度投机。',
                '正常交投状态：趋势延续性较好，此时的技术信号可信度相对较高。')
        elif t < 0.5:
            add('换手活跃', -1, 15,
                f'换手率 {t}%（低迷）',
                '成交极度清淡，说明市场关注度低，缺乏增量资金进场，只有存量资金在小幅博弈。',
                '缺乏资金推动：技术形态容易失真，突破多为假突破。缩量本身不是坏事，但需等待放量确认方向。')
        else:
            add('换手活跃', 0, 15,
                f'换手率 {t}%（正常）',
                '成交温和，筹码换手处于常规水平。',
                '量能温和：无异常信号，可重点参考趋势与动能类指标。')
    elif vr is not None:
        add('量能活跃', 1 if vr > 1.5 else -1 if vr < 0.7 else 0, 15,
            f'量比 {vr}（相对前 5 日均量）',
            '换手率数据缺失，改用量比衡量活跃度。量比大于 1.5 表示明显放量，小于 0.7 表示缩量。',
            ('放量：资金关注度上升，趋势信号可靠性提高。' if vr > 1.5 else
             '缩量：参与意愿下降，突破信号需谨慎对待。' if vr < 0.7 else
             '量能平稳：无明显异常。'))
    else:
        add('换手活跃', 0, 15, '换手率数据不可用', '缺少流通股本数据，无法计算换手率。', '该维度暂不参与判断。')

    total = 100  # 权重合计
    pct = round((score / total) * 100, 1)
    if pct >= 40:
        conclusion, stance = '多指标共振偏多', '偏多'
    elif pct <= -40:
        conclusion, stance = '多指标共振偏空', '偏空'
    elif pct > 10:
        conclusion, stance = '多空交织，略偏多', '中性偏多'
    elif pct < -10:
        conclusion, stance = '多空交织，略偏空', '中性偏空'
    else:
        conclusion, stance = '多指标中性，等待方向', '中性'

    bull = sum(1 for d in details if d['score'] > 0)
    bear = sum(1 for d in details if d['score'] < 0)
    return {'score': pct, 'stance': stance, 'conclusion': conclusion,
            'bull_count': bull, 'bear_count': bear, 'total_dims': len(details),
            'details': details}

# ---------- 量价关系解读 ----------
def volume_price_analysis(closes, volumes, turnover_series, vr_series):
    n = len(closes)
    recent = []
    for i in range(max(1, n - 20), n):
        pchg = (closes[i] / closes[i - 1] - 1) * 100
        vr = vr_series[i] if vr_series and vr_series[i] else None
        t = turnover_series[i] if turnover_series and turnover_series[i] is not None else None
        if pchg > 1 and vr and vr > 1.5:
            rel = '量增价涨'
        elif pchg > 1 and vr and vr < 0.8:
            rel = '缩量上涨'
        elif pchg < -1 and vr and vr > 1.5:
            rel = '放量下跌'
        elif pchg < -1 and vr and vr < 0.8:
            rel = '缩量下跌'
        elif abs(pchg) <= 1 and vr and vr > 1.5:
            rel = '放量滞涨'
        else:
            rel = '量价平稳'
        recent.append({'date': i, 'change': round(pchg, 2), 'volume_ratio': vr,
                       'turnover': t, 'relation': rel})
    counts = {}
    for r in recent:
        counts[r['relation']] = counts.get(r['relation'], 0) + 1
    dominant = max(counts.items(), key=lambda x: x[1]) if counts else ('量价平稳', 0)

    guide = {
        '量增价涨': ('成交放大且价格上涨，说明买方力量真实进场，上涨有资金支撑。',
                     '趋势延续概率较高，回调时通常有承接。'),
        '缩量上涨': ('价格上涨但成交量萎缩，说明买盘跟进不足，上涨主要由少量资金推动。',
                     '可能是抛压轻导致的上涨，也可能是动能衰竭。需警惕后劲不足，一旦放量滞涨往往是转折点。'),
        '放量下跌': ('成交放大且价格下跌，说明卖方在集中出货，恐慌情绪或主力派发。',
                     '短期风险较大，通常需要时间和空间消化抛压，不宜急于抄底。'),
        '缩量下跌': ('价格下跌但成交量萎缩，说明卖方意愿不强，属于阴跌而非恐慌抛售。',
                     '抛压逐渐衰竭，可能是下跌末端，关注是否出现放量止跌的企稳信号。'),
        '放量滞涨': ('成交量明显放大但价格涨不动，说明高位有大量筹码换手，买卖双方分歧剧烈。',
                     '高位常见的主力派发形态——用大成交量把筹码转移给追高者，需警惕见顶。'),
        '量价平稳': ('成交量与价格都没有明显变化，市场缺乏方向性驱动。',
                     '观望情绪浓厚，等待放量突破来确认方向，横盘期频繁交易容易亏损。'),
    }
    dom = dominant[0]
    dom_why, dom_meaning = guide.get(dom, ('', ''))

    # ===== 实战研判：结合价格位置/趋势/量能给出原因与买卖建议 =====
    strategy = _vp_strategy(closes, volumes, turnover_series, vr_series, recent, dom, counts)

    return {'recent': recent, 'counts': counts, 'dominant': dom,
            'interpretation': dom_why,
            'meaning': dom_meaning,
            'guide': {k: {'why': v[0], 'meaning': v[1]} for k, v in guide.items()},
            'tip': '量价关系看的是"资金是否真的在推动价格"：价涨要有量配合才可靠，价跌缩量说明抛压有限。',
            'strategy': strategy}


def _vp_strategy(closes, volumes, turnover_series, vr_series, recent, dominant, counts):
    """
    量价换手实战研判：把量价关系放到"价格所处位置 + 趋势方向 + 换手活跃度"的实际情境里，
    给出形态判断、可能原因（多条假设）与可执行的买卖建议（动作/仓位/买点/止损/止盈）。
    """
    n = len(closes)
    price = closes[-1] if n else None
    if n < 20 or price is None:
        return None

    # ---- 1. 价格位置：现价在近 60 日区间的分位 ----
    win = closes[-60:] if n >= 60 else closes
    hi, lo = max(win), min(win)
    pos = (price - lo) / (hi - lo) * 100 if hi > lo else 50
    if pos >= 75:
        position = '高位'
    elif pos <= 30:
        position = '低位'
    else:
        position = '中位'

    # ---- 2. 趋势方向：现价 vs MA20 斜率 ----
    ma20_now = sum(closes[-20:]) / 20
    ma20_prev = sum(closes[-25:-5]) / 20 if n >= 25 else ma20_now
    ma5 = sum(closes[-5:]) / 5
    if ma20_now > ma20_prev and price >= ma5:
        trend = '上升趋势'
    elif ma20_now < ma20_prev and price < ma5:
        trend = '下降趋势'
    else:
        trend = '震荡整理'

    # ---- 3. 量能：最近换手率均值 vs 前期 ----
    turns = [t for t in (turnover_series[-20:] if turnover_series else []) if t is not None]
    cur_t = turns[-1] if turns else None
    recent_t = sum(turns[-5:]) / len(turns[-5:]) if len(turns) >= 5 else (sum(turns) / len(turns) if turns else None)
    prior_t = sum(turns[-15:-5]) / len(turns[-15:-5]) if len(turns) >= 15 else recent_t
    if recent_t and prior_t and prior_t > 0:
        tr = recent_t / prior_t
        vol_state = '持续放量' if tr > 1.5 else '温和放量' if tr > 1.15 else '明显缩量' if tr < 0.7 else '量能平稳'
    else:
        tr, vol_state = 1.0, '参考不足'

    # ---- 4. 近20日涨跌 ----
    chg20 = (price / closes[-21] - 1) * 100 if n >= 21 else (price / closes[0] - 1) * 100

    # ---- 5. 形态判断：量价关系 × 位置 ----
    shape_map = {
        ('量增价涨', '高位'): '高位放量上攻', ('量增价涨', '中位'): '趋势中放量上攻', ('量增价涨', '低位'): '低位放量启动',
        ('缩量上涨', '高位'): '高位缩量虚涨', ('缩量上涨', '中位'): '缩量推升', ('缩量上涨', '低位'): '低位缩量反弹',
        ('放量下跌', '高位'): '高位放量杀跌', ('放量下跌', '中位'): '放量破位', ('放量下跌', '低位'): '低位放量恐慌',
        ('缩量下跌', '高位'): '高位缩量回调', ('缩量下跌', '中位'): '缩量回踩', ('缩量下跌', '低位'): '低位缩量磨底',
        ('放量滞涨', '高位'): '高位放量滞涨', ('放量滞涨', '中位'): '放量滞涨', ('放量滞涨', '低位'): '低位放量滞涨',
        ('量价平稳', '高位'): '高位缩量整理', ('量价平稳', '中位'): '区间震荡', ('量价平稳', '低位'): '低位缩量整理',
    }
    shape = shape_map.get((dominant, position), dominant + '·' + position)

    # 主导关系占比（置信度）
    dom_share = round(counts.get(dominant, 0) / len(recent) * 100) if recent else 0

    # ---- 6. 现状解析 ----
    t_str = f"{cur_t}%" if cur_t is not None else "—"
    vr_last = vr_series[-1] if vr_series and vr_series[-1] else None
    situation = (f"现价 {round(price, 2)} 处于近 60 日{position}（区间分位 {round(pos)}%，"
                 f"区间 {round(lo, 2)}~{round(hi, 2)}），近 20 日累计 {chg20:+.1f}%，趋势为{trend}；"
                 f"近 20 日以「{dominant}」为主（占 {dom_share}%），当日换手 {t_str}，量能{vol_state}"
                 + (f"、量比 {vr_last}" if vr_last else "") + f"。综合看是「{shape}」形态。")

    # ---- 7. 可能原因（多条假设，带解释） ----
    causes = _vp_causes(dominant, position, trend, vol_state, pos)

    # ---- 8. 买卖建议 ----
    advice = _vp_advice(dominant, position, trend, vol_state, price, lo, hi, ma5, ma20_now)

    return {
        'shape': shape,
        'position': position,
        'position_pct': round(pos),
        'range60': [round(lo, 2), round(hi, 2)],
        'trend': trend,
        'chg20': round(chg20, 2),
        'turnover_now': cur_t,
        'turnover_state': vol_state,
        'dominant_share': dom_share,
        'situation': situation,
        'causes': causes,
        'advice': advice,
        'risk_note': '量价研判基于历史价量统计的概率性推断，主力行为无法直接观测；行情受消息面、大盘系统性风险影响，'
                     '任何买点都需设止损、控制仓位。本内容仅供参考，不构成投资建议。',
    }


def _vp_causes(dominant, position, trend, vol_state, pos):
    """给出 2-3 条可能原因，每条含假设与解释，承认多解性。"""
    c = []
    if dominant == '量增价涨':
        c.append({'title': '增量资金进场', 'text': '成交量放大同时价格上涨，通常意味着有真实的买盘在推动，而非存量资金的虚涨——这是量价配合最健康的形态。'})
        if position == '低位':
            c.append({'title': '主力吸筹 / 底部启动', 'text': '在低位放量，可能是主力借低位收集筹码后开始拉升，也可能是超跌后的资金抢反弹；区别在于后续能否持续放量站稳。'})
        elif position == '高位':
            c.append({'title': '加速赶顶或真突破', 'text': '高位放量上攻有两种可能：一是有效突破打开新空间，二是主力拉高出货的最后一冲。关键看突破后能否放量守住，还是冲高即回落。'})
        else:
            c.append({'title': '趋势中继', 'text': '上涨途中的放量，多为场外资金认可趋势而入场，属于健康换手；只要回调不破位，趋势延续概率较高。'})
    elif dominant == '缩量上涨':
        c.append({'title': '抛压轻 / 锁筹良好', 'text': '上涨却没有放量，一种解释是持股者惜售、抛压很轻，少量买盘就能推高——这常见于筹码锁定良好的强势股。'})
        c.append({'title': '动能衰竭', 'text': '另一种解释是追高意愿不足、买盘跟进有限。同样的缩量上涨，在低位偏前者、在高位偏后者，需要结合位置分辨。'})
    elif dominant == '放量下跌':
        c.append({'title': '集中抛售', 'text': '放量下跌说明卖方在集中出货，可能是获利盘兑现、止损盘涌出，或主力主动派发。'})
        if position == '低位':
            c.append({'title': '恐慌最后一跌', 'text': '在低位出现，可能是恐慌盘集中释放的"最后一跌"，也可能是破位下跌的起点；需等放量止跌阳线才能确认哪一种是真相。'})
        else:
            c.append({'title': '主力派发 / 破位', 'text': '在高位/中位出现，主力借人气派发的概率上升，往往伴随跌破关键支撑，短期风险较大。'})
    elif dominant == '缩量下跌':
        c.append({'title': '阴跌 / 无人接盘', 'text': '下跌但成交萎缩，说明卖方意愿不强，主要是买盘清淡导致的自然回落，而非集中砸盘。'})
        c.append({'title': '抛压衰竭', 'text': '若出现在下跌末端，缩量意味着愿意卖的人已经减少，可能是筑底的先行信号，但需放量阳线确认。'})
    elif dominant == '放量滞涨':
        c.append({'title': '分歧剧烈 / 筹码换手', 'text': '成交量很大但价格涨不动，说明在这个价位买卖双方分歧极大，大量筹码正在易手。'})
        c.append({'title': '主力派发嫌疑', 'text': '若在高位，常见解释是主力用大成交量把筹码转移给追高者，属于见顶警示信号；需警惕随后缩量下跌确认。'})
    else:  # 量价平稳
        c.append({'title': '多空平衡', 'text': '量价都没有明显变化，说明市场观望情绪浓，多空暂时平衡，缺乏方向性驱动。'})
        c.append({'title': '等待催化', 'text': '这种状态往往是变盘前的蓄势，需要放量突破区间上下沿才能给出方向，横盘中频繁交易容易亏损。'})
    return c[:3]


def _vp_advice(dominant, position, trend, vol_state, price, lo, hi, ma5, ma20):
    """生成可执行的买卖建议：动作、仓位、买/卖条件、止损、止盈。"""
    sup = round(max(lo, ma20), 2)
    res = round(hi, 2)
    hit = round((price + hi) / 2, 2)

    # (动作, 语气, 仓位, 买/卖条件, 止损, 止盈/目标)
    A = {
        ('量增价涨', '低位'): ('关注 / 轻仓试探', 'buy', '试探 2-3 成',
            f'放量站稳 {round(ma5, 2)} 上方、且次日量能不萎缩时分批轻仓介入，突破 {res} 再加仓',
            f'跌破区间下沿 {round(lo, 2)} 或买入后回落 5% 止损',
            f'第一目标 {round((price + hi) / 2, 2)}，突破看前高 {res}'),
        ('量增价涨', '中位'): ('持有 / 回踩加仓', 'buy', '持仓 5-6 成',
            f'趋势健康，回踩 {round(ma5, 2)}~{round(ma20, 2)} 不破可加仓；放量突破 {res} 追一手',
            f'有效跌破 MA20（{round(ma20, 2)}）止损',
            f'看前高 {res}，强势可持有让利润奔跑'),
        ('量增价涨', '高位'): ('谨慎持有 / 不追高', 'warn', '控制在 3 成以内',
            f'已高位放量，不宜追涨；持有者设移动止盈，冲高不放量则减仓',
            f'跌破 {round(ma5, 2)} 或高位放量滞涨即减仓',
            f'冲高至 {round(hi * 1.05, 2)} 附近分批止盈'),
        ('缩量上涨', '低位'): ('观望为主', 'neutral', '0-2 成',
            f'低位反弹但无量，持续性存疑；等放量站稳 {round(ma5, 2)} 再介入',
            f'介入后跌破 {round(lo, 2)} 止损',
            f'反弹至 {round((price + hi) / 2, 2)} 先减'),
        ('缩量上涨', '中位'): ('持有观察', 'neutral', '3-4 成',
            '锁筹良好可继续持有，但缩量推升一旦转为放量滞涨需减仓',
            f'跌破 {round(ma20, 2)} 止损',
            f'看 {res}，量能不济则逢高减'),
        ('缩量上涨', '高位'): ('逐步止盈', 'warn', '降至 2 成以下',
            '高位缩量虚涨、量价背离，逢高分批减仓落袋',
            f'跌破 {round(ma5, 2)} 清仓',
            f'现价附近即可分批止盈，不恋战'),
        ('放量下跌', '低位'): ('观望 / 等企稳', 'warn', '0-2 成',
            f'低位恐慌杀跌，不接飞刀；等放量止跌阳线、收复 {round(ma5, 2)} 再考虑',
            f'若介入后跌破 {round(lo, 2)} 坚决止损',
            f'反弹至 {round(ma20, 2)} 附近减仓'),
        ('放量下跌', '中位'): ('减仓避险', 'sell', '降至 2 成以下',
            '放量破位、卖压主导，先减仓离场观望，不逆势抄底',
            f'反抽 {round(ma5, 2)} 未能站稳则清仓',
            '空仓等待缩量企稳信号'),
        ('放量下跌', '高位'): ('减仓 / 清仓', 'sell', '0-2 成',
            '高位放量杀跌，派发嫌疑大，果断降低仓位保住利润',
            '反弹即减，跌破前低清仓',
            '空仓观望，等趋势重估'),
        ('缩量下跌', '低位'): ('关注 / 等信号', 'neutral', '0-2 成',
            f'缩量磨底、抛压衰竭，等放量阳线确认后再介入',
            f'介入后跌破 {round(lo, 2)} 止损',
            f'反弹至 {round(ma20, 2)} 第一目标'),
        ('缩量下跌', '中位'): ('持有观察', 'neutral', '3-4 成',
            '缩量回踩多属正常调整，只要不破位可继续持有',
            f'有效跌破 {round(ma20, 2)} 减仓',
            f'重回 {round(ma5, 2)} 上方加回'),
        ('缩量下跌', '高位'): ('减仓落袋', 'warn', '2-3 成',
            '高位缩量回调，获利盘可能持续兑现，逢高减仓',
            f'跌破 {round(ma5, 2)} 清仓',
            '反弹至前高附近减仓'),
        ('放量滞涨', '低位'): ('观望', 'neutral', '0-2 成',
            '低位放量滞涨说明抛压仍重，等方向明朗',
            f'跌破 {round(lo, 2)} 止损',
            f'放量突破 {round(hi, 2)} 再跟'),
        ('放量滞涨', '中位'): ('减仓 / 谨慎', 'warn', '2-3 成',
            '放量却涨不动，分歧加大，先减仓观察能否消化',
            f'跌破 {round(ma20, 2)} 减仓',
            f'放量突破 {res} 再接回'),
        ('放量滞涨', '高位'): ('减仓 / 清仓', 'sell', '0-2 成',
            '高位放量滞涨是典型派发形态，逢高果断减仓',
            '跌破当日低点即清仓',
            '不恋战，落袋为安'),
        ('量价平稳', '低位'): ('观望 / 潜伏', 'neutral', '0-2 成',
            '低位缩量整理，可小仓位潜伏等放量启动',
            f'跌破 {round(lo, 2)} 止损',
            f'放量突破 {res} 加仓'),
        ('量价平稳', '中位'): ('观望', 'neutral', '2-3 成',
            '区间震荡，高抛低吸或空仓等待方向',
            f'跌破区间下沿 {round(lo, 2)} 止损',
            f'上沿 {res} 附近减、下沿接'),
        ('量价平稳', '高位'): ('谨慎 / 减仓', 'warn', '2 成以下',
            '高位缩量整理，警惕久盘必跌，控制仓位',
            f'跌破 {round(ma5, 2)} 减仓',
            '逢高逐步落袋'),
    }
    action, tone, pos_size, entry, stop, target = A.get(
        (dominant, position),
        ('观望', 'neutral', '2-3 成', '信号不足，等待量价给出明确方向', f'跌破 {round(lo, 2)} 止损', f'看 {res}'))
    return {
        'action': action, 'tone': tone, 'position_size': pos_size,
        'entry': entry, 'stop_loss': stop, 'take_profit': target,
        'support': sup, 'resistance': res,
    }


# ---------- 筹码分布（三角形分布 + 换手衰减模型） ----------
def _gaussian_smooth(vals, sigma=1.6):
    """对筹码数组做高斯平滑，让细档位峰形连贯、不再锯齿状。"""
    n = len(vals)
    radius = int(math.ceil(sigma * 2.5))
    kernel = [math.exp(-0.5 * (d / sigma) ** 2) for d in range(-radius, radius + 1)]
    ks = sum(kernel)
    kernel = [k / ks for k in kernel]
    out = []
    for i in range(n):
        s = 0.0
        for j, k in enumerate(kernel):
            idx = i + j - radius
            if idx < 0:
                idx = 0
            elif idx >= n:
                idx = n - 1
            s += vals[idx] * k
        out.append(s)
    return out


def chip_distribution(ohlc, volumes, turnover_series, price, bins=100,
                      smooth=True, lo=None, hi=None):
    """
    经典筹码分布近似（细档位版）：
    1) 每个交易日，历史筹码按当日换手率衰减（换手=筹码交换）
    2) 当日成交量在 [low, high] 区间按三角分布(峰值在均价)沉积为新筹码
    3) 累加、高斯平滑、归一化得到当前筹码峰
    lo/hi 可选：传入固定价格轴，便于与历史快照对比叠加。
    """
    if not ohlc or len(ohlc) < 20:
        return None
    lows = [o[2] for o in ohlc]; highs = [o[3] for o in ohlc]
    axis_lo = lo if lo is not None else min(lows)
    axis_hi = hi if hi is not None else max(highs)
    if axis_hi <= axis_lo:
        return None
    width = (axis_hi - axis_lo) / bins
    centers = [axis_lo + (i + 0.5) * width for i in range(bins)]
    chips = [0.0] * bins

    for i in range(len(ohlc)):
        t = turnover_series[i] if turnover_series and i < len(turnover_series) and turnover_series[i] is not None else None
        if t is not None:
            decay = max(0.0, min(1.0, t / 100 * 1.0))
        else:
            seg = volumes[max(0, i - 20):i + 1]
            avgv = sum(seg) / len(seg) if seg else 0
            decay = max(0.0, min(1.0, volumes[i] / avgv * 0.05)) if avgv else 0.0
        if decay > 0:
            for b in range(bins):
                chips[b] *= (1 - decay)
        o, c, l, h = ohlc[i]
        avg = (h + l + c) / 3
        weights = []
        for b, pc in enumerate(centers):
            if pc < l or pc > h:
                weights.append(0.0); continue
            if pc <= avg:
                w = (pc - l) / (avg - l) if avg > l else 1.0
            else:
                w = (h - pc) / (h - avg) if h > avg else 1.0
            weights.append(max(w, 0.01))
        day_total = sum(weights)
        if day_total > 0:
            vol_w = volumes[i] if volumes[i] else 1
            for b, w in enumerate(weights):
                chips[b] += vol_w * w / day_total

    total = sum(chips)
    if total <= 0:
        return None
    if smooth:
        chips = _gaussian_smooth(chips, sigma=max(1.2, bins / 55.0))
        total = sum(chips)
    pcts = [round(x / total * 100, 3) for x in chips]

    poc_idx = max(range(bins), key=lambda b: chips[b])
    poc = round(centers[poc_idx], 2)
    profit_ratio = round(sum(chips[b] for b, pc in enumerate(centers) if pc <= price) / total * 100, 1)
    avg_cost = round(sum(centers[b] * chips[b] for b in range(bins)) / total, 2)

    def concentration(pct):
        target = total * pct / 100
        l_i = r_i = poc_idx
        acc = chips[poc_idx]
        while acc < target and (l_i > 0 or r_i < bins - 1):
            lv = chips[l_i - 1] if l_i > 0 else -1
            rv = chips[r_i + 1] if r_i < bins - 1 else -1
            if rv >= lv:
                r_i += 1; acc += chips[r_i]
            else:
                l_i -= 1; acc += chips[l_i]
        return centers[l_i], centers[r_i]

    c90l, c90h = concentration(90)
    c70l, c70h = concentration(70)
    conc90 = round((c90h - c90l) / (c90h + c90l) * 100, 2) if c90h + c90l else 0
    conc70 = round((c70h - c70l) / (c70h + c70l) * 100, 2) if c70h + c70l else 0

    # ---- 现状三段式解读：现象 / 原因 / 含义 ----
    trapped = round(100 - profit_ratio, 1)
    if price > c90h:
        pos_name = '全线获利'
        pos_ph = f'现价 {price} 高于 90% 筹码上沿 {round(c90h, 2)}，获利盘 {profit_ratio}%'
        pos_why = '绝大部分持仓者的成本都低于现价，上方没有解套抛压，说明这是一轮上涨后的普遍浮盈状态。'
        pos_mean = '趋势强但脆弱点在于获利盘随时可能兑现：一旦放量滞涨或跌破密集区上沿，获利回吐会形成连锁抛压。'
    elif price > poc:
        pos_name = '多数获利'
        pos_ph = f'现价 {price} 站在 POC {poc} 上方，获利盘 {profit_ratio}%，套牢盘 {trapped}%'
        pos_why = f'POC 是成交最密集的成本中枢，价格站上它意味着多数人处于浮盈；均价 {avg_cost} 元也低于现价。'
        pos_mean = '结构偏强：回调到 POC 附近通常会有承接。但若获利盘过高（>75%）而量能跟不上，要防范冲高回落。'
    elif price > c90l:
        pos_name = '密集区争夺'
        pos_ph = f'现价 {price} 落在 90% 成本区 {round(c90l, 2)}~{round(c90h, 2)} 内，POC 为 {poc}'
        pos_why = '现价正处在筹码堆积的核心地带，这里买入的人成本与现价接近，决策最容易反复。'
        pos_mean = '典型的多空拉锯：POC 是短线分水岭，站稳其上偏多，跌破则套牢盘扩大、抛压加重，方向选择往往伴随放量。'
    else:
        pos_name = '深度套牢'
        pos_ph = f'现价 {price} 低于 90% 筹码下沿 {round(c90l, 2)}，套牢盘 {trapped}%'
        pos_why = '绝大多数人的持仓成本高于现价，任何反弹到成本区都会遇到解套盘的卖出意愿。'
        pos_mean = '上方压力沉重：需要先经过长时间横盘或放量换手把套牢筹码消化掉，趋势才可能真正反转。'

    if conc70 < 10:
        shape_name = '单峰高度集中'
        shape_ph = f'70% 筹码集中在 {round(c70l, 2)}~{round(c70h, 2)}（集中度 {conc70}）'
        shape_why = '成本高度趋同，说明长期在同一价位反复换手，分歧很小、持仓稳定。'
        shape_mean = '控盘度高：这种结构一旦向上突破，因为上方几乎没有套牢盘，容易走出流畅行情；反之破位下跌也缺乏承接。'
    elif conc70 < 20:
        shape_name = '筹码较集中'
        shape_ph = f'70% 筹码集中在 {round(c70l, 2)}~{round(c70h, 2)}（集中度 {conc70}）'
        shape_why = '成本区间相对清晰，主力与散户的成本差不大，属于较健康的换手结构。'
        shape_mean = '方向依赖催化：集中区内运行平稳，突破需要成交量配合，否则容易维持震荡。'
    else:
        shape_name = '多峰分散'
        shape_ph = f'70% 筹码跨度 {round(c70l, 2)}~{round(c70h, 2)}（集中度 {conc70}），存在多个密集峰'
        shape_why = '不同价位各有一批套牢或获利盘，说明历史上多次大幅换手、参与者成本分化。'
        shape_mean = '分歧大、稳定性弱：每个密集峰都是潜在阻力/支撑，趋势容易被打散，追涨杀跌风险高。'

    status = [
        {'tag': '现象', 'title': pos_name, 'text': pos_ph},
        {'tag': '原因', 'title': '为什么这样', 'text': pos_why},
        {'tag': '含义', 'title': '意味着什么', 'text': pos_mean},
        {'tag': '现象', 'title': shape_name, 'text': shape_ph},
        {'tag': '原因', 'title': '为什么这样', 'text': shape_why},
        {'tag': '含义', 'title': '意味着什么', 'text': shape_mean},
    ]

    return {
        'price_bins': [round(x, 2) for x in centers],
        'chip_pct': pcts,
        'poc': poc,
        'avg_cost': avg_cost,
        'profit_ratio': profit_ratio,
        'trapped_ratio': trapped,
        'concentration90': conc90, 'concentration70': conc70,
        'range90': [round(c90l, 2), round(c90h, 2)],
        'range70': [round(c70l, 2), round(c70h, 2)],
        'axis': [round(axis_lo, 2), round(axis_hi, 2)],
        'position_text': pos_ph,
        'shape_text': shape_ph,
        'status': status,
        'interpretation': f'获利比例 {profit_ratio}%，平均成本 {avg_cost} 元。{pos_ph}；{shape_ph}。',
        'note': '筹码分布为基于日K与换手率的模型估算（三角分布+换手衰减），非交易所真实持仓数据，仅供分析参考。',
    }


def chip_evolution(ohlc, volumes, turnover_series, price, dates=None, window=20, bins=100):
    """
    近一月筹码演化 + 主力筹码推断：
    对比当前与 window 个交易日前的筹码分布，观察 POC/获利盘/集中度迁移，
    并据此推断主力成本区、控盘度与当前行为（吸筹/拉升/派发/洗盘/观望）。
    """
    if not ohlc or len(ohlc) < window + 30:
        return None
    lows = [o[2] for o in ohlc]; highs = [o[3] for o in ohlc]
    axis_lo, axis_hi = min(lows), max(highs)
    start = len(ohlc) - window - 1  # window 个交易日前的位置
    # 当前快照与历史快照共用同一价格轴，便于叠加
    now = chip_distribution(ohlc, volumes, turnover_series, price, bins=bins,
                            lo=axis_lo, hi=axis_hi)
    prev_price = ohlc[start][1]
    prev = chip_distribution(ohlc[:start + 1], volumes[:start + 1],
                             (turnover_series[:start + 1] if turnover_series else None),
                             prev_price, bins=bins, lo=axis_lo, hi=axis_hi)
    if not now or not prev:
        return None

    poc_shift = round(now['poc'] - prev['poc'], 2)
    poc_shift_pct = round(poc_shift / price * 100, 2) if price else 0.0
    profit_shift = round(now['profit_ratio'] - prev['profit_ratio'], 1)
    conc_shift = round(now['concentration70'] - prev['concentration70'], 2)
    price_shift = round((price / prev_price - 1) * 100, 2) if prev_price else 0.0

    # 主力成本区：以当前 POC 为中心的 70% 成本区间
    cost_low, cost_high = now['range70']
    c70 = now['concentration70']

    # 控盘度
    if c70 < 10:
        control, control_why = '高', f'70%筹码集中度仅 {c70}，成本高度趋同，浮筹少'
    elif c70 < 18:
        control, control_why = '中', f'70%筹码集中度 {c70}，成本较集中但仍有一定分歧'
    else:
        control, control_why = '低', f'70%筹码集中度高达 {c70}，成本分散、浮筹多'

    # 行为推断（结合 POC 迁移 / 获利盘变化 / 集中度变化 / 价格位置）
    above_poc = price > now['poc'] * 1.005
    if now['profit_ratio'] > 75 and above_poc and conc_shift > 0.5:
        behavior = '高位派发风险'
        beh_tag = 'risk'
        ph = f'近{window}日获利盘升至 {now["profit_ratio"]}%（+{profit_shift}），集中度由 {prev["concentration70"]} 走阔至 {c70}'
        why = ('大量低位筹码在高位获利了结，成本从集中变得分散，是典型的筹码从主力/早盘者向追高者转移的迹象。')
        mean = '需警惕见顶：若同时出现放量滞涨或跌破 POC，派发概率大增，应降低仓位而非追高。'
    elif conc_shift < -1.0 and abs(poc_shift_pct) < 2.0:
        behavior = '低位吸筹 / 控盘提升'
        beh_tag = 'bull'
        ph = f'近{window}日集中度由 {prev["concentration70"]} 收敛至 {c70}（收紧 {abs(conc_shift)}），POC 仅移动 {poc_shift} 元'
        why = ('筹码在相对窄的价格带内继续沉淀、获利盘变化不大，说明有人在持续收集并锁定筹码，而不是拉高出货。')
        mean = '偏积极：成本区趋于统一、浮筹减少，一旦放量突破密集区，上行阻力较小；关注 POC 是否被有效站稳。'
    elif poc_shift_pct > 1.5 and above_poc:
        behavior = '成本上移 / 拉升'
        beh_tag = 'bull'
        ph = f'近{window}日 POC 由 {prev["poc"]} 上移至 {now["poc"]}（+{poc_shift_pct}%），现价站上 POC'
        why = ('成交密集区随价格整体上移，说明近一个月的换手主要发生在更高的价位，老筹码被新高位筹码置换。')
        mean = '趋势延续信号：上升通道内属健康换手；但 POC 快速上移也意味着追高风险积累，回踩新 POC 不破才算确认。'
    elif price < now['poc'] and now['profit_ratio'] < 45:
        behavior = '洗盘 / 套牢消化'
        beh_tag = 'neutral'
        ph = f'近{window}日价格 {price_shift}% 位于 POC {now["poc"]} 下方，获利盘仅 {now["profit_ratio"]}%'
        why = ('价格回落使多数筹码转为浮亏，但集中度未明显走阔，说明持有者并未大规模割肉。')
        mean = '可能是上涨途中的洗盘：若缩量回踩 POC 后企稳，反而是低吸机会；有效跌破则需减仓等待。'
    else:
        behavior = '震荡换手 / 方向未明'
        beh_tag = 'neutral'
        ph = f'近{window}日 POC 移动 {poc_shift} 元、获利盘 {prev["profit_ratio"]}%→{now["profit_ratio"]}%，集中度变化 {conc_shift}'
        why = '主力痕迹不明显，筹码在现价附近温和换手，多空力量相对均衡。'
        mean = '缺乏明确信号：等待集中度明显收敛或 POC 方向性移动后再做判断，避免在震荡中被反复止损。'

    main_force = {
        'cost_zone': [round(cost_low, 2), round(cost_high, 2)],
        'cost_center': now['poc'],
        'cost_why': f'主力成本区取当前 70% 筹码密集带 {round(cost_low, 2)}~{round(cost_high, 2)}，中枢即 POC {now["poc"]}；现价与中枢偏离 {round((price / now["poc"] - 1) * 100, 1)}%。',
        'control': control,
        'control_why': control_why,
        'behavior': behavior,
        'behavior_tag': beh_tag,
        'phenomenon': ph,
        'why': why,
        'meaning': mean,
    }

    narrative = [
        {'tag': '现象', 'text': f'近 {window} 个交易日（约一个月）：价格 {price_shift}%，POC {prev["poc"]}→{now["poc"]}，获利盘 {prev["profit_ratio"]}%→{now["profit_ratio"]}%，集中度 {prev["concentration70"]}→{c70}。'},
        {'tag': '原因', 'text': why},
        {'tag': '含义', 'text': mean},
        {'tag': '主力', 'text': f'主力成本区约 {round(cost_low, 2)}~{round(cost_high, 2)} 元，控盘度{control}。{control_why}。'},
    ]

    return {
        'window': window,
        'asof': dates[-1] if dates else None,
        'prev_date': dates[start] if dates else None,
        'poc_now': now['poc'], 'poc_prev': prev['poc'],
        'poc_shift': poc_shift, 'poc_shift_pct': poc_shift_pct,
        'profit_now': now['profit_ratio'], 'profit_prev': prev['profit_ratio'], 'profit_shift': profit_shift,
        'conc_now': c70, 'conc_prev': prev['concentration70'], 'conc_shift': conc_shift,
        'price_shift': price_shift,
        'axis': now['axis'],
        'chip_pct_now': now['chip_pct'],
        'chip_pct_prev': prev['chip_pct'],
        'main_force': main_force,
        'narrative': narrative,
        'note': '基于日K与换手率的筹码模型推断，主力行为为概率性研判，非真实持仓数据，仅供参考。',
    }


def estimate_float_shares(code, ifind_quotes):
    """用 iFinD 快照反推流通股本：成交量(手)*100 / (换手率/100)"""
    q = ifind_quotes.get(code) if ifind_quotes else None
    if not q:
        return None
    turn = q.get('turnover')
    vol = q.get('volume')
    if turn and vol and turn > 0:
        shares = vol * 100 / (turn / 100)
        if shares > 0:
            return shares
    mktcap, price = q.get('mktcap'), q.get('price')
    if mktcap and price and price > 0:
        return mktcap / price  # 退而求其次：总股本近似
    return None
