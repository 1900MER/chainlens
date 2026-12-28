"""
ChainLens · 产业链图谱 API
回答：这股为什么涨 / 属于哪个板块概念 / 为什么这个概念涨 / 产业链各环节谁最强 / 公司处于什么位置
"""
import time
import threading
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import fuyao
import boards
import chains as chain_db
import indicators as ti
import news_engine
import data_fetch
import crossrank
import etf_data
import chain_research
import period_returns
import window_metrics
import market_stocks

app = FastAPI(title="ChainLens API", version="0.1", description="产业链图谱：涨跌归因 / 产业链地图 / 环节排名 / 板块对比")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def _startup_period_warm():
    try:
        period_returns.warm_board_cache_loop(lambda: [b["code"] for b in boards.catalog_items()])
    except Exception:
        pass
    try:
        market_stocks.warm_market_loop()
        window_metrics.warm_window_metrics_loop(market_stocks.all_codes, initial_delay=12)
        period_returns.warm_stock_cache_loop(market_stocks.all_codes, initial_delay=180)
    except Exception:
        pass
    try:
        import etf_cross
        window_metrics.warm_window_metrics_loop(etf_cross.etf_ths_codes, initial_delay=55)
    except Exception:
        pass
    try:
        import factor_screen
        factor_screen.warm_factor_loop(initial_delay=60)
    except Exception:
        pass

TYPE_LABEL = {"cn_concept": "概念", "concept": "概念", "industry": "行业",
              "region": "地域", "": "其他"}


def norm_change(v):
    return None if v is None else round(float(v), 2)


@app.get("/api/health")
def health():
    cs = fuyao.cache_stats()
    return {"name": "ChainLens", "version": "0.1", "status": "ok",
            "configured": fuyao.has_key(), "source": "同花顺Fuyao",
            "chains": len(chain_db.CHAINS),
            "cache_entries": cs["entries"], "cache_hit_rate": cs["hit_rate"]}


@app.get("/api/cache/stats")
def cache_stats():
    """Fuyao 响应缓存状态：条目数、命中率、各接口 TTL。"""
    return fuyao.cache_stats()


@app.post("/api/cache/clear")
def cache_clear():
    """清空 Fuyao 响应缓存（下次请求重新拉取）。"""
    return {"ok": True, "cleared": fuyao.cache_clear()}


@app.get("/api/market/mood")
def market_mood(limit: int = 10):
    """大盘情绪面板：涨停/跌停/炸板家数 + 当日个股异动解读 + 资讯快讯。
    回答"今天市场整体怎么样、这些股票为什么异动、刚发生了什么"。"""
    limit = max(3, min(int(limit or 10), 30))

    # 1) 涨跌停/炸板情绪统计 + 全部个股明细
    pulse, leaders, pulse_src = None, [], "error"
    pools = {"limit_up": [], "limit_down": [], "limit_break": []}
    try:
        up = fuyao.limit_up_pools() or {}
        dn = fuyao.limit_down_pool() or {}
        brk = fuyao.limit_break_pool() or {}
        up_items = up.get("items") or []
        dn_items = dn.get("items") or []
        brk_items = brk.get("items") or []
        up_total = up.get("total")
        if up_total is None:
            up_total = len(up_items)
        pulse = {"limit_up": int(up_total or 0),
                 "limit_down": int(dn.get("total") or len(dn_items)),
                 "limit_break": int(brk.get("total") or len(brk_items))}
        pulse_src = up.get("source") or "demo"
        pools = {
            "limit_up": [{"thscode": x.get("thscode"), "ticker": x.get("ticker"),
                          "name": x.get("name"), "last_price": x.get("last_price"),
                          "pct": x.get("price_change_ratio_pct"),
                          "limit_up_time": x.get("limit_up_time") or "",
                          "reason": x.get("limit_up_reason") or "",
                          "continue_day_text": x.get("continue_day_text") or "",
                          "continue_day_cnt": x.get("continue_day_cnt") or 0,
                          "seal_money": x.get("seal_money")} for x in up_items],
            "limit_down": [{"thscode": x.get("thscode"), "ticker": x.get("ticker"),
                            "name": x.get("name"), "last_price": x.get("last_price"),
                            "pct": x.get("price_change_ratio_pct"),
                            "turnover": x.get("turnover_ratio_pct")} for x in dn_items],
            "limit_break": [{"thscode": x.get("thscode"), "ticker": x.get("ticker"),
                             "name": x.get("name"), "last_price": x.get("last_price"),
                             "pct": x.get("price_change_ratio_pct"),
                             "open_times": x.get("open_times"),
                             "turnover": x.get("turnover_ratio_pct")} for x in brk_items],
        }
        # 连板高标（按连板数倒序的前几只），反映市场情绪高度
        for x in up_items[:5]:
            leaders.append({"name": x.get("name"), "ticker": x.get("ticker"),
                            "continue_day_text": x.get("continue_day_text"),
                            "continue_day_cnt": x.get("continue_day_cnt"),
                            "reason": x.get("limit_up_reason") or ""})
    except Exception:
        pulse, leaders = None, []

    # 2) 当日个股异动解读
    anomalies, an_src = [], "error"
    try:
        an = fuyao.anomaly_list() or {}
        anomalies = [{"stock_name": x.get("stock_name"), "thscode": x.get("thscode"),
                      "ticker": (x.get("thscode") or "").split(".")[0],
                      "tag_name": x.get("tag_name") or "异动",
                      "analysis_content": x.get("analysis_content") or "",
                      "keyword_list": x.get("keyword_list") or []}
                     for x in (an.get("items") or [])[:limit]]
        an_src = an.get("source") or "demo"
    except Exception:
        anomalies = []

    # 3) 资讯快讯
    flash, fl_src = [], "error"
    try:
        fl = fuyao.news_flash(limit) or {}
        flash = [{"title": x.get("title"), "summary": x.get("summary"),
                  "publish_time": x.get("publish_time"), "source": x.get("source")}
                 for x in (fl.get("items") or [])[:limit]]
        fl_src = fl.get("source") or "demo"
    except Exception:
        flash = []

    real = ("real" if (an_src == "real" and fl_src == "real") else
            "partial" if "real" in (an_src, fl_src, pulse_src) else "demo")
    return {"updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "configured": fuyao.has_key(), "source": real,
            "pulse_source": pulse_src, "anomaly_source": an_src, "flash_source": fl_src,
            "pulse": pulse, "leaders": leaders, "pools": pools,
            "anomalies": anomalies, "flash": flash}


