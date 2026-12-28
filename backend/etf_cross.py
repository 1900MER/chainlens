"""ETF 时间窗口（今日 / 5日 / 10日 / 15日 / 30日 / 60日）多指标横截面、趋势质量与跨窗口横向比较。

复用：
- etf_data.fetch_etfs() 提供全市场 ETF 清单、分类、细分主题与实时行情（腾讯主源）
- window_metrics.get_metrics() 复用前复权日 K 计算 12 个窗口指标与 ETF 校准后的性质标签
"""
import statistics
import time

import etf_data
import period_returns
import window_metrics
from market_stocks import METRIC_RANK_LABELS, M_SORT_FIELDS

def _win_num(v, default=30):
    try:
        n = int(v)
        return n if n in window_metrics.WINDOW_DAYS else default
    except Exception:
        return default


RET_FIELDS = tuple(f"ret_{n}d" for n in window_metrics.WINDOW_DAYS)
SORT_KEYS = ({"change", "price", "amount", "turnover", "amplitude", "market_cap", "cur_pct",
              "mom_accel", "pos_win_n"}
             | set(RET_FIELDS) | set(M_SORT_FIELDS.values())
             | {f"cw_{n}" for n in window_metrics.WINDOW_DAYS} | {"ref_ret"})


def _ths_code(it):
    code = str(it.get("code") or "")
    sym = str(it.get("symbol") or "")
    return code + (".SH" if sym.startswith("sh") else ".SZ")


def etf_ths_codes():
    try:
        items = etf_data.fetch_etfs()
        return [_ths_code(it) for it in items if it.get("code") and it.get("symbol")]
    except Exception:
        return []


