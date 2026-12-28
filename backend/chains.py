"""
ChainLens · 产业链知识库（核心资产，可扩展）

结构：产业链 → 环节(上/中/下游) → 关联同花顺板块名 + 关键龙头公司
- boards: 同花顺行业/概念板块名称（运行时从 board_catalog.json 解析成 .TI 代码，再拉成分股与行情）
- leaders: 环节内公认的关键公司（手工梳理，含定位说明），用于回答"这个环节谁最重要"

说明：产业链的"上中下游结构"是同花顺扁平板块所没有的，由本知识库补充。
新增产业链只需往 CHAINS 里追加一条，前端/接口自动生效。
"""

CHAINS = [
    {
        "id": "semiconductor", "name": "半导体/芯片", "icon": "🔌",
        "summary": "材料/设备→制造→封测→设计应用的硬科技主线",
        "nodes": [
            {"id": "semi_mat", "name": "上游·材料", "boards": ["半导体材料", "电子化学品"],
             "leaders": [
                 {"code": "688126.SH", "name": "沪硅产业", "note": "大硅片龙头"},
                 {"code": "603986.SH", "name": "兆易创新", "note": "存储+MCU"},
                 {"code": "002428.SZ", "name": "云南锗业", "note": "锗材料/磷化铟衬底"},
             ]},
            {"id": "semi_equip", "name": "上游·设备", "boards": ["半导体设备"],
             "leaders": [
                 {"code": "002371.SZ", "name": "北方华创", "note": "平台型设备龙头"},
                 {"code": "688012.SH", "name": "中微公司", "note": "刻蚀设备"},
             ]},
            {"id": "semi_foundry", "name": "中游·制造", "boards": ["集成电路制造"],
             "leaders": [
                 {"code": "688981.SH", "name": "中芯国际", "note": "晶圆代工龙头"},
                 {"code": "688347.SH", "name": "华虹公司", "note": "特色工艺代工"},
             ]},
            {"id": "semi_pack", "name": "中游·封测", "boards": ["集成电路封测"],
             "leaders": [
                 {"code": "600584.SH", "name": "长电科技", "note": "封测龙头"},
                 {"code": "002156.SZ", "name": "通富微电", "note": "先进封装"},
             ]},
            {"id": "semi_design", "name": "下游·设计/器件", "boards": ["半导体", "分立器件"],
             "leaders": [
                 {"code": "603501.SH", "name": "韦尔股份", "note": "CIS 图像传感器"},
                 {"code": "300373.SZ", "name": "扬杰科技", "note": "功率半导体"},
             ]},
        ],
    },
    {
        "id": "photovoltaic", "name": "光伏", "icon": "☀️",
        "summary": "硅料硅片→电池组件→辅材/设备→电站",
        "nodes": [
            {"id": "pv_cell", "name": "中游·电池组件", "boards": ["光伏电池组件"],
             "leaders": [
                 {"code": "601012.SH", "name": "隆基绿能", "note": "一体化组件龙头"},
                 {"code": "002459.SZ", "name": "晶澳科技", "note": "组件出货领先"},
             ]},
            {"id": "pv_aux", "name": "中游·辅材", "boards": ["光伏辅材"],
             "leaders": [
                 {"code": "601865.SH", "name": "福莱特", "note": "光伏玻璃"},
                 {"code": "603806.SH", "name": "福斯特", "note": "光伏胶膜龙头"},
             ]},
            {"id": "pv_equip", "name": "上游·设备", "boards": ["光伏设备", "光伏加工设备"],
             "leaders": [
                 {"code": "300751.SZ", "name": "迈为股份", "note": "HJT 设备"},
                 {"code": "300724.SZ", "name": "捷佳伟创", "note": "电池片设备"},
             ]},
            {"id": "pv_inv", "name": "下游·逆变器/电站", "boards": ["光伏概念"],
             "leaders": [
                 {"code": "300274.SZ", "name": "阳光电源", "note": "逆变器+储能"},
             ]},
        ],
    },
    {
        "id": "ev_battery", "name": "新能源车/锂电", "icon": "🔋",
        "summary": "锂资源→电池→设备→整车",
        "nodes": [
            {"id": "ev_li", "name": "上游·锂资源", "boards": ["锂", "盐湖提锂"],
             "leaders": [
                 {"code": "002466.SZ", "name": "天齐锂业", "note": "锂资源龙头"},
                 {"code": "002460.SZ", "name": "赣锋锂业", "note": "锂盐一体化"},
             ]},
            {"id": "ev_bat", "name": "中游·电池", "boards": ["锂电池"],
             "leaders": [
                 {"code": "300750.SZ", "name": "宁德时代", "note": "动力电池全球龙头"},
                 {"code": "300014.SZ", "name": "亿纬锂能", "note": "动力+储能"},
             ]},
            {"id": "ev_equip", "name": "中游·设备", "boards": ["锂电专用设备"],
             "leaders": [
                 {"code": "300450.SZ", "name": "先导智能", "note": "锂电设备龙头"},
             ]},
            {"id": "ev_car", "name": "下游·整车", "boards": ["新能源汽车"],
             "leaders": [
                 {"code": "002594.SZ", "name": "比亚迪", "note": "新能源整车龙头"},
             ]},
        ],
    },
    {
        "id": "nonferrous", "name": "有色/小金属", "icon": "⛏️",
        "summary": "小金属/稀土→新材料→下游应用",
        "nodes": [
            {"id": "nm_minor", "name": "上游·小金属", "boards": ["小金属", "其他小金属", "小金属概念"],
             "leaders": [
                 {"code": "002428.SZ", "name": "云南锗业", "note": "锗产业链龙头"},
                 {"code": "600111.SH", "name": "北方稀土", "note": "轻稀土龙头"},
             ]},
            {"id": "nm_magnet", "name": "中游·磁材/新材料", "boards": ["稀土永磁", "磁性材料", "金属新材料"],
             "leaders": [
                 {"code": "000970.SZ", "name": "中科三环", "note": "钕铁硼磁材"},
                 {"code": "300748.SZ", "name": "金力永磁", "note": "高性能磁材"},
             ]},
        ],
    },
    {
        "id": "consumer_elec", "name": "消费电子/果链", "icon": "📱",
        "summary": "零部件→光学→整机组装",
        "nodes": [
            {"id": "ce_parts", "name": "上游·零部件", "boards": ["消费电子零部件及组装"],
             "leaders": [
                 {"code": "002475.SZ", "name": "立讯精密", "note": "果链组装龙头"},
                 {"code": "002384.SZ", "name": "东山精密", "note": "PCB+精密制造"},
             ]},
            {"id": "ce_optics", "name": "中游·光学", "boards": ["光学光电子", "光学元件"],
             "leaders": [
                 {"code": "002273.SZ", "name": "水晶光电", "note": "光学元器件"},
                 {"code": "300433.SZ", "name": "蓝思科技", "note": "盖板玻璃"},
             ]},
            {"id": "ce_brand", "name": "下游·整机", "boards": ["品牌消费电子", "消费电子"],
             "leaders": [
                 {"code": "601138.SH", "name": "工业富联", "note": "整机组装+服务器"},
                 {"code": "002241.SZ", "name": "歌尔股份", "note": "声光电+VR"},
             ]},
        ],
    },
    {
        "id": "military", "name": "军工", "icon": "🛡️",
        "summary": "军工电子→信息化→整机装备",
        "nodes": [
            {"id": "mil_elec", "name": "上游·军工电子", "boards": ["军工电子"],
             "leaders": [
                 {"code": "002179.SZ", "name": "中航光电", "note": "军用连接器"},
                 {"code": "000733.SZ", "name": "振华科技", "note": "军工电子元器件"},
             ]},
            {"id": "mil_info", "name": "中游·信息化", "boards": ["军工信息化", "军工"],
             "leaders": [
                 {"code": "600760.SH", "name": "中航沈飞", "note": "战斗机整机"},
             ]},
        ],
    },
    {
        "id": "ai_compute", "name": "AI/算力", "icon": "🧠",
        "summary": "算力硬件→服务器→AI应用",
        "nodes": [
            {"id": "ai_hw", "name": "上游·算力硬件", "boards": ["东数西算(算力)", "算力租赁"],
             "leaders": [
                 {"code": "603019.SH", "name": "中科曙光", "note": "高性能计算"},
                 {"code": "000977.SZ", "name": "浪潮信息", "note": "AI 服务器"},
             ]},
            {"id": "ai_chip", "name": "上游·AI芯片", "boards": ["人工智能", "芯片概念"],
             "leaders": [
                 {"code": "688256.SH", "name": "寒武纪", "note": "AI 芯片"},
             ]},
        ],
    },
    {
        "id": "robot", "name": "机器人", "icon": "🤖",
        "summary": "减速器/伺服→本体→人形机器人",
        "nodes": [
            {"id": "rb_core", "name": "上游·核心零部件", "boards": ["机器人概念"],
             "leaders": [
                 {"code": "688017.SH", "name": "绿的谐波", "note": "谐波减速器"},
                 {"code": "002472.SZ", "name": "双环传动", "note": "RV 减速器"},
             ]},
            {"id": "rb_body", "name": "中游·本体/集成", "boards": ["人形机器人"],
             "leaders": [
                 {"code": "300124.SZ", "name": "汇川技术", "note": "伺服+控制"},
                 {"code": "002747.SZ", "name": "埃斯顿", "note": "工业机器人本体"},
             ]},
        ],
    },
    {
        "id": "pharma", "name": "医药/创新药", "icon": "💊",
        "summary": "创新药→CXO→化学制药",
        "nodes": [
            {"id": "ph_inno", "name": "上游·创新药", "boards": ["创新药"],
             "leaders": [
                 {"code": "600276.SH", "name": "恒瑞医药", "note": "创新药龙头"},
                 {"code": "688235.SH", "name": "百济神州", "note": "创新药国际化"},
             ]},
            {"id": "ph_cxo", "name": "中游·CXO", "boards": ["化学制药"],
             "leaders": [
                 {"code": "603259.SH", "name": "药明康德", "note": "CXO 一体化"},
             ]},
        ],
    },
    {
        "id": "telecom", "name": "通信/光模块", "icon": "📡",
        "summary": "光器件→光模块→通信设备",
        "nodes": [
            {"id": "tc_module", "name": "中游·光模块/器件", "boards": ["通信网络设备及器件"],
             "leaders": [
                 {"code": "300308.SZ", "name": "中际旭创", "note": "光模块龙头"},
                 {"code": "300502.SZ", "name": "新易盛", "note": "高速光模块"},
             ]},
            {"id": "tc_equip", "name": "中游·通信设备", "boards": ["5G"],
             "leaders": [
                 {"code": "000063.SZ", "name": "中兴通讯", "note": "通信设备龙头"},
             ]},
        ],
    },
]