@app.get("/api/etf/market")
def etf_market(force: bool = False):
    """ETF 大盘：全市场 ETF 实时列表 + 六个核心指数 + 市场宽度统计。"""
    try:
        return etf_data.market(force=force)
    except Exception as e:
        raise HTTPException(503, f"ETF行情暂时不可用：{e}")


@app.get("/api/etf/cross")
def etf_cross_api(window: str = "1d", category: str = "全部", theme: str = "全部",
                  exclude_mb: bool = False, min_avg_amt: float = 0.0, q: str = "",
                  sort: str = "", order: str = "desc", page: int = 1, page_size: int = 50,
                  metric: str = "ret", quality: str = "all", resonance: str = "all",
                  res_short: int = 5, res_long: int = 30, ref_window: str = "30d",
                  cw_stage: str = "all", cmp_view: str = "raw"):
    """ETF 时间窗口多指标横截面：今日/5/10/15/30/60日窗口 + 跨窗口横向比较 + 稳健指标与性质过滤。"""
    try:
        import etf_cross
        return etf_cross.build(window=window, category=category, theme=theme,
                               exclude_mb=exclude_mb, min_avg_amt=min_avg_amt, q=q,
                               sort=sort, order=order, page=page, page_size=page_size,
                               metric=metric, quality=quality, resonance=resonance,
                               res_short=res_short, res_long=res_long, ref_window=ref_window,
                               cw_stage=cw_stage, cmp_view=cmp_view)
    except Exception as e:
        raise HTTPException(503, f"ETF窗口横截面暂时不可用：{e}")


@app.get("/api/etf/kline/{symbol}")
def etf_kline(symbol: str, days: int = 120):
    """单只 ETF 近期日K线（新浪真实行情）。"""
    try:
        return etf_data.kline(symbol, days)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(503, f"ETF历史行情暂时不可用：{e}")


@app.get("/api/chain-research/chains")
def chain_research_chains():
    """产业链研究：可选产业链与环节清单。"""
    return chain_research.chains_catalog()


@app.get("/api/chain-research/{chain_id}")
def chain_research_detail(chain_id: str, force: bool = False):
    """产业链研究：环节细分 + 个股横截面 + 因子排名（15 单因子 + 4 综合因子）。"""
    try:
        return chain_research.build_chain(chain_id, force=force)
    except KeyError:
        raise HTTPException(404, "产业链不存在")
    except Exception as e:
        raise HTTPException(503, f"产业链数据暂时不可用：{e}")


@app.get("/api/search")
def search(q: str = ""):
    """个股检索：按名称/代码（复用同花顺全量代码表）。"""
    return {"source": "同花顺Fuyao", "query": q, "results": fuyao.search_stocks(q, 8)}