def build(window="1d", category="全部", theme="全部", exclude_mb=False, min_avg_amt=0.0,
          q="", sort="", order="desc", page=1, page_size=50, metric="ret", quality="all",
          resonance="all", res_short=5, res_long=30, ref_window="30d", cw_stage="all", cmp_view="raw"):
    is_compare = window == "compare"
    win = window if window in window_metrics.VALID_CROSS_WINDOWS else "1d"
    win_n = int(win[:-1]) if win != "1d" else None
    ref_n = _win_num(str(ref_window or "30d").replace("d", ""), 30)
    ref_ns = str(ref_n)
    sn, ln = _win_num(res_short, 5), _win_num(res_long, 30)
    cmp_view = "pct" if cmp_view == "pct" else "raw"
    mkey = metric if metric in M_SORT_FIELDS else "ret"
    m_sort_field = M_SORT_FIELDS[mkey]
    has_trend = is_compare or win != "1d"

    items = etf_data.fetch_etfs()
    ths_list = [_ths_code(it) for it in items]
    wm_map = window_metrics.get_metrics(ths_list, sync=False)

    target_ns = ref_ns if is_compare else (str(win_n) if win_n else None)
    rows = []
    stale_skipped = 0
    for it, ths in zip(items, ths_list):
        wm_it = wm_map.get(ths) or {}
        # 剔除已退市/长期停止交易、日 K 停留在历史日期的 ETF（避免拿旧 K 线冒充近期涨幅）
        if wm_it.get("stale"):
            stale_skipped += 1
            continue
        w = wm_it.get(target_ns) or {} if target_ns else {}
        row = {
            "code": ths,
            "symbol": it["symbol"],
            "key": it["symbol"],
            "name": it.get("name") or ths,
            "category": it.get("category") or "其他",
            "theme": it.get("theme") or "",
            "themes": it.get("themes") or [],
            "price": it.get("price"),
            "change": it.get("change_pct"),
            "amount": round((it.get("amount") or 0) / 1e8, 3),          # 元 -> 亿
            "turnover": it.get("turnover"),
            "amplitude": it.get("amplitude"),
            "market_cap": round((it.get("market_cap") or 0) / 1e8, 2),  # 元 -> 亿
            "_wm": wm_it,
        }
        for n in window_metrics.WINDOW_DAYS:
            row[f"ret_{n}d"] = (wm_it.get(str(n)) or {}).get("ret")
        for f in window_metrics.ALL_METRIC_FIELDS:
            row[f] = w.get(f[2:])
        if has_trend:
            row["m_ret"] = w.get("ret") if w.get("ret") is not None else row.get(f"ret_{ref_n}d" if is_compare else f"ret_{win_n}d")
            row["trend_tag"] = w.get("tag") or ""
            row["trend_label"] = w.get("tag_label") or ""
            row["trend_note"] = w.get("tag_note") or ""
        else:
            row["m_ret"] = row["change"]
        rows.append(row)
    window_metrics.attach_resonance(rows, sn, ln)
    window_metrics.attach_multi_window(rows)

    # 基础过滤：一级分类 / 细分主题 / 剔除货币债券 / 最低日均成交门槛（跨窗口对比用参考窗口日均成交）
    base_scope = []
    min_amt = max(0.0, float(min_avg_amt or 0))
    for r in rows:
        if category and category != "全部" and r["category"] != category:
            continue
        if theme and theme != "全部" and theme not in r["themes"]:
            continue
        if exclude_mb and r["category"] in ("货币", "债券"):
            continue
        if min_amt > 0:
            if has_trend:
                av = (r["_wm"].get(ref_ns) or {}).get("avg_amt") if is_compare else r.get("m_avg_amt")
            else:
                av = r.get("amount")
            if av is None or av < min_amt:
                continue
        if resonance and resonance != "all" and r.get("resonance") != resonance:
            continue
        base_scope.append(r)

    if not is_compare and win != "1d":
        window_metrics.fill_robust_scores(base_scope)

    tag_counts = {}
    for r in base_scope:
        tg = r.get("trend_tag")
        if tg:
            tag_counts[tg] = tag_counts.get(tg, 0) + 1

    cw_summary = window_metrics.compute_cw_summary(base_scope) if is_compare else None

    scope = base_scope
    if has_trend and quality in ("steady", "no_pulse"):
        if quality == "steady":
            allow = {"steady_trend", "steady_recent"}
            scope = [r for r in scope if r.get("trend_tag") in allow]
        else:
            block = {"pulse", "breakout", "surge"}
            scope = [r for r in scope if r.get("trend_tag") not in block]
    if cw_stage and cw_stage != "all":
        scope = [r for r in scope if r.get("cw_stage") == cw_stage]

    if is_compare:
        window_metrics.fill_compare_values(scope, mkey)
        sk = sort if (sort in SORT_KEYS and (sort.startswith("cw_") or sort in ("mom_accel", "pos_win_n", "ref_ret", "price", "change", "amount") or sort in RET_FIELDS)) else f"cw_{ref_n}"
        for r in scope:
            r["_sv"] = window_metrics.compare_sort_value(r, sk, cmp_view, ref_n)
    else:
        default_sk = m_sort_field if win != "1d" else "change"
        sk = sort if (sort in SORT_KEYS and not sort.startswith("cw_") and sort != "ref_ret" and sort != "pos_win_n") else default_sk
        for r in scope:
            r["_sv"] = r.get(sk)

    def sorted_valid(lst, k, reverse=True):
        good = [r for r in lst if r.get(k) is not None]
        bad = [r for r in lst if r.get(k) is None]
        good.sort(key=lambda r: r[k], reverse=reverse)
        return good + bad

    valid_w = [r for r in scope if r.get("_sv") is not None]
    vals = sorted(r["_sv"] for r in valid_w)
    up = sum(1 for v in vals if v > 0)
    down = sum(1 for v in vals if v < 0)
    mx = max(valid_w, key=lambda r: r["_sv"]) if valid_w else None
    mn = min(valid_w, key=lambda r: r["_sv"]) if valid_w else None
    summary = {
        "count": len(vals),
        "scope_count": len(scope),
        "avg": round(sum(vals) / len(vals), 2) if vals else None,
        "median": round(statistics.median(vals), 2) if vals else None,
        "up": up, "down": down, "flat": len(vals) - up - down,
        "up_ratio": round(up / len(vals) * 100, 1) if vals else None,
        "max_item": {"name": mx["name"], "key": mx["key"], "val": mx["_sv"]} if mx else None,
        "min_item": {"name": mn["name"], "key": mn["key"], "val": mn["_sv"]} if mn else None,
        "total_amount": round(sum(r.get("amount") or 0 for r in scope), 2),
        "missing": len(scope) - len(valid_w),
    }
    wk_ret = "change" if (win == "1d" and not is_compare) else f"ret_{ref_n if is_compare else win_n}d"
    ret_valid = [r[wk_ret] for r in scope if r.get(wk_ret) is not None]
    summary["ret_up"] = sum(1 for v in ret_valid if v > 0)
    summary["ret_down"] = sum(1 for v in ret_valid if v < 0)
    summary["ret_avg"] = round(sum(ret_valid) / len(ret_valid), 2) if ret_valid else None
    summary["ret_median"] = round(statistics.median(ret_valid), 2) if ret_valid else None
    summary["m_avg"] = summary["avg"]
    summary["m_median"] = summary["median"]

    window_metrics.fill_current_percentile(scope, "_sv")

    if is_compare:
        good_top = sorted([r for r in scope if r.get("cw_val", {}).get(ref_ns) is not None],
                          key=lambda r: r["cw_val"][ref_ns], reverse=True)
    else:
        good_top = [r for r in sorted_valid(scope, "_sv", reverse=True) if r.get("_sv") is not None]
    top = good_top[:20]
    bottom = list(reversed(good_top[-20:]))

    window_stats = window_metrics.compute_window_stats(scope)

    detail = scope
    qs = (q or "").strip().lower()
    if qs:
        detail = [r for r in detail if qs in r["name"].lower() or qs in r["key"].lower()
                  or qs in r["code"].lower() or qs in r["category"].lower()
                  or any(qs in t.lower() for t in r["themes"])]
    rev = (order or "desc").lower() != "asc"
    detail_sorted = sorted_valid(detail, "_sv", reverse=rev)
    total_filtered = len(detail_sorted)
    ps = max(10, min(int(page_size or 50), 200))
    pg = max(1, int(page or 1))
    pages = max(1, (total_filtered + ps - 1) // ps)
    if pg > pages:
        pg = pages
    start = (pg - 1) * ps
    page_rows = detail_sorted[start:start + ps]

    cat_counts = {}
    theme_counts = {}
    for r in rows:
        if exclude_mb and r["category"] in ("货币", "债券"):
            continue
        cat_counts[r["category"]] = cat_counts.get(r["category"], 0) + 1
        if not category or category == "全部" or r["category"] == category:
            for t in r["themes"]:
                theme_counts[t] = theme_counts.get(t, 0) + 1

    valid_ths = [r["code"] for r in rows]
    wm_cached_n = sum(1 for c in valid_ths if c in wm_map)
    return {
        "source": "腾讯行情 + 腾讯前复权日K（ETF标签阈值单独校准）",
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "window": "compare" if is_compare else win,
        "ref_window": f"{ref_n}d",
        "res_short": sn, "res_long": ln, "cw_stage": cw_stage, "cmp_view": cmp_view,
        "universe_total": len(rows),
        "stale_skipped": stale_skipped,
        "sort": sk,
        "order": "asc" if not rev else "desc",
        "page": pg,
        "page_size": ps,
        "pages": pages,
        "filtered_total": total_filtered,
        "metric": mkey if has_trend else "change",
        "metric_defs": window_metrics.WINDOW_METRICS,
        "rank_labels": METRIC_RANK_LABELS.get(mkey, ("领涨", "领跌")) if has_trend else ["领涨", "领跌"],
        "wm_cached": wm_cached_n if has_trend else None,
        "quality": quality if has_trend else "all",
        "tag_counts": tag_counts,
        "cw_summary": cw_summary,
        "window_stats": window_stats,
        "cat_counts": cat_counts,
        "theme_counts": theme_counts,
        "theme_order": etf_data.THEME_ORDER,
        "summary": summary,
        "top": window_metrics.clean_public(top),
        "bottom": window_metrics.clean_public(bottom),
        "rows": window_metrics.clean_public(page_rows),
    }