# 便捷索引
CHAIN_BY_ID = {c["id"]: c for c in CHAINS}


def stage_of(name: str) -> str:
    for k in ("上游", "中游", "下游"):
        if k in (name or ""):
            return k
    return ""


def _build_leader_index():
    """个股 → 它在各产业链环节中的身份。

    约定：每个环节 leaders 列表第一位为「最正宗」公司（知识库手工排序的环节龙头，core=True），
    其余为环节内代表公司。
    返回 {大写代码: [{chain_id, chain_name, icon, node_id, node_name, stage, note, core}]}
    """
    idx = {}
    for c in CHAINS:
        for n in c["nodes"]:
            stage = stage_of(n["name"])
            for i, l in enumerate(n.get("leaders", [])):
                code = (l.get("code") or "").upper()
                if not code:
                    continue
                idx.setdefault(code, []).append({
                    "chain_id": c["id"], "chain_name": c["name"], "icon": c.get("icon", ""),
                    "node_id": n["id"], "node_name": n["name"], "stage": stage,
                    "note": l.get("note", ""), "core": i == 0,
                })
    return idx


LEADER_INDEX = _build_leader_index()


def all_board_names():
    """所有产业链引用到的板块名（去重）。"""
    names = []
    for c in CHAINS:
        for n in c["nodes"]:
            names.extend(n.get("boards", []))
    return sorted(set(names))


def locate(code: str, board_names: list) -> list:
    """定位个股在产业链中的位置。

    code: 同花顺代码（如 002428.SZ）；board_names: 该股所属板块名列表（同花顺反查结果）
    返回命中的环节列表：
      [{"chain_id","chain_name","icon","node_id","node_name","role","note","boards":[板块名...]}]
    role: leader=知识库认定的环节龙头；member=通过板块归属落入该环节
    """
    code = (code or "").upper()
    names = set(board_names or [])
    hits = []
    for c in CHAINS:
        for n in c["nodes"]:
            matched = [b for b in n.get("boards", []) if b in names]
            leader = next((l for l in n.get("leaders", []) if (l.get("code") or "").upper() == code), None)
            if not matched and not leader:
                continue
            hits.append({
                "chain_id": c["id"], "chain_name": c["name"], "icon": c.get("icon", ""),
                "node_id": n["id"], "node_name": n["name"],
                "role": "leader" if leader else "member",
                "note": (leader or {}).get("note", ""),
                "boards": matched,
            })
    # 龙头身份优先，其次按命中板块数
    hits.sort(key=lambda x: (x["role"] != "leader", -len(x["boards"])))
    return hits