@app.get("/api/chains")
def list_chains():
    """产业链总览：每条产业链的环节与板块今日整体表现。"""
    out = []
    for c in chain_db.CHAINS:
        out.append({"id": c["id"], "name": c["name"], "icon": c.get("icon", ""),
                    "summary": c.get("summary", ""), "nodes": len(c["nodes"])})
    return {"source": "同花顺Fuyao", "items": out}


@app.get("/api/stock/{symbol}/boards")
def stock_boards(symbol: str):
    """个股涨跌归因：所属板块/概念 + 各板块今日涨跌 → 解释为什么涨/跌。"""
    name = fuyao.name_by_code(symbol) or symbol
    blist = boards.boards_by_stock(symbol)
    codes = [b["code"] for b in blist if b.get("code")]
    snaps = boards.board_snapshot(codes)
    enriched = []
    for b in blist:
        s = snaps.get(b.get("code"), {})
        enriched.append({**b, "type_label": TYPE_LABEL.get(b.get("type"), "其他"),
                         "change": norm_change(s.get("change")),
                         "turnover": s.get("turnover")})
    # 按涨幅排序
    valid = [b for b in enriched if b["change"] is not None]
    valid.sort(key=lambda x: x["change"], reverse=True)
    # 归因结论
    up = [b for b in valid if b["change"] > 0]
    down = [b for b in valid if b["change"] < 0]
    if up:
        top = up[0]
        reason = f"所属板块中「{top['name']}」今日领涨 {top['change']:+.2f}%，是该股上行的主要带动方向"
        if len(up) > 1:
            others = "、".join(b["name"] for b in up[1:3])
            reason += f"；同时 {others} 等概念同步走强"
    elif down:
        top = down[-1]
        reason = f"所属板块中「{top['name']}」今日领跌 {top['change']:+.2f}%，拖累该股"
    else:
        reason = "所属板块今日整体平稳，个股走势更多由自身资金/消息驱动"
    return {"symbol": symbol, "name": name, "source": "同花顺Fuyao",
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "reason": reason, "boards": valid,
            "boards_empty": enriched if not valid else []}


