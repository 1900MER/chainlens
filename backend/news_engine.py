"""
个股消息面 / 财报解读引擎（本地规则，无需 LLM Key）

输入：公告标题 + note_type 编码 + 财报多期数据
输出：每条事件的「利好/利空/中性」方向、影响强度、解读文本；以及财报的营收/利润/现金流/偿债解读。

设计原则：
- 事件方向基于公告标题关键词 + note_type 编码双重判断，宁可标「中性」也不误导。
- 解读文本讲清「是什么 → 通常意味什么 → 需要留意什么」，承认多解，不构成投资建议。
- 财报解读基于同比增速的符号与量级，给出客观描述 + 关注点。
"""
import re

# 影响方向：bull 利好 / bear 利空 / neutral 中性
# 强度：high / mid / low

# note_type 编码前缀 → (方向, 强度, 类别)  用于标题关键词兜底
_TYPE_HINTS = {
    "001008003001": ("bear", "mid", "股权质押"),       # 质押
    "001008003002": ("bull", "mid", "解除质押"),       # 解除质押
    "001008014": ("bull", "mid", "股东承诺"),           # 不减持承诺等
    "0010080": ("neutral", "low", "公司事项"),
    "001008031": ("bull", "mid", "重大合同"),
    "001008006": ("bull", "mid", "对外投资/扩产"),
    "001001001": ("neutral", "mid", "定期报告"),
    "001001002": ("neutral", "mid", "定期报告"),
    "001011001": ("neutral", "low", "董事会/监事会"),
    "001041": ("neutral", "low", "投资者关系"),
    "001012": ("neutral", "low", "会计/治理"),
}

# 关键词规则：(正则, 方向, 强度, 类别, 解读补充)
# 顺序：越靠前优先级越高（用 first match）
_RULES = [
    # —— 明确利好 ——
    (r"中标|签订.*合同|重大合同|获得.*订单|中标通知书", "bull", "high", "重大合同",
     "订单落地带来确定性收入，金额与占营收比重是关键；需关注合同执行周期与履约能力。"),
    (r"增持|回购|股份回购", "bull", "mid", "增持回购",
     "产业资本或公司自身真金白银买入，通常传递对估值的信心；关注增持/回购金额与进度。"),
    (r"解除质押|解押", "bull", "mid", "解除质押",
     "质押股份解除，降低平仓与股权不稳定风险，属边际改善；关注剩余质押比例。"),
    (r"不减持|承诺.*锁定|自愿承诺", "bull", "mid", "股东承诺",
     "主要股东承诺不减持，短期缓解抛压；承诺期限到期后仍需跟踪。"),
    (r"业绩预增|净利润.*增长|扭亏|大幅增长|超预期", "bull", "high", "业绩预增",
     "业绩超预期反映了经营改善，但需区分主业增长与一次性损益（如政府补助、资产处置）。"),
    (r"扩产|增资|建设项目|投资额|新项目|投产|产能", "bull", "mid", "扩产投资",
     "扩产指向需求与成长预期，利好长期空间；但需评估资本开支压力、建设周期与行业供需是否会反转。"),
    (r"高送转|每10股|分红|派息|现金分红", "bull", "mid", "分红送转",
     "现金分红体现现金流与回报意愿；高送转更多是股本扩张信号，本身不创造价值。"),
    (r"获批|批准|许可证|资质|认证通过|注册申请", "bull", "mid", "资质获批",
     "获批打开业务或产品空间，影响取决于该资质的稀缺性与商业化节奏。"),
    (r"股权激励|员工持股", "bull", "mid", "股权激励",
     "绑定核心团队利益，行权条件往往隐含业绩目标；关注行权价与考核指标。"),
    (r"战略合作|框架协议|合作协议", "bull", "low", "战略合作",
     "框架性合作偏意向，落地金额和时间不确定，短期信号意义大于业绩贡献。"),
    (r"涨价|提价|价格上调", "bull", "mid", "产品涨价",
     "产品涨价直接改善毛利，需关注涨价可持续性与下游接受度。"),
    # —— 明确利空 ——
    (r"减持|拟减持|清仓式减持", "bear", "high", "股东减持",
     "股东减持增加供给、压制短期股价；关注减持比例、方式与是否清仓式减持。"),
    (r"质押|部分股份质押", "bear", "mid", "股权质押",
     "质押融资本身中性偏空，高比例质押在股价下跌时有平仓风险；关注质押比例与用途。"),
    (r"业绩预减|业绩下滑|净利润.*下降|亏损|由盈转亏|大幅减少", "bear", "high", "业绩预减",
     "业绩下滑反映经营承压，需判断是行业性还是公司个体因素、是否一次性。"),
    (r"立案|调查|处罚|违规|警示函|监管", "bear", "high", "监管处罚",
     "监管事项带来合规与声誉风险，结果存在不确定性，需跟踪后续进展。"),
    (r"诉讼|仲裁|冻结|查封", "bear", "mid", "诉讼冻结",
     "诉讼或资产冻结可能带来损失，影响取决于金额与胜诉概率。"),
    (r"解禁|限售股.*上市流通", "bear", "mid", "限售解禁",
     "解禁增加可流通筹码，形成潜在抛压；实际影响看解禁规模、股东成本与减持意愿。"),
    (r"坏账|减值|计提.*损失|资产减值", "bear", "mid", "资产减值",
     "减值拖累当期利润，也反映资产质量压力；关注是一次性出清还是持续发生。"),
    (r"退市风险|\*ST|被实施其他风险警示", "bear", "high", "风险警示",
     "风险警示属于重大负面，涉及交易规则变化，需高度谨慎。"),
    (r"终止|中止|撤回|失败|取消", "bear", "low", "事项终止",
     "在研项目/合作/发行等终止通常偏空，具体影响看事项本身的重要性。"),
    # —— 中性/信息类 ——
    (r"季度报告|半年度报告|年度报告|业绩报告|报告摘要", "neutral", "mid", "定期报告",
     "定期报告披露经营全貌，方向取决于报告内的营收、利润与现金流数据，需结合财报解读看。"),
    (r"投资者关系|调研|活动记录表", "neutral", "low", "投资者关系",
     "调研纪要反映市场关注点，内容本身不含直接利好利空，关注管理层对景气与产能的表述。"),
    (r"董事会|监事会|股东大会|会议决议", "neutral", "low", "公司治理",
     "常规治理公告，方向看具体决议事项。"),
    (r"会计政策|会计师事务所|审计", "neutral", "low", "会计治理",
     "会计政策变更多为合规调整，关注是否影响利润确认口径。"),
    (r"异常波动|股票交易异常", "neutral", "mid", "交易异动",
     "交易异动公告多为提示性，公司常表示「无应披露未披露信息」，方向需结合异动原因看。"),
    (r"资金占用|关联资金往来", "neutral", "low", "关联往来",
     "关联资金往来需关注是否构成资金占用及规范性。"),
]


