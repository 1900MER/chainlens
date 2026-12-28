"""
实时 AI 解读引擎
- 内置引擎：无需任何 Key，基于共振/量价/筹码/主力/基本面生成结构化中文研判，永远可用。
- 大模型接入：可选，走 OpenAI 兼容 /chat/completions（DeepSeek / 通义 / 智谱 / Moonshot / OpenAI / 自建），
  用户自带 base_url + api_key + model。未配置或失败时自动回退到内置引擎。
"""
import json
import urllib.request
import urllib.error

PRESETS = {
    "deepseek": {"name": "DeepSeek", "base": "https://api.deepseek.com/v1", "model": "deepseek-chat"},
    "dashscope": {"name": "通义千问", "base": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model": "qwen-plus"},
    "zhipu": {"name": "智谱 GLM", "base": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-flash"},
    "moonshot": {"name": "Moonshot", "base": "https://api.moonshot.cn/v1", "model": "moonshot-v1-8k"},
    "openai": {"name": "OpenAI", "base": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
}


def _num(v, default=0):
    try:
        if v is None:
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


def build_brief(ctx):
    """把各接口数据拼成一份结构化研判简报（内置引擎与大模型的共同输入）。"""
    tech = ctx.get("tech") or {}
    res = tech.get("resonance") or {}
    vp = tech.get("volume_price") or {}
    latest = tech.get("latest") or {}
    chips = ctx.get("chips") or {}
    evo = ctx.get("evolution") or {}
    mf = evo.get("main_force") or {}
    fund = ctx.get("fundamentals") or {}
    quote = ctx.get("quote") or {}
    name = ctx.get("name") or quote.get("name") or ctx.get("symbol")

    details = res.get("details") or []
    lines = []
    lines.append(f"标的：{name}（{ctx.get('symbol')}）")
    lines.append(f"现价：{ctx.get('price')}，涨跌幅：{ctx.get('change')}%")
    lines.append(f"综合共振评分：{res.get('score')}（{res.get('stance')}），{res.get('conclusion')}，偏多{res.get('bull_count')}项/偏空{res.get('bear_count')}项，共{res.get('total_dims')}维度")
    for d in details:
        lines.append(f"- [{d.get('dim')}|{d.get('signal')}] {d.get('text')}｜原因：{d.get('why')}｜含义：{d.get('meaning')}")
    if vp:
        lines.append(f"近20日主导量价关系：{vp.get('dominant')}；解读：{vp.get('interpretation')}；含义：{vp.get('meaning')}")
        lines.append(f"量价分布：{vp.get('counts')}")
    if chips:
        lines.append(f"筹码：POC={chips.get('poc')}，获利比例={chips.get('profit_ratio')}%，平均成本={chips.get('avg_cost')}，90%集中度={chips.get('concentration90')}，现价状态={chips.get('position_text')}，形态={chips.get('shape_text')}")
    if mf:
        lines.append(f"主力：成本区={mf.get('cost_zone')}，控盘度={mf.get('control')}（{mf.get('control_why')}），行为={mf.get('behavior')}；现象：{mf.get('phenomenon')}；原因：{mf.get('why')}；含义：{mf.get('meaning')}")
    if evo:
        lines.append(f"近一月演化：POC {evo.get('poc_prev')}→{evo.get('poc_now')}，获利盘 {evo.get('profit_prev')}%→{evo.get('profit_now')}%，集中度 {evo.get('conc_prev')}→{evo.get('conc_now')}")
    if fund:
        vals = {k: fund.get(k) for k in ("pe_ttm", "pb", "mktcap", "revGrowth", "profitGrowth", "roe")}
        lines.append(f"基本面：{json.dumps(vals, ensure_ascii=False)}")
    lines.append(f"数据时间：{ctx.get('updated')}，行情来源：新浪财经实时接口 + 换手率（腾讯/快照）")
    return "\n".join(lines)


def generate_live(ctx):
    """内置实时研判：把各维度数据组织成有逻辑、有依据的中文解读（无需任何 Key）。"""
    tech = ctx.get("tech") or {}
    res = tech.get("resonance") or {}
    vp = tech.get("volume_price") or {}
    chips = ctx.get("chips") or {}
    evo = ctx.get("evolution") or {}
    mf = evo.get("main_force") or {}
    fund = ctx.get("fundamentals") or {}
    name = ctx.get("name") or ctx.get("symbol")

    score = _num(res.get("score"))
    stance = res.get("stance") or "中性"
    conclusion = res.get("conclusion") or "多空信号有限"
    bull = res.get("bull_count", 0)
    bear = res.get("bear_count", 0)
    total = res.get("total_dims", 0)

    # 一句话结论
    if score >= 40:
        headline = f"多指标共振偏多（{score}分），{bull}/{total} 个维度看多，趋势与资金面形成合力，但需留意过热信号。"
    elif score <= -40:
        headline = f"多指标共振偏空（{score}分），{bear}/{total} 个维度看空，抛压占主导，反弹多为减仓机会。"
    elif score > 10:
        headline = f"信号略偏多（{score}分），{conclusion}，多空分歧仍在，适合轻仓跟随、等确认。"
    elif score < -10:
        headline = f"信号略偏空（{score}分），{conclusion}，弱势未改，观望或控制仓位为上。"
    else:
        headline = f"多指标中性（{score}分），方向尚未明朗，{conclusion}，等待放量突破给出方向。"

    details = res.get("details") or []
    by_dim = {d.get("dim"): d for d in details}

    def pick(*keys):
        for k in keys:
            if k in by_dim:
                return by_dim[k]
        return None

    # 趋势动能
    trend = pick("均线趋势", "MACD", "RSI动量")
    trend_sec = {
        "title": "趋势与动能",
        "phenomenon": trend.get("text", "数据不足") if trend else "指标数据不足。",
        "why": trend.get("why", "") if trend else "",
        "meaning": trend.get("meaning", "") if trend else "",
    }
    # 量能换手
    turn = pick("换手活跃", "OBV量能")
    vol_sec = {
        "title": "量能与换手",
        "phenomenon": (turn.get("text", "") if turn else "") + (f"；近20日主导：{vp.get('dominant')}" if vp.get("dominant") else ""),
        "why": (turn.get("why", "") if turn else "") + (f" {vp.get('interpretation')}" if vp.get("interpretation") else ""),
        "meaning": (turn.get("meaning", "") if turn else "") + (f" {vp.get('meaning')}" if vp.get("meaning") else ""),
    }
    # 筹码主力
    chip_sec = {
        "title": "筹码与主力",
        "phenomenon": (chips.get("position_text", "") + "；" + chips.get("shape_text", "")).strip("；") if chips else "筹码数据不足。",
        "why": (mf.get("why") or (chips.get("note", "") if chips else "")),
        "meaning": (mf.get("meaning") or (chips.get("interpretation", "") if chips else "")),
    }
    mf_sec = {
        "title": "主力行为推断",
        "phenomenon": mf.get("phenomenon", "样本不足，暂无法推断主力行为。") if mf else "样本不足，暂无法推断主力行为。",
        "why": mf.get("why", "") if mf else "",
        "meaning": (f"主力成本区约 {mf['cost_zone'][0]}~{mf['cost_zone'][1]} 元，控盘度{mf.get('control')}；" if mf else "") + (mf.get("meaning", "") if mf else ""),
    }
    # 风险
    risks = []
    if _num(chips.get("profit_ratio")) > 75:
        risks.append(f"获利盘高达 {chips['profit_ratio']}%，高位兑现压力大")
    if mf.get("behavior_tag") == "risk":
        risks.append(f"主力行为提示：{mf.get('behavior')}")
    overbought = pick("RSI动量", "KDJ随机", "超买超卖")
    if overbought and overbought.get("signal") == "偏空" and any(x in overbought.get("text", "") for x in ("超买", "钝化", "高位")):
        risks.append(overbought.get("text", ""))
    if not risks:
        risks.append("当前无极端风险信号，但仍需设好止损、控制单一标的仓位。")
    risk_sec = {"title": "风险提示", "bullets": risks}

    pe = fund.get("pe_ttm"); pb = fund.get("pb")
    val_line = ""
    if pe is not None or pb is not None:
        val_line = f"估值参考 PE(TTM) {pe if pe is not None else '—'}、PB {pb if pb is not None else '—'}；"

    return {
        "mode": "live-engine",
        "headline": headline,
        "stance": stance,
        "score": score,
        "sections": [trend_sec, vol_sec, chip_sec, mf_sec,
                     {"title": "基本面", "bullets": [f"{val_line}基本面数据为快照，仅作背景参考。"]},
                     risk_sec],
        "brief": build_brief(ctx),
        "updated": ctx.get("updated"),
    }


def _post_json(url, payload, timeout=60):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
    return json.loads(body)


def call_llm(brief, question, base, api_key, model, timeout=60):
    """调用 OpenAI 兼容 /chat/completions；失败抛出异常由上层回退。"""
    base = (base or "").rstrip("/")
    if not base or not api_key:
        raise ValueError("未配置 base_url 或 api_key")
    url = base + "/chat/completions"
    system = (
        "你是一名资深A股量化分析师。请基于给定的实时数据简报，用中文给出专业、克制、有依据的解读。\n"
        "要求：1) 先给一句话结论；2) 分「趋势动能 / 量能与换手 / 筹码与主力 / 风险提示」展开；\n"
        "3) 每个判断都要说明数据依据和背后的原因，不要空泛口号；4) 明确区分事实与推测；\n"
        "5) 结尾提醒不构成投资建议。不要编造简报中没有的数据。"
    )
    user = brief + ("\n\n用户追问：" + question if question else "\n\n请给出完整实时研判。")
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.4,
        "max_tokens": 1200,
    }
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        raise RuntimeError("大模型返回格式异常：" + json.dumps(body, ensure_ascii=False)[:300])