@app.get("/api/chains/{cid}")
def chain_map(cid: str):
    """产业链地图：上中下游环节 + 每环节关联板块今日表现 + 关键公司。"""
    c = chain_db.CHAIN_BY_ID.get(cid)
    if not c:
        raise HTTPException(404, "产业链不存在")
    # 收集本产业链所有板块代码
    all_codes = []
    for n in c["nodes"]:
        for bn in n.get("boards", []):
            b = boards.board_by_name(bn)
            if b:
                all_codes.append(b["code"])
    snaps = boards.board_snapshot(list(dict.fromkeys(all_codes)))
    # 关键公司行情
    leader_codes = []
    for n in c["nodes"]:
        leader_codes.extend([l["code"] for l in n.get("leaders", [])])
    leader_quotes = fuyao.snapshot(leader_codes).get("quotes", {}) if fuyao.has_key() else {}

    nodes = []
    for n in c["nodes"]:
        node_boards = []
        for bn in n.get("boards", []):
            b = boards.board_by_name(bn)
            if b:
                s = snaps.get(b["code"], {})
                node_boards.append({"code": b["code"], "name": b["name"], "type": b["type"],
                                    "change": norm_change(s.get("change")), "turnover": s.get("turnover")})
        node_boards.sort(key=lambda x: (x["change"] is not None, x["change"] or 0), reverse=True)
        leaders = []
        for i, l in enumerate(n.get("leaders", [])):
            q = leader_quotes.get(l["code"], {})
            leaders.append({**l, "price": q.get("price"), "change": norm_change(q.get("change")),
                            "core": i == 0})
        # 环节强弱：关联板块涨跌幅均值
        chs = [b["change"] for b in node_boards if b["change"] is not None]
        node_change = round(sum(chs) / len(chs), 2) if chs else None
        nodes.append({"id": n["id"], "name": n["name"], "stage": _stage_of(n["name"]),
                      "boards": node_boards, "leaders": leaders, "change": node_change})
    return {"id": c["id"], "name": c["name"], "icon": c.get("icon", ""),
            "summary": c.get("summary", ""), "source": "同花顺Fuyao",
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"), "nodes": nodes}


_STAGE_ORDER = {"上游": 0, "中游": 1, "下游": 2, "": 3}


def _stage_of(name: str):
    """从环节名解析上/中/下游阶段。"""
    for k in ("上游", "中游", "下游"):
        if k in (name or ""):
            return k
    return ""


@app.get("/api/stock/{symbol}/chain-visual")
def stock_chain_visual(symbol: str, cid: str = ""):
    """产业链位置流程图：个股所在（或指定）产业链的上中下游各环节、每环节最正宗龙头、当前个股高亮。"""
    code = fuyao.to_thscode(symbol)
    name = fuyao.name_by_code(symbol) or symbol
    blist = boards.boards_by_stock(symbol)
    board_names = [b["name"] for b in blist if b.get("name")]
    hits = chain_db.locate(code, board_names)

    if cid:
        chain_ids = [cid] if cid in chain_db.CHAIN_BY_ID else []
    else:
        chain_ids = list(dict.fromkeys(h["chain_id"] for h in hits))

    if not chain_ids:
        return {"symbol": symbol, "name": name, "source": "同花顺Fuyao",
                "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "summary": "暂未归入已建产业链（可在 chains.py 追加该产业链/环节）", "chains": []}

    hit_map = {(h["chain_id"], h["node_id"]): h for h in hits}

    visuals = []
    for cid in chain_ids:
        c = chain_db.CHAIN_BY_ID.get(cid)
        if not c:
            continue
        all_codes = []
        company_codes = set()
        for n in c["nodes"]:
            for bn in n.get("boards", []):
                b = boards.board_by_name(bn)
                if b:
                    all_codes.append(b["code"])
            for l in n.get("leaders", []):
                if l.get("code"):
                    company_codes.add(l["code"])
        if code:
            company_codes.add(code)
        snaps = boards.board_snapshot(list(dict.fromkeys(all_codes)))
        quotes = fuyao.snapshot(list(company_codes)).get("quotes", {}) if fuyao.has_key() else {}

        nodes = []
        for n in c["nodes"]:
            hit = hit_map.get((cid, n["id"]))
            node_boards = []
            for bn in n.get("boards", []):
                b = boards.board_by_name(bn)
                if not b:
                    continue
                s = snaps.get(b["code"], {})
                node_boards.append({"code": b["code"], "name": b["name"],
                                    "change": norm_change(s.get("change"))})
            node_boards.sort(key=lambda x: (x["change"] is not None, x["change"] or 0), reverse=True)

            companies = []
            seen = set()
            for i, l in enumerate(n.get("leaders", [])):
                lc = (l.get("code") or "").upper()
                q = quotes.get(l["code"], {})
                is_target = (lc == (code or "").upper())
                companies.append({"code": l["code"], "name": l["name"], "note": l.get("note", ""),
                                  "price": q.get("price"), "change": norm_change(q.get("change")),
                                  "is_target": is_target, "role": "leader", "core": i == 0})
                seen.add(lc)
            if hit and code and (code or "").upper() not in seen:
                q = quotes.get(code, {})
                companies.append({"code": code, "name": name,
                                  "note": hit.get("note") or "该股归属此环节板块",
                                  "price": q.get("price"), "change": norm_change(q.get("change")),
                                  "is_target": True, "role": hit["role"], "core": False})
            chs = [b["change"] for b in node_boards if b["change"] is not None]
            node_change = round(sum(chs) / len(chs), 2) if chs else None
            stage = _stage_of(n["name"])
            nodes.append({"id": n["id"], "name": n["name"], "stage": stage,
                          "change": node_change, "boards": node_boards, "companies": companies,
                          "has_target": bool(hit), "target_role": hit["role"] if hit else None,
                          "target_note": hit.get("note", "") if hit else ""})
        nodes.sort(key=lambda x: _STAGE_ORDER.get(x["stage"], 3))
        is_focus = any(h["chain_id"] == cid and h["role"] == "leader" for h in hits)
        visuals.append({"chain_id": cid, "chain_name": c["name"], "icon": c.get("icon", ""),
                        "summary": c.get("summary", ""), "focus": is_focus,
                        "hit_count": sum(1 for h in hits if h["chain_id"] == cid),
                        "nodes": nodes})
    visuals.sort(key=lambda v: (not v["focus"], -v["hit_count"]))

    focus = visuals[0] if visuals else None
    target_nodes = [n["name"] for n in focus["nodes"] if n["has_target"]] if focus else []
    role_txt = "环节龙头" if focus and focus["focus"] else "环节成员"
    summary = (f"{name} 命中 {len(visuals)} 条产业链；主链「{focus['chain_name']}」"
               f"位于 {'、'.join(target_nodes)}（{role_txt}）") if focus else name

    return {"symbol": symbol, "name": name, "source": "同花顺Fuyao",
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "summary": summary, "chains": visuals}


@app.get("/api/boards/ranking")
def boards_ranking(btype: str = "", limit: int = 15, window: str = "1d"):
    """板块涨跌榜：支持今日(1d)及 5/10/15/30/60 个交易日累计涨跌幅窗口排序。

    区间口径为板块指数近 n 个交易日累计涨跌幅（5日≈1周），含全部板块排序后的领涨/领跌。
    """
    win = window if window in ("1d", "5d", "10d", "15d", "30d", "60d") else "1d"
    data = boards.board_ranking(btype, limit)
    if win == "1d":
        top = [dict(r) for r in data["top"]]
        bottom = [dict(r) for r in data["bottom"]]
        up, down = data["up"], data["down"]
        flat = data["total"] - up - down
        total = data["total"]
    else:
        all_rows = [dict(r) for r in (data.get("all") or [])]
        fkey = "ret_" + win
        rets = period_returns.board_returns([r["code"] for r in all_rows])
        for r in all_rows:
            rr = rets.get(r["code"]) or {}
            for n in period_returns.WINDOW_DAYS:
                r[f"ret_{n}d"] = rr.get(str(n))
        with_val = [r for r in all_rows if r.get(fkey) is not None]
        with_val.sort(key=lambda x: x[fkey], reverse=True)
        top = with_val[:limit]
        bottom = list(reversed(with_val[-limit:])) if with_val else []
        up = sum(1 for r in with_val if r[fkey] > 0)
        down = sum(1 for r in with_val if r[fkey] < 0)
        flat = len(with_val) - up - down
        total = len(with_val)
    for rows in (top, bottom):
        for r in rows:
            r["type_label"] = TYPE_LABEL.get(r.get("type"), "其他")
    return {"source": "同花顺Fuyao（区间涨跌按板块指数日K计算）" if win != "1d" else "同花顺Fuyao",
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "btype": btype or "all", "window": win, "total": total,
            "up": up, "down": down, "flat": flat,
            "top": top, "bottom": bottom}


@app.get("/api/boards/catalog")
def boards_catalog(btype: str = "", q: str = "", window: str = "1d"):
    """全量板块清单：所有概念/行业/地域板块的名称+代码+区间涨跌幅。

    window: 1d（今日，默认）/ 5d / 10d / 15d / 30d / 60d（近 n 个交易日累计）。
    """
    win = window if window in ("1d", "5d", "10d", "15d", "30d", "60d") else "1d"
    data = boards.board_ranking(btype, 15)
    rows = [dict(r) for r in data.get("all", [])]
    if win != "1d":
        fkey = "ret_" + win
        rets = period_returns.board_returns([r["code"] for r in rows])
        for r in rows:
            rr = rets.get(r["code"]) or {}
            for n in period_returns.WINDOW_DAYS:
                r[f"ret_{n}d"] = rr.get(str(n))
        rows.sort(key=lambda r: (r.get(fkey) is not None, r.get(fkey) or 0), reverse=True)
        valid = [r for r in rows if r.get(fkey) is not None]
        up = sum(1 for r in valid if r[fkey] > 0)
        down = sum(1 for r in valid if r[fkey] < 0)
    else:
        up, down = data["up"], data["down"]
    if q.strip():
        s = q.strip().lower()
        rows = [r for r in rows if s in r["name"].lower() or s in r["code"].lower()]
    for r in rows:
        r["type_label"] = TYPE_LABEL.get(r.get("type"), "其他")
    by_type = {"concept": [], "industry": [], "region": []}
    for r in rows:
        t = r.get("type") if r.get("type") in by_type else "concept"
        by_type[t].append(r)
    return {"source": "同花顺Fuyao", "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "btype": btype or "all", "window": win, "total": len(rows), "up": up, "down": down,
            "groups": [{"type": t, "label": TYPE_LABEL.get(t, "其他"), "items": by_type[t]}
                       for t in ("concept", "industry", "region") if by_type[t]]}


@app.get("/api/boards/{thscode}")
def board_detail(thscode: str, window: str = "1d"):
    """板块详情：成分股按今日或 5/10/15/30/60 日累计涨跌幅排序，并横向并列各窗口涨幅。"""
    win = window if window in ("1d", "5d", "10d", "15d", "30d", "60d") else "1d"
    b = boards.board_by_code(thscode) or {"code": thscode, "name": thscode, "type": ""}
    members = boards.board_constituents(thscode)
    codes = [m["code"] for m in members if m.get("code")]
    quotes = crossrank._tencent_quotes(codes) if codes else {}
    missing = [c for c in codes if c not in quotes]
    for i in range(0, len(missing), 50):
        chunk = missing[i:i + 50]
        fq = fuyao.snapshot(chunk).get("quotes", {}) if fuyao.has_key() else {}
        for c, v in fq.items():
            quotes[c] = {"price": v.get("price"), "change": norm_change(v.get("change"))}
    rows = []
    for m in members:
        q = quotes.get(m.get("code"), {})
        ch = q.get("change")
        rows.append({**m, "price": q.get("price"), "change": round(float(ch), 2) if ch is not None else None})
    rets = period_returns.stock_returns(codes) if codes else {}
    if rets:
        for r in rows:
            rr = rets.get(r["code"]) or {}
            for n in period_returns.WINDOW_DAYS:
                r[f"ret_{n}d"] = rr.get(str(n))
    fkey = "change" if win == "1d" else "ret_" + win
    valid = [r for r in rows if r.get(fkey) is not None]
    valid.sort(key=lambda x: x[fkey], reverse=True)
    bs = boards.board_snapshot([thscode]).get(thscode, {})
    brets = period_returns.board_returns([thscode]).get(thscode, {})
    return {"code": thscode, "name": b["name"], "type_label": TYPE_LABEL.get(b.get("type"), "其他"),
            "source": "同花顺Fuyao+腾讯日K", "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "window": win,
            "board_change": norm_change(bs.get("change")),
            "board_ret_5d": brets.get("5"), "board_ret_10d": brets.get("10"),
            "board_ret_15d": brets.get("15"), "board_ret_30d": brets.get("30"), "board_ret_60d": brets.get("60"),
            "total": len(members), "up": sum(1 for r in valid if r[fkey] > 0),
            "down": sum(1 for r in valid if r[fkey] < 0),
            "leaders": valid[:30]}


@app.get("/api/market/stocks")
def market_stocks_api(window: str = "1d", market: str = "全部", exclude_st: bool = False,
                      exclude_suspended: bool = False, q: str = "", sort: str = "",
                      order: str = "desc", page: int = 1, page_size: int = 50, sync_ret: bool = False,
                      metric: str = "ret", quality: str = "all", resonance: str = "all",
                      res_short: int = 5, res_long: int = 30, ref_window: str = "30d",
                      cw_stage: str = "all", cmp_view: str = "raw"):
    """全场个股榜单：全市场沪深北 A 股，按今日 / 5/10/15/30/60日窗口多指标排名或跨窗口横向对比。"""
    try:
        return market_stocks.build(window=window, market=market, exclude_st=exclude_st,
                                   exclude_suspended=exclude_suspended, q=q, sort=sort,
                                   order=order, page=page, page_size=page_size, sync_ret=sync_ret,
                                   metric=metric, quality=quality, resonance=resonance,
                                   res_short=res_short, res_long=res_long, ref_window=ref_window,
                                   cw_stage=cw_stage, cmp_view=cmp_view)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"全场个股数据加载失败: {type(e).__name__}: {e}")


@app.get("/api/crossrank/metrics")
def crossrank_metrics():
    """横截面可用指标清单（前端渲染排序选择）。"""
    return {"source": "腾讯行情+同花顺Fuyao", "metrics": crossrank.METRICS}


@app.get("/api/crossrank/{board_code}")
def crossrank_board(board_code: str, sort: str = "change"):
    """板块横截面排名：成分股在多个逻辑指标下的横向排名矩阵。

    返回 metrics(指标定义) + rows(每只股票各指标的值/名次/分位) + leaders(各指标冠军)
    sort 仅作为后端预排序提示，前端可自行切换。
    """
    if sort not in crossrank.METRIC_MAP:
        sort = "change"
    data = crossrank.build_crossrank(board_code)
    # 按指定指标预排序
    rows = data.get("rows", [])
    if rows:
        m = crossrank.METRIC_MAP[sort]
        def invalid(r):
            v = r.get("vals", {}).get(sort)
            return v is None or (sort in ("pe_ttm", "pb", "ps_ttm", "pcf_ttm") and v <= 0)
        good = [r for r in rows if not invalid(r)]
        bad = [r for r in rows if invalid(r)]
        good.sort(key=lambda r: r.get("vals", {}).get(sort), reverse=(m["dir"] >= 0))
        data["rows"] = good + bad  # 无效值（亏损/缺失）永远沉底
    return data


@app.get("/api/compare")
def compare_boards(codes: str = ""):
    """板块对比：为什么这个概念涨那个不涨。codes 逗号分隔 thscode 或板块名。"""
    raw = [x.strip() for x in codes.split(",") if x.strip()]
    if not raw:
        raise HTTPException(400, "请传入 codes 参数，如 codes=芯片概念,光伏概念")
    resolved = []
    for x in raw:
        b = boards.board_by_name(x) or boards.board_by_code(x)
        if b:
            resolved.append(b)
        elif x.endswith(".TI"):
            resolved.append({"code": x, "name": x, "type": ""})
    snaps = boards.board_snapshot([b["code"] for b in resolved])
    items = []
    for b in resolved:
        s = snaps.get(b["code"], {})
        items.append({**b, "type_label": TYPE_LABEL.get(b.get("type"), "其他"),
                      "change": norm_change(s.get("change")), "turnover": s.get("turnover")})
    items.sort(key=lambda x: (x["change"] is not None, x["change"] or 0), reverse=True)
    return {"source": "同花顺Fuyao", "updated": time.strftime("%Y-%m-%d %H:%M:%S"), "items": items}


@app.get("/api/stock/{symbol}/position")
def stock_position(symbol: str):
    """个股产业链定位：这只公司在哪条产业链的哪个环节、是不是龙头、在板块里排第几。"""
    code = fuyao.to_thscode(symbol)
    name = fuyao.name_by_code(symbol) or symbol
    blist = boards.boards_by_stock(symbol)
    board_names = [b["name"] for b in blist if b.get("name")]
    hits = chain_db.locate(code, board_names)

    # 命中环节的板块行情 + 板块内排名（只对龙头环节算排名，控制耗时）
    need_codes = []
    for h in hits:
        for bn in h["boards"]:
            b = boards.board_by_name(bn)
            if b:
                need_codes.append(b["code"])
    snaps = boards.board_snapshot(list(dict.fromkeys(need_codes)))
    for h in hits:
        enriched = []
        for bn in h["boards"]:
            b = boards.board_by_name(bn)
            if not b:
                continue
            s = snaps.get(b["code"], {})
            enriched.append({"code": b["code"], "name": b["name"],
                             "type_label": TYPE_LABEL.get(b.get("type"), "其他"),
                             "change": norm_change(s.get("change"))})
        h["boards"] = enriched

    ranks = []
    for h in hits[:2]:
        for b in h["boards"][:1]:
            r = boards.stock_rank_in_board(symbol, b["code"])
            if r.get("rank"):
                ranks.append({"board": b["name"], "board_code": b["code"], "rank": r["rank"],
                              "total": r["total"], "change": r.get("change"),
                              "top": r.get("top", [])})

    if hits:
        summary = "、".join(f"{h['chain_name']}·{h['node_name']}" for h in hits[:3])
        lead = [h for h in hits if h["role"] == "leader"]
        summary += f"；{'是' if lead else '非'}知识库认定的环节龙头" if hits else ""
    else:
        summary = "暂未归入已建产业链（可在 chains.py 追加该产业链/环节）"
    return {"symbol": symbol, "name": name, "source": "同花顺Fuyao",
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "positions": hits, "ranks": ranks, "summary": summary,
            "board_total": len(blist)}


@app.get("/api/stock/{symbol}/card")
def stock_card(symbol: str, days: int = 250):
    """公司三合一卡：技术面(共振+量价) / 基本面(估值+财报解读) / 消息面(公告研判)。"""
    code = fuyao.to_thscode(symbol)
    name = fuyao.name_by_code(symbol) or symbol
    out = {"symbol": symbol, "name": name, "source": "同花顺Fuyao",
           "updated": time.strftime("%Y-%m-%d %H:%M:%S")}

    # ---------- 技术面 ----------
    k = fuyao.historical(symbol, days)
    if k.get("ok") and len(k.get("ohlc", [])) >= 30:
        ohlc = k["ohlc"]
        closes = [o[1] for o in ohlc]
        highs = [o[3] for o in ohlc]
        lows = [o[2] for o in ohlc]
        volumes = k["volume"]
        sina_key = fuyao.from_thscode(code)
        shares = data_fetch.fetch_float_shares([sina_key]).get(sina_key)
        turnover = ti.calc_turnover(volumes, shares)
        vr = ti.calc_volume_ratio(volumes, 5)
        ind = {"ma": ti.calc_ma(closes), "macd": ti.calc_macd(closes),
               "rsi": ti.calc_rsi(closes, 14), "kdj": ti.calc_kdj(highs, lows, closes),
               "boll": ti.calc_boll(closes), "atr": ti.calc_atr(highs, lows, closes),
               "obv": ti.calc_obv(closes, volumes), "wr": ti.calc_wr(highs, lows, closes),
               "cci": ti.calc_cci(highs, lows, closes)}
        res = ti.resonance(closes, ind, volumes, turnover, vr)
        vp = ti.volume_price_analysis(closes, volumes, turnover, vr)
        out["tech"] = {
            "ok": True, "price": closes[-1], "last_date": k["dates"][-1],
            "change_1d": norm_change((closes[-1] / closes[-2] - 1) * 100) if len(closes) > 1 else None,
            "turnover": turnover[-1] if turnover else None,
            "volume_ratio": vr[-1] if vr else None,
            "resonance": res, "volume_price": vp,
            "sparkline": {"dates": k["dates"][-60:], "closes": [round(c, 2) for c in closes[-60:]]},
        }
    else:
        out["tech"] = {"ok": False, "reason": "K线数据不足"}

    # ---------- 基本面 ----------
    val = fuyao.valuation([symbol])
    vitem = (val.get("items") or {}).get(code, {})
    fs = fuyao.financial_statements(symbol, "annual", 4)
    fin = fuyao.financials(symbol)
    groups = news_engine.enrich_groups(fin.get("groups", []))
    interp = news_engine.interpret_financials(fs.get("income", []), fs.get("balance", []),
                                              fs.get("cashflow", []), valuation=vitem, groups=groups)
    out["fundamental"] = {"valuation": vitem, "valuation_source": val.get("source"),
                          "statements_source": fs.get("source"), "period": fs.get("period"),
                          "report": fin.get("report"), "groups": groups, "interpretation": interp}

    # ---------- 消息面 ----------
    nl = fuyao.notice_list(symbol, 20)
    notices = []
    stat = {"bull": 0, "bear": 0, "neutral": 0}
    for it in nl.get("items", []):
        c = news_engine.classify_event(it.get("title", ""), it.get("note_type", ""))
        stat[c["direction"]] = stat.get(c["direction"], 0) + 1
        notices.append({**it, **c})
    if stat["bull"] > stat["bear"]:
        mood = "消息面偏暖"
    elif stat["bear"] > stat["bull"]:
        mood = "消息面偏冷"
    else:
        mood = "消息面中性"
    out["news"] = {"source": nl.get("source"), "items": notices, "stat": stat, "mood": mood}
    return out


# =====================================================================
# 十大因子选股与因子看板
# =====================================================================
@app.get("/api/factors/refresh")
def factors_refresh(full: bool = False):
    """刷新因子截面数据：默认只刷新实时行情与后复权 K 线（约 15 秒）；full=True 同时重拉财报/户数/分红（约 1.5 分钟）。"""
    import factor_screen
    if full:
        factor_screen.trigger_build_async(force=True)
    else:
        factor_screen.trigger_mkt_refresh_async()
    return factor_screen.build_status()


@app.get("/api/factors/status")
def factors_status():
    import factor_screen
    return factor_screen.build_status()


@app.get("/api/factors/dashboard")
def factors_dashboard(exclude_st: bool = True, market: str = "全部", refresh: bool = False):
    """十因子看板：10 因子卡片、Top100 重合矩阵、多因子共振榜。"""
    try:
        import factor_screen
        return factor_screen.build_dashboard(exclude_st=exclude_st, market=market, refresh=refresh)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")


@app.get("/api/factors/detail")
def factors_detail(factor: str = "div_lowvol_bp", pool_n: int = 100,
                   exclude_st: bool = True, market: str = "全部", refresh: bool = False, sort_mode: str = "score"):
    """单因子 TopN 明细（含各腿得分贡献与原始因子值）。"""
    try:
        import factor_screen
        return factor_screen.build_detail(factor_key=factor, pool_n=pool_n,
                                          exclude_st=exclude_st, market=market, refresh=refresh, sort_mode=sort_mode)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")


# =====================================================================
# QuantLab 精细查询代理：/ql/* → QuantLab 后端（默认 127.0.0.1:8000）
# 合并后 ChainLens 第三页「精细查询」复用完整 QuantLab 功能，后端保持独立进程，
# 通过本代理转发，本地与公网（网关 /chainlens 前缀）路径一致。
# =====================================================================
import os as _os
import httpx as _httpx
from fastapi import Request as _Request
from fastapi.responses import Response as _Response

QL_UPSTREAM = _os.environ.get("QUANTLAB_UPSTREAM", "http://127.0.0.1:8000")
_ql_client = _httpx.AsyncClient(timeout=_httpx.Timeout(150.0, connect=8.0))


@app.api_route("/ql/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
async def quantlab_proxy(path: str, request: _Request):
    url = f"{QL_UPSTREAM}/{path}"
    if request.url.query:
        url += "?" + request.url.query
    body = await request.body()
    headers = {}
    if body and request.headers.get("content-type"):
        headers["content-type"] = request.headers["content-type"]
    try:
        r = await _ql_client.request(request.method, url, content=body, headers=headers)
    except Exception as e:
        return _Response(f"QuantLab 上游不可用: {type(e).__name__}（请确认 8000 端口 QuantLab 后端已启动）",
                         status_code=502, media_type="text/plain; charset=utf-8")
    return _Response(content=r.content, status_code=r.status_code,
                     media_type=r.headers.get("content-type") or "application/json")


# 托管前端
DIST = Path(__file__).parent.parent / "frontend" / "dist"
if DIST.exists():
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse
    NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache", "Expires": "0"}

    @app.get("/")
    def idx():
        return FileResponse(DIST / "index.html", headers=NO_CACHE)

    class NC(StaticFiles):
        async def get_response(self, path, scope):
            r = await super().get_response(path, scope)
            r.headers.update(NO_CACHE)
            return r
    app.mount("/", NC(directory=DIST, html=True), name="static")