def _type_fallback(note_type: str):
    """按 note_type 编码前缀匹配，(方向,强度,类别) 或 None。"""
    nt = (note_type or "").strip()
    if not nt:
        return None
    # 长编码优先
    for prefix in sorted(_TYPE_HINTS.keys(), key=len, reverse=True):
        if nt.startswith(prefix):
            return _TYPE_HINTS[prefix]
    return None


def classify_event(title: str, note_type: str = "") -> dict:
    """对单条公告/新闻给出方向与解读。"""
    title = (title or "").strip()
    direction, strength, category, note = "neutral", "low", "其他", "一般性公告，未见明确方向信号，需结合具体内容判断。"
    matched = False
    for pattern, d, s, cat, extra in _RULES:
        try:
            hit = re.search(pattern, title)
        except re.error:
            hit = None
        if hit:
            direction, strength, category, note = d, s, cat, extra
            matched = True
            break
    if not matched:
        fb = _type_fallback(note_type)
        if fb:
            direction, strength, category = fb
            note = "按公告类型归类，具体方向需结合公告正文判断。"
    label = {"bull": "利好", "bear": "利空", "neutral": "中性"}[direction]
    return {
        "direction": direction,
        "label": label,
        "strength": strength,
        "category": category,
        "interpretation": note,
    }


def _to_f(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except (ValueError, TypeError):
        return None


def _fmt_money(v):
    if v is None:
        return "—"
    absv = abs(v)
    if absv >= 1e8:
        return f"{v / 1e8:.2f}亿"
    if absv >= 1e4:
        return f"{v / 1e4:.2f}万"
    return f"{v:.0f}"


def _metric_reading(key, v):
    """返回 (status, tone, meaning)。tone: good / warn / bad / neutral。"""
    if v is None:
        return "数据缺失", "neutral", "暂无可比数据。"
    v = float(v)

    if key == "revenue_yoy":
        if v > 30:
            return "高增长", "good", "收入处于高速扩张期，关注订单持续性与产能匹配。"
        if v >= 10:
            return "较快增长", "good", "收入保持较快增长，成长性较好。"
        if v >= 0:
            return "平稳", "neutral", "收入增长平稳，需看利润与现金流是否同步改善。"
        if v >= -10:
            return "小幅下滑", "warn", "收入小幅收缩，需关注行业景气与份额变化。"
        return "明显下滑", "bad", "收入明显下滑，经营压力较大。"

    if key == "profit_yoy":
        if v > 50:
            return "高增长", "good", "利润高速增长，需辨别是否含低基数或非经常性损益。"
        if v >= 15:
            return "较快增长", "good", "利润增长较快，盈利释放较好。"
        if v >= 0:
            return "平稳", "neutral", "利润增长平稳。"
        if v >= -20:
            return "下滑", "warn", "利润下滑，需关注成本费用与毛利率变化。"
        return "明显下滑", "bad", "利润明显下滑，盈利承压。"

    if key in ("gross_margin", "销售毛利率"):
        if v > 50:
            return "高毛利", "good", "毛利率高，产品附加值或壁垒较强。"
        if v >= 30:
            return "较高", "good", "毛利率较高，成本与定价能力较好。"
        if v >= 15:
            return "中等", "neutral", "毛利率中等，属多数制造业常见区间。"
        if v >= 0:
            return "偏低", "warn", "毛利率偏低，对成本波动较敏感。"
        return "毛利为负", "bad", "主营业务成本倒挂。"

    if key in ("net_margin", "销售净利率"):
        if v > 20:
            return "优秀", "good", "净利率优秀，费用控制与盈利转化较好。"
        if v >= 10:
            return "良好", "good", "净利率良好。"
        if v >= 5:
            return "一般", "neutral", "净利率一般，成本或费用侵蚀较多。"
        if v >= 0:
            return "偏薄", "warn", "净利率偏薄，盈利缓冲有限。"
        return "亏损", "bad", "净利率为负，处于亏损状态。"

    if key in ("roe", "净资产收益率ROE", "扣非ROE"):
        if v > 15:
            return "优秀", "good", "ROE 优秀，股东资本回报高。"
        if v >= 8:
            return "良好", "good", "ROE 良好。"
        if v >= 3:
            return "偏弱", "warn", "ROE 偏弱，资本回报一般。"
        if v >= 0:
            return "很低", "warn", "ROE 很低，盈利能力偏弱。"
        return "负回报", "bad", "ROE 为负，股东资本回报为负。"

    if key in ("debt_ratio", "资产负债率"):
        if v < 30:
            return "低杠杆", "good", "资产负债率低，财务杠杆保守。"
        if v < 50:
            return "稳健", "good", "资产负债率稳健。"
        if v < 65:
            return "偏高", "warn", "资产负债率偏高，关注偿债与利息压力。"
        return "高杠杆", "bad", "资产负债率较高，财务风险需重点跟踪。"

    if key == "ocf":
        if v > 0:
            return "为正", "good", "经营现金流净额为正，主业具备造血能力。"
        return "为负", "bad", "经营现金流净额为负，需关注回款与营运资金占用。"

    if key in ("ocf_ratio", "净利润现金含量"):
        if v >= 1.2:
            return "含金量高", "good", "净现比大于1，利润含金量高，回款较好。"
        if v >= 0.8:
            return "基本匹配", "good", "净现比接近1，利润与现金流基本匹配。"
        if v >= 0:
            return "偏低", "warn", "净现比偏低，利润尚未充分转化为现金。"
        return "背离", "bad", "经营现金流与利润方向相反，需核查应收与存货。"

    if key == "rd_ratio":
        if v > 10:
            return "高投入", "good", "研发费用率较高，重视技术投入，但短期利润承压。"
        if v >= 5:
            return "较高", "good", "研发投入较高。"
        if v >= 2:
            return "适中", "neutral", "研发投入适中。"
        return "较低", "neutral", "研发投入较低，需结合行业技术密集度判断。"

    if key == "pe_ttm":
        if v <= 0:
            return "失效", "warn", "PE为负或失效（亏损），需改用PS/PB及扭亏进度评估。"
        if v < 15:
            return "偏低", "good", "PE偏低，估值相对便宜（需结合行业与成长性）。"
        if v < 30:
            return "合理", "neutral", "PE处于合理区间。"
        if v < 50:
            return "偏高", "warn", "PE偏高，需要增长来消化估值。"
        return "很高", "bad", "PE很高，估值对成长预期依赖较大。"

    if key == "pb":
        if v <= 0:
            return "失效", "warn", "PB为负，净资产为负或数据异常。"
        if v < 1:
            return "破净", "neutral", "PB低于1，接近或低于净资产。"
        if v < 3:
            return "合理", "neutral", "PB处于合理区间。"
        if v < 6:
            return "偏高", "warn", "PB偏高。"
        return "很高", "bad", "PB很高，市场给予较高溢价。"

    if key == "ps_ttm":
        if v <= 0:
            return "失效", "warn", "PS异常，暂不可用。"
        if v < 2:
            return "偏低", "good", "PS偏低。"
        if v < 5:
            return "合理", "neutral", "PS处于合理区间。"
        if v < 10:
            return "偏高", "warn", "PS偏高，需关注收入质量与利润率。"
        return "很高", "bad", "PS很高，估值对收入增长预期依赖大。"

    if key == "pcf_ttm":
        if v <= 0:
            return "失效", "warn", "PCF为负或失效，经营现金流为负。"
        if v < 15:
            return "偏低", "good", "PCF偏低，现金流估值有吸引力。"
        if v < 30:
            return "合理", "neutral", "PCF处于合理区间。"
        if v < 60:
            return "偏高", "warn", "PCF偏高。"
        return "很高", "bad", "PCF很高，现金流对估值支撑偏弱。"

    if key in ("current_ratio", "流动比率"):
        if v < 1:
            return "紧张", "bad", "流动比率低于1，短期偿债压力较大。"
        if v < 1.5:
            return "偏紧", "warn", "流动比率偏紧。"
        if v < 2:
            return "合理", "good", "流动比率合理，短期偿债能力尚可。"
        return "充裕", "good", "流动比率充裕，短期偿债能力较强。"

    if key in ("quick_ratio", "速动比率"):
        if v < 0.8:
            return "偏紧", "bad", "速动比率偏低，依赖存货变现。"
        if v < 1.2:
            return "一般", "warn", "速动比率一般。"
        return "充裕", "good", "速动比率充裕，变现能力较好。"

    if key in ("inventory_turnover", "存货周转率"):
        if v < 1:
            return "偏慢", "warn", "存货周转偏慢，关注库存积压。"
        if v < 3:
            return "一般", "neutral", "存货周转一般。"
        return "较快", "good", "存货周转较快，运营效率较好。"

    if key in ("total_assets_turnover", "总资产周转率"):
        if v < 0.3:
            return "偏低", "warn", "总资产周转偏慢，资产使用效率有待提升。"
        if v < 0.8:
            return "一般", "neutral", "总资产周转一般。"
        return "较高", "good", "总资产周转较高，资产使用效率较好。"

    if key in ("interest_coverage", "已获利息倍数"):
        if v < 1.5:
            return "覆盖不足", "bad", "利息保障倍数偏低，偿息压力较大。"
        if v < 3:
            return "偏紧", "warn", "利息保障倍数偏紧。"
        return "充足", "good", "利息保障倍数充足。"

    if key == "cash_ratio":
        if v < 20:
            return "偏低", "warn", "现金比率偏低。"
        if v < 50:
            return "一般", "neutral", "现金比率一般。"
        return "充裕", "good", "现金比率充裕。"

    if key in ("total_assets_net_ratio", "总资产收益率"):
        if v < 0:
            return "负回报", "bad", "总资产收益率为负。"
        if v < 2:
            return "偏低", "warn", "总资产收益率偏低。"
        if v < 5:
            return "一般", "neutral", "总资产收益率一般。"
        return "良好", "good", "总资产收益率良好。"

    if key in ("operating_profit_yoy", "营业利润同比增长率"):
        if v > 30:
            return "高增长", "good", "营业利润高速增长。"
        if v >= 10:
            return "较快增长", "good", "营业利润较快增长。"
        if v >= 0:
            return "平稳", "neutral", "营业利润平稳。"
        return "下滑", "warn", "营业利润下滑。"

    if key == "total_assets_growth":
        if v > 20:
            return "扩张较快", "neutral", "总资产扩张较快，关注新增资产的回报。"
        if v >= 0:
            return "平稳", "neutral", "总资产规模平稳。"
        return "收缩", "warn", "总资产规模收缩。"

    if key in ("ocf_to_revenue", "operating_cash_flow_net_divide_income"):
        if v < 0:
            return "为负", "bad", "经营现金流/营收为负，现金创造能力弱。"
        if v < 5:
            return "偏低", "warn", "经营现金流/营收偏低。"
        if v < 15:
            return "一般", "neutral", "经营现金流/营收一般。"
        return "良好", "good", "经营现金流/营收较好。"

    if key in ("cash_meet_invest_ratio", "现金满足投资比率"):
        if v < 0.5:
            return "不足", "warn", "经营现金流对资本开支的覆盖不足。"
        if v < 1:
            return "一般", "neutral", "经营现金流对投资覆盖一般。"
        return "充足", "good", "经营现金流可较好覆盖投资支出。"

    if key == "long_term_debt_equity_ratio":
        if v < 30:
            return "较低", "good", "长期负债权益比较低。"
        if v < 80:
            return "中等", "neutral", "长期负债权益比中等。"
        return "偏高", "warn", "长期负债权益比偏高。"

    if key == "cash_operating_index":
        if v >= 1:
            return "健康", "good", "经营现金指数高于1，现金流对利润覆盖较好。"
        if v >= 0:
            return "一般", "neutral", "经营现金指数一般。"
        return "背离", "warn", "经营现金指数为负，现金流与利润背离。"

    if key == "net_profit_cash_growth":
        if v > 0:
            return "增长", "good", "经营现金流净额同比增长。"
        return "下降", "warn", "经营现金流净额同比下降。"

    if key == "change":
        if v > 0:
            return "上涨", "good", "当日上涨。"
        if v < 0:
            return "下跌", "bad", "当日下跌。"
        return "平盘", "neutral", "当日平盘。"

    if key == "turnover":
        if v < 1:
            return "清淡", "neutral", "换手率偏低，交投清淡。"
        if v < 5:
            return "适中", "neutral", "换手率适中。"
        if v < 15:
            return "活跃", "warn", "换手率较高，交投活跃。"
        return "过热", "bad", "换手率很高，短线博弈激烈。"

    if key == "volume_ratio":
        if v < 0.8:
            return "缩量", "neutral", "量比低于1，成交缩量。"
        if v < 1.5:
            return "平稳", "neutral", "量能平稳。"
        if v < 3:
            return "放量", "good", "量比放大，资金关注度提升。"
        return "显著放量", "warn", "量比显著放大，波动可能加剧。"

    if key == "amplitude":
        if v < 2:
            return "窄幅", "neutral", "振幅较小。"
        if v < 5:
            return "正常", "neutral", "振幅正常。"
        if v < 9:
            return "较大", "warn", "振幅较大，分歧明显。"
        return "剧烈", "bad", "振幅剧烈，波动风险高。"

    return "—", "neutral", ""


def read_metric(key, v):
    """公开的指标现状解读：返回 (status, tone, meaning)。"""
    return _metric_reading(key, v)


def describe_indicator(label, value):
    """给五类财务指标补充定义与现状解读。"""
    v = _to_f(value)
    key_map = {
        "营业收入同比增长率": "revenue_yoy",
        "归母净利润同比增长率": "profit_yoy",
        "营业利润同比增长率": "operating_profit_yoy",
        "总资产增长率": "total_assets_growth",
        "销售毛利率": "gross_margin",
        "销售净利率": "net_margin",
        "总资产收益率": "total_assets_net_ratio",
        "扣非ROE": "roe",
        "净资产收益率ROE": "roe",
        "流动比率": "current_ratio",
        "速动比率": "quick_ratio",
        "资产负债率": "debt_ratio",
        "现金比率": "cash_ratio",
        "已获利息倍数": "interest_coverage",
        "总资产周转率": "total_assets_turnover",
        "存货周转率": "inventory_turnover",
        "净利润现金含量": "ocf_ratio",
        "现金流净额增长率": "net_profit_cash_growth",
        "长期负债权益比": "long_term_debt_equity_ratio",
        "流动资产周转率": "total_assets_turnover",
        "应收账款周转率": "inventory_turnover",
        "经营现金指数": "cash_operating_index",
        "经营现金流/营收": "ocf_to_revenue",
        "现金满足投资比率": "cash_meet_invest_ratio",
    }
    desc_map = {
        "营业收入同比增长率": "营业收入同比增速，衡量业务扩张速度。",
        "归母净利润同比增长率": "归母净利润同比增速，衡量股东利润的增长。",
        "营业利润同比增长率": "营业利润同比增速，反映主业盈利变化。",
        "总资产增长率": "总资产同比增速，反映扩张节奏。",
        "销售毛利率": "（营收-营业成本）/营收，衡量产品附加值与定价能力。",
        "销售净利率": "净利润/营收，衡量最终盈利转化效率。",
        "总资产收益率": "净利润/总资产，衡量资产创造利润的效率。",
        "扣非ROE": "扣除非经常性损益后的净资产收益率，更贴近主业回报。",
        "净资产收益率ROE": "归母净利润/净资产，衡量股东资本的回报率。",
        "流动比率": "流动资产/流动负债，衡量短期偿债能力。",
        "速动比率": "（流动资产-存货）/流动负债，衡量快速变现偿债能力。",
        "资产负债率": "总负债/总资产，衡量财务杠杆与偿债压力。",
        "现金比率": "现金及等价物/流动负债，衡量即时偿债能力。",
        "已获利息倍数": "营业利润/利息费用，衡量付息能力。",
        "总资产周转率": "营收/总资产，衡量资产使用效率。",
        "存货周转率": "营业成本/平均存货，衡量库存周转速度。",
        "净利润现金含量": "经营现金流净额/净利润，衡量利润的现金含金量。",
        "现金流净额增长率": "经营现金流净额同比增速。",
        "长期负债权益比": "长期负债/股东权益，衡量长期资本结构。",
        "流动资产周转率": "营收/流动资产，衡量流动资产使用效率。",
        "应收账款周转率": "营收/应收账款，衡量回款速度。",
        "经营现金指数": "经营现金流与利润的匹配程度，越接近或高于1越健康。",
        "经营现金流/营收": "经营现金流净额/营业收入，衡量收入转化为现金的能力。",
        "现金满足投资比率": "经营现金流对资本开支的覆盖程度。",
    }
    key = key_map.get(label)
    status, tone, meaning = _metric_reading(key, v) if key else ("—", "neutral", "")
    return {"desc": desc_map.get(label, "同花顺财务指标，反映公司经营质量的一个侧面。"),
            "status": status, "tone": tone, "meaning": meaning}


def enrich_groups(groups):
    """给五类财务指标逐项补充定义与现状解读。"""
    out = []
    for g in groups or []:
        ng = dict(g)
        inds = []
        for it in g.get("indicators") or []:
            ni = dict(it)
            ni.update(describe_indicator(ni.get("label"), ni.get("value")))
            inds.append(ni)
        ng["indicators"] = inds
        out.append(ng)
    return out


def interpret_financials(income: list, balance: list, cashflow: list,
                         valuation: dict = None, groups: list = None) -> dict:
    """基于多期财报（按 period_end 降序，index0 为最新）生成解读卡片。

    每张卡片包含：value/yoy/delta_pp（数值）、desc（指标定义）、meaning（当前值意味着什么）、
    status/tone（状态与倾向）。同时生成估值解读 valuation_cards 与综合判断 overall。
    """
    valuation = valuation or {}
    groups = groups or []

    def val(rows, key, idx=0):
        if not rows or idx >= len(rows):
            return None
        return rows[idx].get(key)

    def pct(a, b):
        a, b = _to_f(a), _to_f(b)
        if a is None or b is None or b == 0:
            return None
        return (a - b) / abs(b) * 100

    def gval(label):
        for g in groups:
            for it in g.get("indicators") or []:
                if it.get("label") == label:
                    return _to_f(it.get("value"))
        return None

    rev = _to_f(val(income, "operating_income"))
    rev_prev = _to_f(val(income, "operating_income", 1))
    np = _to_f(val(income, "parent_holder_net_profit"))
    np_prev = _to_f(val(income, "parent_holder_net_profit", 1))
    net_profit = _to_f(val(income, "net_profit"))
    eps = _to_f(val(income, "basic_eps"))
    costs = _to_f(val(income, "operating_costs"))
    costs_prev = _to_f(val(income, "operating_costs", 1))
    rd_exp = _to_f(val(income, "research_and_development_expenses"))
    rev_yoy = pct(rev, rev_prev)
    np_yoy = pct(np, np_prev)

    gross = ((rev - costs) / rev * 100) if (rev and costs is not None and rev != 0) else None
    gross_prev = ((rev_prev - costs_prev) / rev_prev * 100) if (rev_prev and costs_prev is not None and rev_prev != 0) else None
    net_margin = (net_profit / rev * 100) if (rev and net_profit is not None and rev != 0) else None
    net_profit_prev = _to_f(val(income, "net_profit", 1))
    net_margin_prev = (net_profit_prev / rev_prev * 100) if (rev_prev and net_profit_prev is not None and rev_prev != 0) else None

    assets = _to_f(val(balance, "assets_total"))
    debt = _to_f(val(balance, "total_debt"))
    cash = _to_f(val(balance, "cash"))
    equity = _to_f(val(balance, "holder_equity_total"))
    equity_prev = _to_f(val(balance, "holder_equity_total", 1))
    debt_ratio = (debt / assets * 100) if (assets and debt is not None and assets != 0) else None
    avg_equity = (equity + equity_prev) / 2 if (equity is not None and equity_prev is not None) else equity
    roe = (np / avg_equity * 100) if (np is not None and avg_equity and avg_equity > 0) else None
    rd_ratio = (rd_exp / rev * 100) if (rev and rd_exp is not None and rev != 0) else None

    ocf = _to_f(val(cashflow, "act_cash_flow_net"))
    ocf_prev = _to_f(val(cashflow, "act_cash_flow_net", 1))
    capex = _to_f(val(cashflow, "pay_fixed_assets_etc_cash"))
    ocf_ratio = (ocf / net_profit) if (ocf is not None and net_profit and net_profit > 0) else None

    def card(key, label, value, yoy, desc, reading_key, reading_val, extra="", delta_pp=None):
        status, tone, base = _metric_reading(reading_key, reading_val)
        c = {
            "key": key, "label": label, "value": value, "yoy": yoy,
            "delta_pp": delta_pp, "desc": desc, "status": status, "tone": tone,
            "meaning": extra + base, "text": extra + base,
        }
        return c

    cards = []
    if rev is not None:
        extra = f"最新营收 {_fmt_money(rev)}"
        extra += f"，同比 {rev_yoy:+.1f}%。" if rev_yoy is not None else "。"
        cards.append(card("revenue", "营业收入", _fmt_money(rev), rev_yoy,
                          "营业收入是企业销售规模，是成长与市场份额的基础。",
                          "revenue_yoy", rev_yoy, extra))
    if np is not None:
        extra = f"归母净利润 {_fmt_money(np)}"
        extra += f"，同比 {np_yoy:+.1f}%。" if np_yoy is not None else "。"
        if np_yoy is not None and rev_yoy is not None:
            if np_yoy > rev_yoy + 5:
                extra += "利润增速快于营收，盈利改善或成本管控见效。"
            elif np_yoy < rev_yoy - 5:
                extra += "利润增速落后于营收，需关注成本费用压力。"
        cards.append(card("profit", "归母净利润", _fmt_money(np), np_yoy,
                          "归属于母公司股东的净利润，是股东可享有的利润。",
                          "profit_yoy", np_yoy, extra))
    if gross is not None:
        dpp = (gross - gross_prev) if gross_prev is not None else None
        extra = f"毛利率 {gross:.1f}%"
        extra += f"，较上期 {dpp:+.1f} 个百分点。" if dpp is not None else "。"
        cards.append(card("gross_margin", "毛利率", f"{gross:.1f}%", None,
                          "（营收-营业成本）/营收，衡量产品附加值与定价能力。",
                          "gross_margin", gross, extra, dpp))
    if net_margin is not None:
        dpp = (net_margin - net_margin_prev) if net_margin_prev is not None else None
        extra = f"净利率 {net_margin:.1f}%"
        extra += f"，较上期 {dpp:+.1f} 个百分点。" if dpp is not None else "。"
        cards.append(card("net_margin", "净利率", f"{net_margin:.1f}%", None,
                          "净利润/营收，衡量最终盈利转化效率。",
                          "net_margin", net_margin, extra, dpp))
    if roe is not None:
        extra = f"ROE 约 {roe:.1f}%，"
        cards.append(card("roe", "ROE", f"{roe:.1f}%", None,
                          "归母净利润/平均净资产，衡量股东资本的回报率。",
                          "roe", roe, extra))
    if debt_ratio is not None:
        extra = f"资产负债率 {debt_ratio:.1f}%，货币资金 {_fmt_money(cash)}。"
        cards.append(card("debt", "资产负债率", f"{debt_ratio:.1f}%", None,
                          "总负债/总资产，衡量财务杠杆与偿债压力。",
                          "debt_ratio", debt_ratio, extra))
    if ocf is not None:
        extra = f"经营现金流净额 {_fmt_money(ocf)}"
        if capex is not None:
            extra += f"，资本开支 {_fmt_money(capex)}"
        extra += "。"
        if ocf_ratio is not None:
            extra += f"净现比 {ocf_ratio:.2f}。"
        cards.append(card("cashflow", "经营现金流", _fmt_money(ocf), None,
                          "经营活动产生的现金流净额，衡量主业造血能力。",
                          "ocf", ocf, extra))
    if ocf_ratio is not None:
        cards.append(card("ocf_ratio", "净现比", f"{ocf_ratio:.2f}", None,
                          "经营现金流净额/净利润，衡量利润的现金含金量。",
                          "ocf_ratio", ocf_ratio, f"净现比 {ocf_ratio:.2f}，"))
    if rd_ratio is not None:
        cards.append(card("rd_ratio", "研发费用率", f"{rd_ratio:.1f}%", None,
                          "研发费用/营收，衡量技术投入强度。",
                          "rd_ratio", rd_ratio, f"研发费用率 {rd_ratio:.1f}%，"))
    for key, label, desc in [
        ("current_ratio", "流动比率", "流动资产/流动负债，衡量短期偿债能力。"),
        ("quick_ratio", "速动比率", "（流动资产-存货）/流动负债，衡量快速变现偿债能力。"),
        ("interest_coverage", "已获利息倍数", "营业利润/利息费用，衡量付息能力。"),
    ]:
        gv = gval(label)
        if gv is not None:
            cards.append(card(key, label, f"{gv:.2f}", None, desc, key, gv, f"{label} {gv:.2f}，"))

    # 估值解读
    valuation_cards = []
    for key, label, desc in [
        ("pe_ttm", "PE(TTM)", "滚动市盈率，股价/近四季每股收益；亏损时失效。"),
        ("pb", "PB", "市净率，股价/每股净资产。"),
        ("ps_ttm", "PS(TTM)", "滚动市销率，总市值/近四季营收。"),
        ("pcf_ttm", "PCF(TTM)", "滚动市现率，总市值/近四季经营现金流。"),
    ]:
        v = _to_f(valuation.get(key))
        status, tone, base = _metric_reading(key, v)
        meaning = (f"{label} {v:.2f}，" if v is not None else f"{label} 暂无数据，") + base
        valuation_cards.append({
            "key": key, "label": label, "value": v,
            "desc": desc, "meaning": meaning, "text": meaning,
            "status": status, "tone": tone,
        })

    # 综合结论：从成长、盈利、现金、杠杆、估值五个维度拼出一句现状判断
    parts = []
    if rev_yoy is not None:
        parts.append(f"营收同比 {rev_yoy:+.1f}%")
    if np_yoy is not None:
        parts.append(f"归母净利同比 {np_yoy:+.1f}%")
    if roe is not None:
        parts.append(f"ROE {roe:.1f}%")
    if gross is not None:
        parts.append(f"毛利率 {gross:.1f}%")
    if debt_ratio is not None:
        parts.append(f"资产负债率 {debt_ratio:.1f}%")
    if ocf is not None:
        parts.append(f"经营现金流 {_fmt_money(ocf)}")
    facts = "、".join(parts)

    traits = []
    if rev_yoy is not None and rev_yoy >= 10 and ((net_margin is not None and net_margin < 5) or (roe is not None and roe < 3)):
        traits.append("增收不增利、盈利转化偏弱")
    elif rev_yoy is not None and rev_yoy >= 10 and (np_yoy is not None and np_yoy > 15):
        traits.append("成长与利润同步改善")
    elif rev_yoy is not None and rev_yoy < 0:
        traits.append("收入端承压")
    if ocf is not None and ocf < 0:
        traits.append("经营现金流为负、造血偏弱")
    elif ocf_ratio is not None and ocf_ratio >= 1:
        traits.append("利润现金含量较好")
    if debt_ratio is not None and debt_ratio >= 65:
        traits.append("杠杆偏高")
    if roe is not None and roe >= 8:
        traits.append("资本回报良好")
    pe = _to_f(valuation.get("pe_ttm"))
    if pe is not None and (pe > 50 or pe <= 0):
        traits.append("估值对成长预期依赖较大")
    if not traits:
        traits.append("指标整体中性、分化不明显")
    overall = (f"{facts}。整体看，{('、'.join(traits))}。" if facts else "暂无足够财报数据形成综合判断。")

    return {"cards": cards, "valuation_cards": valuation_cards,
            "overall": overall, "periods": len(income)}
