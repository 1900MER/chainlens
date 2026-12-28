"""
ChainLens · 产业链研究 + 因子横截面

把一条产业链拆成「环节」（细分），把环节里的股票摊平到同一张横截面表里：
- 行情：腾讯批量实时行情（价格/涨跌/换手/成交额/PE/PB/流通市值）
- 因子：新浪日 K（近 130 根）本地计算 15 个单因子 + 4 个综合因子
- 排名：每个因子在链内按方向计算名次（1=最优）与分位（0-100）

说明：产业链环节归属为研究梳理，不是官方指数分类；因子基于历史价量，仅供研究参考。
"""
import json
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

import crossrank
import fuyao

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
CODE_CACHE_FILE = os.path.join(DATA_DIR, "chain_research_codes.json")

# ---------------------------------------------------------------------------
# 产业链知识库（环节 → 股票名称列表；代码首次使用时自动解析并落盘缓存）
# ---------------------------------------------------------------------------
RESEARCH_CHAINS = [
    {
        "id": "humanoid", "name": "人形机器人", "icon": "🤖",
        "summary": "总成 / 灵巧手 / 电机 → 丝杠 · 减速器 · 传感器 · 轴承 → 本体及应用",
        "note": "图谱结构参考韭研公社公开产业资料及公开产业链信息，公司业务与供应关系需以上市公司公告为准",
        "segments": [
            {"id": "assembly", "name": "总成", "stage": "中游",
             "stocks": ["三花智控", "拓普集团", "均普智能", "美湖股份"]},
            {"id": "hand", "name": "灵巧手", "stage": "中游",
             "stocks": ["兆威机电", "鸣志电器", "雷赛智能", "伟创电气", "鼎智科技"]},
            {"id": "motor", "name": "电机", "stage": "中游",
             "stocks": ["步科股份", "昊志机电", "汇川技术", "科力尔"]},
            {"id": "screw", "name": "丝杠", "stage": "上游",
             "stocks": ["恒立液压", "五洲新春", "北特科技", "双林股份", "震裕科技", "秦川机床", "*ST京化", "贝斯特"]},
            {"id": "screw_equip", "name": "丝杠设备", "stage": "上游",
             "stocks": ["国机精工", "日发精机", "华辰装备", "浙海德曼"]},
            {"id": "harmonic", "name": "谐波减速器", "stage": "上游",
             "stocks": ["绿的谐波", "斯菱智驱", "丰立智能", "双环传动", "汉宇集团", "富临精工", "瑞迪智驱", "中鼎股份"]},
            {"id": "planetary", "name": "行星减速器", "stage": "上游",
             "stocks": ["中大力德", "恒工精密", "精锻科技", "豪能股份", "蓝黛科技", "巨轮智能", "夏厦精密", "国茂股份", "科达利"]},
            {"id": "sensor", "name": "传感器", "stage": "上游",
             "stocks": ["柯力传感", "凌云股份", "索辰科技", "中航成飞", "东华测试", "ST瀚川", "汉威科技", "福莱新材", "苏州固锝", "华依科技", "芯动联科", "奥比中光", "敏芯股份", "云从科技", "星网宇达", "安培龙", "凯尔达", "康斯特", "凌云光", "奥普特"]},
            {"id": "bearing", "name": "轴承", "stage": "上游",
             "stocks": ["长盛轴承", "襄阳轴承", "南方精工", "力星股份", "苏轴股份"]},
            {"id": "tendon", "name": "腱绳材料", "stage": "上游",
             "stocks": ["南山智尚", "大业股份", "赛福天"]},
            {"id": "structure", "name": "结构件", "stage": "中游",
             "stocks": ["祥鑫科技", "浙江荣泰"]},
            {"id": "tool", "name": "加工刀具", "stage": "上游",
             "stocks": ["恒锋工具", "沃尔德"]},
            {"id": "body", "name": "本体及应用", "stage": "下游",
             "stocks": ["博实股份", "天奇股份", "中坚科技", "禾川科技", "江苏北人", "埃斯顿", "亿嘉和", "拓斯达", "埃夫特", "新时达"]},
            {"id": "other", "name": "其他", "stage": "中游",
             "stocks": ["银轮股份", "奥普光电", "征和工业", "恒帅股份", "拓邦股份", "旭升集团", "肇民科技", "超捷股份", "均胜电子", "隆盛科技", "美力科技", "信捷电气", "八方股份", "能科科技", "奋达科技", "申昊科技", "金沃股份", "迈赫股份", "爱柯迪", "利亚德"]},
        ],
    },
    {
        "id": "cpo", "name": "光模块 / CPO", "icon": "📡",
        "summary": "光芯片器件 → 光模块 → PCB / 连接器 / 交换机",
        "note": "按光通信产业链公开资料整理，仅作环节归属参考",
        "segments": [
            {"id": "optical_chip", "name": "光芯片/器件", "stage": "上游",
             "stocks": ["源杰科技", "仕佳光子", "长光华芯", "光迅科技", "天孚通信", "太辰光", "腾景科技", "光库科技", "长芯博创", "德科立", "炬光科技"]},
            {"id": "module", "name": "光模块", "stage": "中游",
             "stocks": ["中际旭创", "新易盛", "华工科技", "剑桥科技", "联特科技", "铭普光磁"]},
            {"id": "pcb", "name": "PCB/覆铜板", "stage": "配套",
             "stocks": ["沪电股份", "胜宏科技", "深南电路", "生益科技", "生益电子", "东山精密"]},
            {"id": "connector", "name": "连接器/铜缆", "stage": "配套",
             "stocks": ["意华股份", "沃尔核材", "鼎通科技", "瑞可达", "立讯精密", "兆龙互连"]},
            {"id": "switch", "name": "交换机/算力设备", "stage": "下游",
             "stocks": ["紫光股份", "锐捷网络", "中兴通讯", "浪潮信息", "工业富联", "菲菱科思"]},
        ],
    },
    {
        "id": "solid_battery", "name": "固态电池", "icon": "🔋",
        "summary": "锂资源 → 固态电解质 / 负极 / 设备 → 电池厂 → 整车",
        "note": "按固态电池产业链公开资料整理，仅作环节归属参考",
        "segments": [
            {"id": "lithium", "name": "锂资源", "stage": "上游",
             "stocks": ["赣锋锂业", "天齐锂业", "永兴材料", "盐湖股份"]},
            {"id": "electrolyte", "name": "固态电解质", "stage": "中游",
             "stocks": ["上海洗霸", "三祥新材", "当升科技", "容百科技", "天赐材料", "恩捷股份", "新宙邦", "瑞泰新材"]},
            {"id": "anode", "name": "负极材料", "stage": "中游",
             "stocks": ["璞泰来", "翔丰华", "杉杉股份", "中科电气"]},
            {"id": "equipment", "name": "设备", "stage": "中游",
             "stocks": ["先导智能", "利元亨", "赢合科技", "纳科诺尔", "曼恩斯特", "星云股份"]},
            {"id": "cell", "name": "电池厂", "stage": "中游",
             "stocks": ["宁德时代", "亿纬锂能", "国轩高科", "孚能科技", "欣旺达", "珠海冠宇"]},
            {"id": "auto", "name": "整车应用", "stage": "下游",
             "stocks": ["比亚迪", "上汽集团"]},
        ],
    },
    {
        "id": "semiconductor", "name": "半导体设备与材料", "icon": "🔬",
        "summary": "EDA / 硅片 / 光刻胶 / 电子特气 → 刻蚀薄膜、清洗、量检测设备与零部件 → 晶圆制造 → 封测",
        "note": "按半导体产业链公开资料梳理，设备与材料公司可能存在多环节交叉，仅作研究参考",
        "segments": [
            {"id": "eda", "name": "EDA/IP", "stage": "上游",
             "desc": "芯片设计工具与核心IP，是先进制程和复杂芯片研发的上游软件底座。",
             "stocks": ["华大九天", "概伦电子", "广立微", "芯原股份"]},
            {"id": "wafer_material", "name": "硅片/靶材", "stage": "上游",
             "desc": "大硅片、刻蚀用硅件与溅射靶材，是晶圆制造的基础耗材。",
             "stocks": ["沪硅产业", "立昂微", "TCL中环", "神工股份", "江丰电子", "有研新材", "阿石创"]},
            {"id": "litho_material", "name": "光刻胶/电子特气", "stage": "上游",
             "desc": "光刻、刻蚀、沉积等工艺所需的关键化学品和高纯电子气体。",
             "stocks": ["彤程新材", "南大光电", "晶瑞电材", "容大感光", "强力新材", "华特气体", "金宏气体", "中船特气", "凯美特气"]},
            {"id": "cmp", "name": "CMP/湿电子化学品", "stage": "上游",
             "desc": "抛光液、抛光垫和清洗蚀刻用湿化学品，直接关系平坦化与良率。",
             "stocks": ["安集科技", "鼎龙股份", "江化微", "格林达", "晶瑞电材"]},
            {"id": "equipment", "name": "刻蚀/薄膜/清洗设备", "stage": "中游",
             "desc": "刻蚀、薄膜沉积、清洗、炉管等核心前道设备，是晶圆厂扩产的主要资本开支。",
             "stocks": ["北方华创", "中微公司", "拓荆科技", "芯源微", "盛美上海", "华海清科", "至纯科技", "微导纳米", "先导基电"]},
            {"id": "litho_eq", "name": "光刻/涂胶显影", "stage": "中游",
             "desc": "曝光、涂胶显影和直写光刻等图形化设备，是先进制程关键瓶颈环节。",
             "stocks": ["芯源微", "芯碁微装", "苏大维格"]},
            {"id": "inspection", "name": "量检测/测试设备", "stage": "中游",
             "desc": "光学量测、缺陷检测与晶圆/成品测试设备，用于过程控制和良率提升。",
             "stocks": ["中科飞测", "精测电子", "长川科技", "华峰测控"]},
            {"id": "parts", "name": "零部件/真空与气体", "stage": "中游",
             "desc": "真空泵阀、腔体、精密结构件、气体输送和射频电源等设备核心零部件。",
             "stocks": ["新莱应材", "富创精密", "正帆科技", "英杰电气", "华亚智能", "汉钟精机", "江丰电子"]},
            {"id": "foundry", "name": "晶圆制造", "stage": "下游",
             "desc": "逻辑、特色工艺与功率晶圆代工，是设备材料需求的直接承载方。",
             "stocks": ["中芯国际", "华虹宏力", "晶合集成", "芯联集成"]},
            {"id": "packaging", "name": "封装测试", "stage": "下游",
             "desc": "传统封装、先进封装与第三方测试，承接晶圆后道加工和成品验证。",
             "stocks": ["长电科技", "通富微电", "华天科技", "甬矽电子", "晶方科技", "伟测科技"]},
        ],
    },
    {
        "id": "ai_compute", "name": "AI算力与服务器", "icon": "🖥️",
        "summary": "AI芯片 / 内存与存储 → 服务器整机 / 高速网络 / PCB → 液冷与电源 → IDC算力运营",
        "note": "按AI算力基础设施公开资料梳理，服务器与网络公司存在交叉，仅作研究参考",
        "segments": [
            {"id": "ai_chip", "name": "AI芯片/处理器", "stage": "上游",
             "desc": "GPU、AI加速芯片与国产CPU，是算力集群的核心计算单元。",
             "stocks": ["寒武纪", "海光信息", "景嘉微", "龙芯中科", "芯原股份"]},
            {"id": "memory", "name": "内存/存储", "stage": "上游",
             "desc": "DRAM、闪存、内存接口与存储模组，支撑大模型训练和推理的数据吞吐。",
             "stocks": ["兆易创新", "澜起科技", "江波龙", "德明利", "佰维存储", "香农芯创", "聚辰股份"]},
            {"id": "server", "name": "服务器整机", "stage": "中游",
             "desc": "AI服务器、通用服务器和整机柜集成，连接芯片与下游算力需求。",
             "stocks": ["浪潮信息", "中科曙光", "工业富联", "紫光股份", "神州数码", "烽火通信"]},
            {"id": "network", "name": "交换机/高速网络", "stage": "中游",
             "desc": "数据中心交换机、路由器与高速网络设备，决定集群内部互连效率。",
             "stocks": ["紫光股份", "锐捷网络", "中兴通讯", "星网锐捷", "菲菱科思"]},
            {"id": "pcb", "name": "高速PCB/覆铜板", "stage": "中游",
             "desc": "高多层、高频高速电路板与覆铜板，承载服务器和交换机高速信号。",
             "stocks": ["沪电股份", "胜宏科技", "深南电路", "生益电子", "景旺电子", "东山精密", "崇达技术"]},
            {"id": "cooling", "name": "液冷/温控", "stage": "配套",
             "desc": "冷板式/浸没式液冷、机房温控与冷却管路，应对高功率密度散热。",
             "stocks": ["英维克", "申菱环境", "高澜股份", "同飞股份", "曙光数创", "川环科技", "飞荣达", "科创新源"]},
            {"id": "power", "name": "服务器电源/BBU", "stage": "配套",
             "desc": "高功率电源、UPS、BBU和配电设备，保障算力中心稳定供电。",
             "stocks": ["麦格米特", "欧陆通", "中恒电气", "科华数据", "科士达", "泰嘉股份"]},
            {"id": "idc", "name": "IDC/算力运营", "stage": "下游",
             "desc": "数据中心建设运营与算力服务，把服务器、网络和能源转化为可交付算力。",
             "stocks": ["润泽科技", "光环新网", "奥飞数据", "数据港", "宝信软件", "科华数据"]},
        ],
    },
    {
        "id": "low_altitude", "name": "低空经济", "icon": "🛩️",
        "summary": "eVTOL / 无人机 → 电推进 / 飞控 / 空管雷达 → 复材与航空电池 → 通航运营与起降设施",
        "note": "按低空经济产业链公开资料梳理，整机与通航取证进度存在不确定性，仅作研究参考",
        "segments": [
            {"id": "aircraft", "name": "eVTOL/通航整机", "stage": "中游",
             "desc": "电动垂直起降飞行器、通航飞机与直升机整机，是低空经济的核心载体。",
             "stocks": ["万丰奥威", "中直股份", "山河智能", "纵横股份", "航天彩虹", "中无人机"]},
            {"id": "uav", "name": "无人机系统", "stage": "中游",
             "desc": "工业级和消费级无人机、飞控与任务载荷，面向物流、巡检和应急场景。",
             "stocks": ["航天彩虹", "中无人机", "航天电子", "星网宇达", "广联航空"]},
            {"id": "atc", "name": "空管/雷达/导航", "stage": "上游",
             "desc": "低空监视雷达、空域管理系统、导航与通信监视设备，是飞行安全的基础设施。",
             "stocks": ["莱斯信息", "四川九洲", "国睿科技", "四创电子", "纳睿雷达", "中科星图", "航天南湖"]},
            {"id": "power", "name": "航空动力/电驱", "stage": "上游",
             "desc": "涡轴/活塞发动机、航空电机电控和螺旋桨，决定航程、载重与可靠性。",
             "stocks": ["宗申动力", "卧龙电驱", "应流股份", "航发动力", "航发控制"]},
            {"id": "material", "name": "复材/轻量化结构", "stage": "上游",
             "desc": "碳纤维、航空复材、高温合金与轻量化结构件，用于降低整机重量。",
             "stocks": ["中简科技", "光威复材", "中航高科", "广联航空", "博云新材", "安泰科技", "吉林化纤"]},
            {"id": "battery", "name": "航空电池/能源", "stage": "上游",
             "desc": "高倍率、高能量密度电池与能源系统，是电动飞行器续航的关键。",
             "stocks": ["亿纬锂能", "孚能科技", "宁德时代", "国轩高科"]},
            {"id": "operation", "name": "通航运营/物流", "stage": "下游",
             "desc": "直升机运营、低空物流和飞行培训维修，连接飞行器与真实应用场景。",
             "stocks": ["中信海直", "顺丰控股", "海特高新", "万丰奥威"]},
            {"id": "infra", "name": "起降设施/规划", "stage": "下游",
             "desc": "低空起降点、空域规划、智慧交通和机场设计，构成地面保障网络。",
             "stocks": ["深城交", "苏交科", "华设集团", "设计总院"]},
        ],
    },
    {
        "id": "innovative_drug", "name": "创新药", "icon": "💊",
        "summary": "药物发现 / CXO / 科研试剂 → 小分子 / 抗体 / 疫苗 → 中药创新与原料药配套",
        "note": "按创新药产业链公开资料梳理；新药研发周期长、临床失败风险高，仅作研究参考",
        "segments": [
            {"id": "cxo", "name": "CXO/临床研究", "stage": "上游",
             "desc": "药物发现、临床前评价、临床试验与商业化生产外包，缩短研发周期。",
             "stocks": ["药明康德", "泰格医药", "凯莱英", "康龙化成", "博腾股份", "九洲药业", "昭衍新药", "美迪西", "药石科技", "皓元医药"]},
            {"id": "reagent", "name": "科研试剂/模式动物", "stage": "上游",
             "desc": "重组蛋白、抗体、分子试剂与实验动物模型，服务靶点发现和临床前研究。",
             "stocks": ["百普赛斯", "诺唯赞", "义翘神州", "药康生物", "南模生物", "近岸蛋白"]},
            {"id": "small_molecule", "name": "小分子创新药", "stage": "中游",
             "desc": "靶向小分子、代谢与自身免疫等领域的新药研发及商业化。",
             "stocks": ["恒瑞医药", "贝达药业", "艾力斯", "海思科", "泽璟制药", "迪哲医药", "微芯生物", "艾迪药业", "凯因科技", "一品红", "京新药业"]},
            {"id": "biotech", "name": "抗体/生物药", "stage": "中游",
             "desc": "单抗、双抗、ADC和细胞因子等生物药，是创新药管线的重要组成部分。",
             "stocks": ["百济神州", "君实生物", "荣昌生物", "康弘药业", "神州细胞", "益方生物", "迈威生物", "复星医药"]},
            {"id": "vaccine", "name": "疫苗/血制品", "stage": "中游",
             "desc": "预防性疫苗、血液制品与生长激素等生物制品，研发和批签发壁垒较高。",
             "stocks": ["智飞生物", "沃森生物", "万泰生物", "康泰生物", "长春高新", "安科生物", "华兰生物"]},
            {"id": "tcm", "name": "中药创新", "stage": "中游",
             "desc": "中药新药、经典名方与循证医学改良，兼具消费和处方药属性。",
             "stocks": ["康缘药业", "以岭药业", "天士力", "方盛制药"]},
            {"id": "api", "name": "原料药/CDMO", "stage": "配套",
             "desc": "特色原料药、中间体和工艺开发生产，支撑创新药制剂放量。",
             "stocks": ["华海药业", "普洛药业", "仙琚制药", "奥翔药业", "同和药业", "天宇股份", "九洲药业"]},
        ],
    },
    {
        "id": "commercial_space", "name": "商业航天", "icon": "🚀",
        "summary": "火箭与精密制造 → 卫星制造 / 载荷 → 高温合金与复材 → 卫星通信 / 导航 / 遥感应用",
        "note": "按商业航天产业链公开资料梳理，发射计划与星座建设进度存在不确定性，仅作研究参考",
        "segments": [
            {"id": "rocket", "name": "火箭总装/配套", "stage": "中游",
             "desc": "运载火箭总体、发动机、机电配套和发射服务，是进入空间的核心运力。",
             "stocks": ["航天电子", "航天动力", "航天晨光", "航天科技", "中天火箭", "超捷股份", "豪能股份"]},
            {"id": "satellite", "name": "卫星制造/载荷", "stage": "中游",
             "desc": "卫星平台、通信载荷、相控阵T/R组件、星载电源与姿控部件。",
             "stocks": ["中国卫星", "航天电子", "上海瀚讯", "铖昌科技", "国博电子", "ST臻镭", "中瓷电子", "天银机电", "天奥电子", "航天环宇"]},
            {"id": "material", "name": "高温合金/复材", "stage": "上游",
             "desc": "火箭发动机和箭体所需高温合金、钛材、碳纤维和特种金属材料。",
             "stocks": ["抚顺特钢", "钢研高纳", "图南股份", "西部超导", "航宇科技", "派克新材", "中简科技", "光威复材", "楚江新材", "博云新材"]},
            {"id": "manufacturing", "name": "增材制造/精密加工", "stage": "上游",
             "desc": "金属3D打印、精密锻铸和热防护涂层，缩短火箭与卫星零部件制造周期。",
             "stocks": ["铂力特", "华秦科技", "广联航空", "超捷股份", "派克新材"]},
            {"id": "comm", "name": "卫星通信/导航", "stage": "下游",
             "desc": "卫星通信终端、相控阵天线、导航定位和地面信关站设备。",
             "stocks": ["海格通信", "华力创通", "盟升电子", "震有科技", "信科移动", "盛路通信", "通宇通讯", "中国卫通", "星网宇达"]},
            {"id": "ground", "name": "遥感/测控/地面站", "stage": "下游",
             "desc": "遥感数据、地理信息、高精定位和测控运营，把在轨能力转化为行业应用。",
             "stocks": ["*ST航图", "中科星图", "超图软件", "华测导航", "北斗星通", "司南导航"]},
        ],
    },
    {
        "id": "energy_storage", "name": "新型储能", "icon": "⚡",
        "summary": "储能电芯 / 钠电液流 → PCS / 系统集成 / EPC → 温控消防 → 长时储能与电站运营",
        "note": "按新型储能产业链公开资料梳理，储能项目收益受电价与政策影响，仅作研究参考",
        "segments": [
            {"id": "battery", "name": "储能电芯", "stage": "上游",
             "desc": "大容量磷酸铁锂、钠离子等储能专用电芯，是系统成本的核心。",
             "stocks": ["宁德时代", "亿纬锂能", "比亚迪", "国轩高科", "鹏辉能源", "ST南都", "圣阳股份", "雄韬股份"]},
            {"id": "materials", "name": "钠电/液流/材料", "stage": "上游",
             "desc": "钠电、全钒液流等非锂或长时技术路线及配套关键材料。",
             "stocks": ["多氟多", "华阳股份", "传艺科技", "维科技术", "上海电气", "钒钛股份"]},
            {"id": "pcs", "name": "PCS/逆变器", "stage": "中游",
             "desc": "储能变流器与光伏逆变器，负责交直流转换、并网控制和电能质量。",
             "stocks": ["阳光电源", "上能电气", "盛弘股份", "禾望电气", "锦浪科技", "固德威", "艾罗能源", "德业股份"]},
            {"id": "system", "name": "系统集成/EPC", "stage": "中游",
             "desc": "电池舱、BMS/EMS集成及电站EPC，决定系统安全、效率和交付能力。",
             "stocks": ["科华数据", "科士达", "南网储能", "许继电气", "国电南瑞", "涪陵电力", "中国电建", "中国能建"]},
            {"id": "thermal", "name": "温控/消防", "stage": "配套",
             "desc": "液冷温控、热管理和气体探测灭火，是大型储能电站安全运行的关键。",
             "stocks": ["英维克", "同飞股份", "申菱环境", "高澜股份", "青鸟智控", "国安达"]},
            {"id": "long_duration", "name": "抽蓄/压缩空气", "stage": "中游",
             "desc": "抽水蓄能、压缩空气等长时储能技术，承担电网调峰调频和容量支撑。",
             "stocks": ["东方电气", "陕鼓动力", "中国电建", "中国能建", "南网储能"]},
            {"id": "operation", "name": "电站运营/电网", "stage": "下游",
             "desc": "独立储能、新能源配储和电网侧调度运营，受益于电力市场化交易。",
             "stocks": ["三峡能源", "南网储能", "涪陵电力", "许继电气", "国电南瑞"]},
        ],
    },
    {
        "id": "smart_drive", "name": "智能驾驶与汽车电子", "icon": "🚗",
        "summary": "智驾芯片 / 域控 / 激光雷达 → 线控底盘 / 智能座舱 / 车载通信 → 传感器 → 整车智能化",
        "note": "按智能驾驶与汽车电子产业链公开资料梳理，高阶智驾渗透节奏存在不确定性，仅作研究参考",
        "segments": [
            {"id": "chip", "name": "智驾芯片/域控", "stage": "上游",
             "desc": "自动驾驶SoC、域控制器和计算平台，负责多传感器融合与决策规划。",
             "stocks": ["德赛西威", "经纬恒润", "华阳集团", "均胜电子", "科博达", "伯特利", "保隆科技"]},
            {"id": "perception", "name": "激光雷达/视觉", "stage": "上游",
             "desc": "激光雷达、车载镜头、光学元件与图像传感器，构建车辆环境感知。",
             "stocks": ["万集科技", "永新光学", "蓝特光学", "水晶光电", "联创电子", "宇瞳光学", "联合光电"]},
            {"id": "chassis", "name": "线控底盘/执行", "stage": "中游",
             "desc": "线控制动、线控转向、空气悬架与轻量化底盘，执行智驾决策。",
             "stocks": ["伯特利", "拓普集团", "亚太股份", "万安科技", "浙江世宝", "中鼎股份"]},
            {"id": "cockpit", "name": "智能座舱", "stage": "中游",
             "desc": "座舱域控、车载显示、HUD、声学和操作系统，提升人机交互体验。",
             "stocks": ["德赛西威", "华阳集团", "均胜电子", "中科创达", "光峰科技", "京东方A", "长信科技", "蓝思科技"]},
            {"id": "connectivity", "name": "车载通信/定位", "stage": "中游",
             "desc": "车载模组、车联网、高精地图与北斗定位，支持车路云协同。",
             "stocks": ["移远通信", "广和通", "美格智能", "华测导航", "北斗星通", "四维图新", "中海达"]},
            {"id": "sensor", "name": "车灯/车身传感器", "stage": "中游",
             "desc": "智能车灯、车身控制、执行器与压力/位置传感器，是电子电气架构基础件。",
             "stocks": ["星宇股份", "科博达", "保隆科技", "华域汽车"]},
            {"id": "oem", "name": "整车智能化", "stage": "下游",
             "desc": "具备高阶辅助驾驶和智能座舱能力的整车厂商，是技术落地的最终载体。",
             "stocks": ["比亚迪", "长安汽车", "赛力斯", "长城汽车", "上汽集团", "广汽集团", "江淮汽车", "北汽蓝谷"]},
        ],
    },
    {
        "id": "quantum", "name": "量子科技", "icon": "⚛️",
        "summary": "稀释制冷 / 量子光学器件 / 超导与金刚石材料 → 量子通信 · 量子计算 · 量子精密测量 → 抗量子密码 → 运营商与行业应用",
        "note": "按量子科技公开产业链资料梳理；部分公司为参股、合作或器件配套关系，商业化节奏存在不确定性，仅作研究参考",
        "segments": [
            {"id": "cryo", "name": "稀释制冷/低温设备", "stage": "上游",
             "desc": "超导量子计算和精密测量需要接近绝对零度的极低温环境，稀释制冷机、氦压缩机与低温容器是核心基建。",
             "stocks": ["冰轮环境", "雪人集团", "中泰股份", "杭氧股份"]},
            {"id": "optical", "name": "量子光学/光电器件", "stage": "上游",
             "desc": "单光子探测器、量子光模块、激光器、非线性晶体和薄膜铌酸锂等，是光量子计算与量子通信的器件基础。",
             "stocks": ["光迅科技", "福晶科技", "腾景科技", "光库科技", "华工科技", "炬光科技", "频准激光", "天通股份", "罗博特科"]},
            {"id": "material", "name": "超导与量子材料", "stage": "上游",
             "desc": "超导线材、超导带材、CVD金刚石及量子级材料，决定量子比特载体与量子传感器的性能上限。",
             "stocks": ["西部超导", "永鼎股份", "ST联光", "百利电气", "宝胜股份", "黄河旋风", "沃尔德"]},
            {"id": "qcomm", "name": "量子通信设备/网络", "stage": "中游",
             "desc": "QKD收发端、量子光模块、量子光纤与保密通信网络设备，是目前产业化最成熟的量子赛道。",
             "stocks": ["国盾量子", "亨通光电", "中天科技", "长飞光纤", "大唐电信", "中兴通讯"]},
            {"id": "qcompute", "name": "量子计算整机/云平台", "stage": "中游",
             "desc": "超导/离子阱等量子计算机整机、测控系统、量子云平台以及量超融合算力调度。",
             "stocks": ["国盾量子", "中科曙光", "国仪公司-U", "中国长城", "科大国创", "普源精电"]},
            {"id": "qmeasure", "name": "量子精密测量", "stage": "中游",
             "desc": "量子钻石单自旋谱仪、电子顺磁共振、原子钟、冷原子重力仪和量子传感等高端科学仪器与测量应用。",
             "stocks": ["国仪公司-U", "国盾量子", "天奥电子", "国电南瑞", "航天电子", "频准激光"]},
            {"id": "pqc", "name": "抗量子密码/安全芯片", "stage": "中游",
             "desc": "后量子密码算法、密码卡、安全芯片、PKI与网络安全设备升级，应对量子计算对传统公钥体系的潜在威胁。",
             "stocks": ["国芯科技", "三未信安", "格尔软件", "ST信安", "数字认证", "电科网安", "吉大正元", "天融信", "启明星辰", "奇安信-U", "海光信息", "国民技术", "飞天诚信", "东信和平", "山石网科"]},
            {"id": "operator", "name": "运营商/量子网络运营", "stage": "下游",
             "desc": "三大运营商及电网、政务等专网运营主体，负责量子骨干网、城域网建设与量子安全服务商业化。",
             "stocks": ["中国电信", "中国移动", "中国联通", "国网信通", "浙江东方", "南网数字"]},
            {"id": "application", "name": "行业应用/系统集成", "stage": "下游",
             "desc": "金融、政务、能源、检测等场景的量子加密集成、量子计算应用与计量测试服务。",
             "stocks": ["神州信息", "科大国创", "国电南瑞", "电科数字", "广电计量"]},
        ],
    },
]

# 图谱增强层：参考韭研公社公开产业库/公开文章，把「股票池」组织成可阅读的上下游图谱。
# 这里保存研究关系与原文链接，不抓取登录后的图表，也不把公开文章观点当作公司已证实供货关系。
CHAIN_ENRICHMENTS = {
    "humanoid": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=%E4%BA%BA%E5%BD%A2%E6%9C%BA%E5%99%A8%E4%BA%BA",
        "sources": [
            {"label": "人形机器人赛道完整细分梳理", "url": "https://www.jiuyangongshe.com/a/209nedvmq7d", "date": "2026-08-17"},
            {"label": "高盛人形机器人供应链地图（公社转载）", "url": "https://www.jiuyangongshe.com/a/4ej1p6he3sn"},
        ],
        "map_lanes": [
            {"name": "上游 · 材料与基础零件", "sub": "材料、传动部件与加工设备", "segments": ["material", "tendon", "bearing", "tool", "screw_equip"]},
            {"name": "核心系统 · 动力与感知", "sub": "执行器、传动、传感器与控制", "segments": ["assembly", "screw", "harmonic", "rv", "planetary", "motor", "sensor", "control", "chip"]},
            {"name": "中游 · 整机与关键模组", "sub": "灵巧手、结构、热管理与电源", "segments": ["hand", "structure", "thermal", "power", "other"]},
            {"name": "下游 · 本体与场景应用", "sub": "机器人本体、自动化集成与行业应用", "segments": ["body"]},
        ],
        "segment_updates": {
            "assembly": {"desc": "旋转/线性执行器及关节模组，把电机、传动和传感部件集成为运动单元。", "add": ["长盈精密", "立讯精密", "兆威机电"]},
            "hand": {"desc": "末端执行器，涉及微型传动、空心杯电机、触觉传感与手部结构。", "add": ["长盈精密", "丰立智能", "拓普集团"]},
            "motor": {"desc": "无框力矩电机服务关节，空心杯电机服务灵巧手等微型运动单元。", "add": ["江苏雷利", "峰岹科技"]},
            "screw": {"desc": "行星滚柱丝杠等线性传动部件，将旋转运动转化为高精度直线运动。", "add": ["新坐标"]},
            "screw_equip": {"desc": "丝杠磨削、车削与精密加工设备，是传动部件扩产的工艺支撑。"},
            "harmonic": {"desc": "轻量化、高精度传动，常用于肩肘腕及灵巧手等轻载关节。", "add": ["昊志机电"]},
            "planetary": {"desc": "行星及通用精密减速方案，适配不同负载与成本要求的关节。"},
            "sensor": {"desc": "六维力、触觉、3D视觉和IMU等，负责力觉、环境识别与姿态感知。", "add": ["海康威视", "长盈精密", "蓝思科技"]},
            "bearing": {"desc": "关节与减速器用精密轴承、滚珠和自润滑轴承。", "add": ["五洲新春"]},
            "tendon": {"desc": "腱绳及高强纤维材料，用于部分灵巧手传动方案。"},
            "structure": {"desc": "轻量化壳体、关节壳体和精密压铸/冲压件，构成机器人骨骼框架。", "add": ["旭升集团", "长盈精密", "蓝思科技", "领益智造", "晋拓股份"]},
            "tool": {"desc": "精密零部件加工刀具与工艺配套。"},
            "body": {"desc": "人形机器人本体、控制系统集成，以及工业、科研和服务场景落地。", "add": ["美的集团", "机器人"]},
            "other": {"desc": "热管理、精密制造、连接与自动化等跨环节配套。"},
            "rv": {"name": "RV减速器", "stage": "上游", "desc": "承载能力较高的重载关节传动方案，常用于腰、髋、膝等部位。", "stocks": ["双环传动", "秦川机床", "中大力德", "新时达"]},
            "control": {"name": "控制器/伺服驱动", "stage": "中游", "desc": "机器人运动控制与伺服驱动，相当于协调关节运动的“小脑”。", "stocks": ["汇川技术", "埃斯顿", "新时达", "鸣志电器", "禾川科技"]},
            "chip": {"name": "主控/驱动芯片", "stage": "上游", "desc": "主控算力、操作系统平台及电机驱动、功率与隔离芯片。", "stocks": ["中科创达", "寒武纪", "峰岹科技", "士兰微", "纳芯微"]},
            "thermal": {"name": "热管理", "stage": "中游", "desc": "关节、驱动与计算单元散热，影响长时间运行的稳定性。", "stocks": ["三花智控", "拓普集团", "银轮股份"]},
            "power": {"name": "电源/电池", "stage": "中游", "desc": "高能量密度电芯、电池包及电源管理，为整机提供能源。", "stocks": ["亿纬锂能", "欣旺达", "宁德时代", "鹏辉能源"]},
            "material": {"name": "轻量化新材料", "stage": "上游", "desc": "PEEK等特种工程塑料与复合材料，用于轻量化和耐磨部件。", "stocks": ["金发科技", "国恩股份", "沃特股份"]},
        },
    },
    "cpo": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=CPO",
        "sources": [
            {"label": "CPO、NPO与可插拔光模块多路线分析", "url": "https://www.jiuyangongshe.com/a/jwulfz5hl5"},
            {"label": "高速互联，光链为王：CPO产业链梳理", "url": "https://www.jiuyangongshe.com/a/2z2ntxnracn"},
        ],
        "map_lanes": [
            {"name": "上游 · 材料与光电器件", "sub": "衬底、光芯片、光学与无源器件", "segments": ["material", "optical_chip", "optics"]},
            {"name": "中游 · 封装与模块集成", "sub": "光电封装、光引擎和高速光模块", "segments": ["packaging", "module"]},
            {"name": "下游 · 网络与算力设备", "sub": "交换机、服务器及数据中心互连", "segments": ["switch"]},
            {"name": "配套 · 高速传输与载板", "sub": "PCB、覆铜板、连接器、光缆与铜缆", "segments": ["pcb", "connector"]},
        ],
        "segment_updates": {
            "optical_chip": {"desc": "PIC/EIC、激光器和调制/探测芯片，负责高速光电信号转换。"},
            "module": {"desc": "可插拔光模块、光引擎与CPO/NPO集成，是光互连的商业化枢纽。"},
            "pcb": {"desc": "高速PCB与覆铜板，承载高速电信号传输和系统集成。"},
            "connector": {"desc": "MPO/FAU、连接器及高速铜缆，完成设备内外的高速连接。"},
            "switch": {"desc": "交换机、服务器与算力设备，将光互连部署到AI数据中心。"},
            "material": {"name": "衬底/封装材料", "stage": "上游", "desc": "磷化铟衬底、光学晶体、陶瓷封装等基础材料。", "stocks": ["云南锗业", "福晶科技", "中瓷电子", "三环集团"]},
            "optics": {"name": "光学/无源器件", "stage": "上游", "desc": "隔离器、微透镜、滤光片、FA光纤阵列等光路耦合器件。", "stocks": ["天孚通信", "太辰光", "腾景科技", "光库科技", "德科立", "炬光科技", "东田微", "水晶光电", "五方光电"]},
            "packaging": {"name": "光电封装/设备", "stage": "中游", "desc": "光电共封装、陶瓷外壳及精密耦合、封装和测试设备。", "stocks": ["罗博特科", "中瓷电子", "三环集团", "华天科技"]},
        },
    },
    "solid_battery": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=%E5%9B%BA%E6%80%81%E7%94%B5%E6%B1%A0",
        "sources": [
            {"label": "固态电池产业化：核心环节与受益逻辑", "url": "https://www.jiuyangongshe.com/a/1hu0jhec5r9"},
            {"label": "固态设备增量环节及厂商梳理", "url": "https://www.jiuyangongshe.com/a/2gkrvl6pr96"},
            {"label": "固态电池产业链分析", "url": "https://www.jiuyangongshe.com/a/3f6vjzcqfyk"},
        ],
        "map_lanes": [
            {"name": "上游 · 资源与关键材料", "sub": "锂资源、固态电解质、正负极与导电材料", "segments": ["lithium", "electrolyte", "cathode", "anode"]},
            {"name": "中游 · 工艺装备", "sub": "干法电极、叠片、等静压、焊接与化成分容", "segments": ["equipment"]},
            {"name": "中游 · 电芯与PACK", "sub": "样品开发、性能测试、电芯制造与系统集成", "segments": ["cell"]},
            {"name": "下游 · 动力与特种应用", "sub": "乘用车、储能和特种电源等场景", "segments": ["auto"]},
        ],
        "segment_updates": {
            "lithium": {"desc": "锂矿、盐湖与锂盐，为不同固态技术路线提供基础原料。"},
            "electrolyte": {"desc": "硫化物、氧化物和聚合物等路线，是区别于液态锂电的核心材料。", "add": ["东方锆业", "多氟多", "国瓷材料", "金龙羽"]},
            "anode": {"desc": "硅碳、锂金属等负极及配套导电材料，面向更高能量密度。", "add": ["贝特瑞", "道氏技术", "天奈科技"]},
            "equipment": {"desc": "干法混料/成膜、叠片、等静压、激光焊接、化成分容和检测设备。", "add": ["海目星", "宏工科技", "尚水智能", "德龙激光", "联赢激光", "荣旗科技", "杭可科技", "华自科技", "先惠技术", "逸飞激光"]},
            "cell": {"desc": "固态/半固态电芯开发、制造、测试与PACK集成。", "add": ["鹏辉能源"]},
            "auto": {"desc": "车载动力是主要落地方向，也向储能和特种电源场景延伸。"},
            "cathode": {"name": "正极材料", "stage": "上游", "desc": "高镍、超高镍等正极体系，需要针对固-固界面做适配改性。", "stocks": ["当升科技", "容百科技", "厦钨新能", "格林美", "华友钴业"]},
        },
    },
    "semiconductor": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=半导体设备",
        "map_lanes": [
            {"name": "上游 · 设计工具与关键材料", "sub": "EDA/IP、硅片、光刻胶、电子特气与CMP", "segments": ["eda", "wafer_material", "litho_material", "cmp"]},
            {"name": "中游 · 前道设备与零部件", "sub": "刻蚀薄膜、光刻显影、清洗、量检测与核心零件", "segments": ["equipment", "litho_eq", "inspection", "parts"]},
            {"name": "下游 · 晶圆制造", "sub": "逻辑代工、特色工艺与功率晶圆制造", "segments": ["foundry"]},
            {"name": "下游 · 封装测试", "sub": "先进封装、传统封装与成品测试", "segments": ["packaging"]},
        ],
    },
    "ai_compute": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=AI算力",
        "map_lanes": [
            {"name": "上游 · 算力芯片与存储", "sub": "GPU/CPU、AI加速、DRAM、闪存与内存接口", "segments": ["ai_chip", "memory"]},
            {"name": "中游 · 整机与高速互连", "sub": "AI服务器、交换机、高速PCB与覆铜板", "segments": ["server", "network", "pcb"]},
            {"name": "配套 · 液冷与供电", "sub": "冷板/浸没液冷、机房温控、电源与BBU", "segments": ["cooling", "power"]},
            {"name": "下游 · 数据中心与算力服务", "sub": "IDC、智算中心与算力运营", "segments": ["idc"]},
        ],
    },
    "low_altitude": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=低空经济",
        "map_lanes": [
            {"name": "上游 · 材料、动力与能源", "sub": "航空复材、电推进、发动机与航空电池", "segments": ["material", "battery", "power"]},
            {"name": "中游 · 飞行器制造", "sub": "eVTOL、通航整机与无人机系统", "segments": ["aircraft", "uav"]},
            {"name": "上游 · 空管与感知", "sub": "低空雷达、空域管理、通信导航与监视", "segments": ["atc"]},
            {"name": "下游 · 运营与基础设施", "sub": "通航运营、物流、起降设施与空域规划", "segments": ["operation", "infra"]},
        ],
    },
    "innovative_drug": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=创新药",
        "map_lanes": [
            {"name": "上游 · 研发服务与科研工具", "sub": "CXO、临床研究、科研试剂与模式动物", "segments": ["cxo", "reagent"]},
            {"name": "中游 · 创新药研发", "sub": "小分子、抗体、ADC、双抗与细胞因子", "segments": ["small_molecule", "biotech"]},
            {"name": "中游 · 疫苗与生物制品", "sub": "疫苗、血制品与生长激素等生物药", "segments": ["vaccine"]},
            {"name": "配套 · 中药创新与原料药", "sub": "中药新药、特色原料药与工艺开发", "segments": ["tcm", "api"]},
        ],
    },
    "commercial_space": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=商业航天",
        "map_lanes": [
            {"name": "上游 · 材料与制造工艺", "sub": "高温合金、钛材、碳纤维、3D打印与精密锻铸", "segments": ["material", "manufacturing"]},
            {"name": "中游 · 运载火箭", "sub": "火箭总体、发动机、机电配套与发射服务", "segments": ["rocket"]},
            {"name": "中游 · 卫星制造与载荷", "sub": "卫星平台、通信载荷、相控阵与星载部件", "segments": ["satellite"]},
            {"name": "下游 · 通信与地面应用", "sub": "卫星通信、导航、遥感、测控与地面站", "segments": ["comm", "ground"]},
        ],
    },
    "energy_storage": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=新型储能",
        "map_lanes": [
            {"name": "上游 · 电芯与技术路线", "sub": "储能电芯、钠离子、全钒液流与关键材料", "segments": ["battery", "materials"]},
            {"name": "中游 · 电力电子与系统", "sub": "PCS、逆变器、系统集成、EPC与电网设备", "segments": ["pcs", "system"]},
            {"name": "配套 · 温控与消防", "sub": "液冷温控、热管理、探测与灭火", "segments": ["thermal"]},
            {"name": "下游 · 长时储能与运营", "sub": "抽水蓄能、压缩空气与电站运营", "segments": ["long_duration", "operation"]},
        ],
    },
    "smart_drive": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=智能驾驶",
        "map_lanes": [
            {"name": "上游 · 感知与决策", "sub": "智驾芯片、域控制器、激光雷达与车载视觉", "segments": ["chip", "perception"]},
            {"name": "中游 · 底盘与座舱", "sub": "线控制动/转向、空气悬架、座舱域控与显示", "segments": ["chassis", "cockpit"]},
            {"name": "中游 · 通信与传感器", "sub": "车载模组、高精定位、车灯与车身传感器", "segments": ["connectivity", "sensor"]},
            {"name": "下游 · 整车智能化", "sub": "高阶辅助驾驶与智能座舱落地车型", "segments": ["oem"]},
        ],
    },
    "quantum": {
        "jiuyan_url": "https://www.jiuyangongshe.com/industryChain?keyword=量子科技",
        "sources": [
            {"label": "量子产业链：三大赛道与核心环节梳理", "url": "https://baike.baidu.com/item/%E9%87%8F%E5%AD%90%E4%BA%A7%E4%B8%9A%E9%93%BE/69083222"},
            {"label": "量子科技的三套兑现时钟：产业链分层与商业化节奏", "url": "https://www.huxiu.com/article/4914361.html"},
        ],
        "map_lanes": [
            {"name": "上游 · 核心器件与材料", "sub": "稀释制冷、量子光学器件、超导与金刚石材料", "segments": ["cryo", "optical", "material"]},
            {"name": "中游 · 量子通信与计算", "sub": "QKD设备、量子光纤、超导/离子阱整机与云平台", "segments": ["qcomm", "qcompute"]},
            {"name": "中游 · 测量与安全", "sub": "量子精密测量、抗量子密码与安全芯片", "segments": ["qmeasure", "pqc"]},
            {"name": "下游 · 运营与行业应用", "sub": "三大运营商、电网/政务与金融行业落地", "segments": ["operator", "application"]},
        ],
    },
}

for _chain in RESEARCH_CHAINS:
    _extra = CHAIN_ENRICHMENTS.get(_chain["id"], {})
    _chain.update({k: v for k, v in _extra.items() if k != "segment_updates"})
    _segments = {s["id"]: s for s in _chain["segments"]}
    for _sid, _update in _extra.get("segment_updates", {}).items():
        if _sid not in _segments:
            _seg = {"id": _sid, "name": _update.get("name", _sid),
                    "stage": _update.get("stage", ""), "stocks": []}
            _chain["segments"].append(_seg)
            _segments[_sid] = _seg
        _seg = _segments[_sid]
        _seg["desc"] = _update.get("desc", "")
        for _name in _update.get("stocks", []) + _update.get("add", []):
            if _name not in _seg["stocks"]:
                _seg["stocks"].append(_name)
    _order = [sid for lane in _chain.get("map_lanes", []) for sid in lane["segments"]]
    _chain["segments"].sort(key=lambda s: _order.index(s["id"]) if s["id"] in _order else 999)

CHAIN_MAP = {c["id"]: c for c in RESEARCH_CHAINS}

# ---------------------------------------------------------------------------
# 因子定义：key / 名称 / 单位 / 方向(1越大越好, -1越小越好, 0中性) / 分组 / 说明
# ---------------------------------------------------------------------------
FACTORS = [
    {"key": "chg_1d", "label": "当日涨跌", "unit": "%", "dir": 1, "group": "动量",
     "desc": "今日实时涨跌幅。反映短线资金情绪，需结合量能判断持续性。"},
    {"key": "mom_5", "label": "5日动量", "unit": "%", "dir": 1, "group": "动量",
     "desc": "近5个交易日累计涨跌幅，衡量一周维度的短线强弱。"},
    {"key": "mom_20", "label": "20日动量", "unit": "%", "dir": 1, "group": "动量",
     "desc": "近20个交易日累计涨跌幅，衡量一个月维度的趋势强度。"},
    {"key": "mom_60", "label": "60日动量", "unit": "%", "dir": 1, "group": "动量",
     "desc": "近60个交易日累计涨跌幅，衡量季度级别的中线趋势。"},
    {"key": "ma_bias20", "label": "MA20乖离", "unit": "%", "dir": 1, "group": "趋势",
     "desc": "现价相对20日均线的偏离幅度。正值=站上均线，过高则短线过热。"},
    {"key": "ma_align", "label": "均线多头", "unit": "分", "dir": 1, "group": "趋势",
     "desc": "现价>MA5、MA5>MA10、MA10>MA20、MA20>MA60 四项满足数（0–4），分数越高均线排列越顺。"},
    {"key": "rsi_14", "label": "RSI(14)", "unit": "", "dir": 0, "group": "趋势",
     "desc": "14日相对强弱指标。>70 偏热、<30 偏冷；方向中性，不参与综合因子评分。"},
    {"key": "vol_surge", "label": "量能放大", "unit": "%", "dir": 1, "group": "量能",
     "desc": "近5日均量相对近20日均量的增幅。正值=近期放量，负值=缩量。"},
    {"key": "turnover", "label": "换手率", "unit": "%", "dir": 1, "group": "量能",
     "desc": "当日换手率，衡量筹码交换与交投活跃度。"},
    {"key": "amount", "label": "成交额", "unit": "亿", "dir": 1, "group": "量能",
     "desc": "当日成交金额，衡量资金关注度与流动性。"},
    {"key": "vol_20", "label": "20日波动", "unit": "%", "dir": -1, "group": "波动",
     "desc": "近20日日收益率年化波动率，越低越稳（低波因子）。"},
    {"key": "high_gap60", "label": "距60日高点", "unit": "%", "dir": 1, "group": "波动",
     "desc": "现价相对近60日最高价的位置，0 附近=贴近前高；越接近0相对越强势。"},
    {"key": "pe_ttm", "label": "PE(TTM)", "unit": "", "dir": -1, "group": "估值",
     "desc": "滚动市盈率，越低越便宜；亏损（≤0）视为无效值不参与排名。"},
    {"key": "pb", "label": "PB", "unit": "", "dir": -1, "group": "估值",
     "desc": "市净率，越低越接近净资产；≤0 视为无效值不参与排名。"},
    {"key": "float_mv", "label": "流通市值", "unit": "亿", "dir": 0, "group": "规模",
     "desc": "流通市值。衡量盘子大小与资金容量，方向中性。"},
]

# 综合因子：由若干单因子的链内分位等权平均得到（0–100，越高越符合该风格）
COMPOSITE_FACTORS = [
    {"key": "score_mom", "label": "动量综合", "unit": "分", "dir": 1, "group": "综合",
     "desc": "当日、5日、20日、60日动量的等权分位均值（0–100）。分数越高，短中线动量越强。",
     "parts": ["chg_1d", "mom_5", "mom_20", "mom_60"]},
    {"key": "score_trend", "label": "趋势量能", "unit": "分", "dir": 1, "group": "综合",
     "desc": "MA20乖离、均线多头、量能放大、距60日高点的等权分位均值。分数越高，趋势与量能配合越好。",
     "parts": ["ma_bias20", "ma_align", "vol_surge", "high_gap60"]},
    {"key": "score_lowvol", "label": "低波稳健", "unit": "分", "dir": 1, "group": "综合",
     "desc": "20日波动（低波更优）与距60日高点的等权分位均值。分数越高，走势越稳且靠近前高。",
     "parts": ["vol_20", "high_gap60"]},
    {"key": "score_value", "label": "估值性价比", "unit": "分", "dir": 1, "group": "综合",
     "desc": "PE(TTM) 与 PB（越低越优）的等权分位均值。分数越高，相对同链其他公司越便宜。",
     "parts": ["pe_ttm", "pb"]},
]

ALL_FACTORS = FACTORS + COMPOSITE_FACTORS
FACTOR_MAP = {f["key"]: f for f in ALL_FACTORS}
FACTOR_GROUPS = ["综合", "动量", "趋势", "量能", "波动", "估值", "规模"]

# ---------------------------------------------------------------------------
# 名称 → 代码解析（缓存到 data/chain_research_codes.json）
# ---------------------------------------------------------------------------
_CODE_CACHE = {}
_CODE_LOCK = threading.Lock()
_SMARTBOX = "https://smartbox.gtimg.cn/s3/"


def _load_code_cache():
    global _CODE_CACHE
    try:
        with open(CODE_CACHE_FILE, encoding="utf-8") as f:
            _CODE_CACHE = json.load(f)
    except Exception:
        _CODE_CACHE = {}


def _save_code_cache():
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = CODE_CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_CODE_CACHE, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CODE_CACHE_FILE)
    except Exception:
        pass


def _name_match(resolved, query):
    a = (resolved or "").strip().upper()
    b = (query or "").strip().upper()
    if not a or not b:
        return False
    if a == b:
        return True
    # 腾讯名称可能带 U / W / -U 等后缀（未盈利/同股不同权）
    return a.startswith(b) and len(a) - len(b) <= 4


def _resolve_one(name):
    """单个股票名称 → sina key（sh/sz/bj + 6位）。失败返回 None。"""
    # 1) 腾讯 smartbox 名称搜索（快、无需 key）
    try:
        r = requests.get(_SMARTBOX, params={"v": "2", "q": name, "t": "all"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        r.encoding = "gbk"
        m = re.search(r'v_hint="([^"]*)"', r.text or "")
        if m and m.group(1) != "N":
            for part in m.group(1).split("^"):
                f = part.split("~")
                if len(f) < 5:
                    continue
                mkt, num, nm = f[0].lower(), f[1], f[2]
                if mkt not in ("sh", "sz", "bj") or not re.fullmatch(r"\d{6}", num):
                    continue
                if "\\u" in nm:
                    try:
                        nm = nm.encode("utf-8").decode("unicode_escape")
                    except Exception:
                        pass
                if _name_match(nm, name):
                    return {"key": mkt + num, "code": f"{num}.{mkt.upper()}"}
    except Exception:
        pass
    # 2) Fuyao 全量代码表兜底
    try:
        for it in fuyao.search_stocks(name, 5):
            if _name_match(it.get("name"), name) and it.get("key"):
                return {"key": it["key"], "code": it.get("thscode") or ""}
    except Exception:
        pass
    return None


def _resolve_names(names):
    """批量解析名称 → {name: {key, code}}，结果持久化。"""
    with _CODE_LOCK:
        if not _CODE_CACHE:
            _load_code_cache()
        missing = [n for n in names if n not in _CODE_CACHE]
        if missing:
            with ThreadPoolExecutor(max_workers=8) as ex:
                results = list(ex.map(_resolve_one, missing))
            changed = False
            for n, res in zip(missing, results):
                if res:
                    _CODE_CACHE[n] = res
                    changed = True
            if changed:
                _save_code_cache()
        return {n: _CODE_CACHE.get(n) for n in names if _CODE_CACHE.get(n)}


# ---------------------------------------------------------------------------
# 日 K 拉取与因子计算
# ---------------------------------------------------------------------------
_SINA_KLINE = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
_KLINE_HEADERS = {"Referer": "https://finance.sina.com.cn", "User-Agent": "Mozilla/5.0"}
_KLINE_CACHE = {}
_KLINE_TTL = 600
_KLINE_LOCK = threading.Lock()


def _fetch_kline(key, datalen=130):
    now = time.time()
    with _KLINE_LOCK:
        c = _KLINE_CACHE.get(key)
        if c and now - c["ts"] < _KLINE_TTL:
            return c["data"]
    try:
        r = requests.get(_SINA_KLINE, params={"symbol": key, "scale": 240, "ma": "no", "datalen": datalen},
                         headers=_KLINE_HEADERS, timeout=15)
        raw = r.json()
        if not isinstance(raw, list) or len(raw) < 2:
            return None
        data = {
            "dates": [d["day"][:10] for d in raw],
            "open": [float(d["open"]) for d in raw],
            "high": [float(d["high"]) for d in raw],
            "low": [float(d["low"]) for d in raw],
            "close": [float(d["close"]) for d in raw],
            "volume": [float(d["volume"]) for d in raw],
        }
    except Exception:
        return None
    with _KLINE_LOCK:
        _KLINE_CACHE[key] = {"data": data, "ts": now}
    return data


def _ma(vals, n):
    return sum(vals[-n:]) / n if len(vals) >= n else None


def _rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gains, losses = 0.0, 0.0
    for i in range(-n, 0):
        d = closes[i] - closes[i - 1]
        if d >= 0:
            gains += d
        else:
            losses -= d
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - 100 / (1 + rs)


def _kline_factors(k):
    """由日 K 计算价格/量能类因子，返回 dict（部分可能为 None）。"""
    out = {}
    if not k or len(k.get("close", [])) < 30:
        return out
    c = k["close"]
    h = k["high"]
    v = k["volume"]
    last = c[-1]

    def ret(n):
        if len(c) <= n or c[-1 - n] <= 0:
            return None
        return round((last / c[-1 - n] - 1) * 100, 2)

    out["mom_5"] = ret(5)
    out["mom_20"] = ret(20)
    out["mom_60"] = ret(60)

    ma5, ma10, ma20, ma60 = _ma(c, 5), _ma(c, 10), _ma(c, 20), _ma(c, 60)
    out["ma_bias20"] = round((last / ma20 - 1) * 100, 2) if ma20 else None
    if ma60:
        checks = [last > ma5, ma5 > ma10, ma10 > ma20, ma20 > ma60]
        out["ma_align"] = int(sum(bool(x) for x in checks))
    else:
        out["ma_align"] = None

    rsi = _rsi(c, 14)
    out["rsi_14"] = round(rsi, 1) if rsi is not None else None

    if len(v) >= 20:
        v5 = sum(v[-5:]) / 5
        v20 = sum(v[-20:]) / 20
        out["vol_surge"] = round((v5 / v20 - 1) * 100, 2) if v20 > 0 else None

    if len(c) >= 21:
        rets = [c[i] / c[i - 1] - 1 for i in range(len(c) - 20, len(c)) if c[i - 1] > 0]
        if len(rets) >= 2:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
            out["vol_20"] = round(math.sqrt(var) * math.sqrt(250) * 100, 1)

    if len(h) >= 2:
        hi = max(h[-60:]) if len(h) >= 60 else max(h)
        out["high_gap60"] = round((last / hi - 1) * 100, 2) if hi > 0 else None
    return out


def _valid_value(key, v):
    if v is None:
        return False
    if key in ("pe_ttm", "pb") and v <= 0:
        return False
    return True


# ---------------------------------------------------------------------------
# 构建产业链横截面
# ---------------------------------------------------------------------------
_RESP_CACHE = {}
_RESP_TTL = 75
_RESP_LOCK = threading.Lock()


def chains_catalog():
    out = []
    for c in RESEARCH_CHAINS:
        segs = [{"id": s["id"], "name": s["name"], "stage": s.get("stage", ""), "count": len(s["stocks"])}
                for s in c["segments"]]
        out.append({"id": c["id"], "name": c["name"], "icon": c.get("icon", ""),
                    "summary": c.get("summary", ""), "note": c.get("note", ""),
                    "total": len({n for s in c["segments"] for n in s["stocks"]}),
                    "segments": segs})
    return {"source": "研究知识库", "items": out}


def build_chain(chain_id="humanoid", force=False):
    c = CHAIN_MAP.get(chain_id)
    if not c:
        raise KeyError(chain_id)
    now = time.time()
    if not force:
        cached = _RESP_CACHE.get(chain_id)
        if cached and now - cached["ts"] < _RESP_TTL:
            return cached["data"]

    # 1) 名称 → 代码
    names = []
    for s in c["segments"]:
        for n in s["stocks"]:
            if n not in names:
                names.append(n)
    resolved = _resolve_names(names)
    missing_names = [n for n in names if n not in resolved]

    # 2) 实时行情（腾讯批量）
    thscodes = [resolved[n]["code"] for n in names if n in resolved]
    quotes = crossrank._tencent_quotes(thscodes) if thscodes else {}

    # 3) 日 K 并发拉取 + 因子
    keys = [resolved[n]["key"] for n in names if n in resolved]
    with ThreadPoolExecutor(max_workers=12) as ex:
        klines = list(ex.map(_fetch_kline, keys))
    kline_map = dict(zip(keys, klines))

    rows = []
    row_map = {}
    seg_meta = []
    for seg in c["segments"]:
        seg_rows = []
        for nm in seg["stocks"]:
            info = resolved.get(nm)
            if not info:
                continue
            key, code = info["key"], info["code"]
            membership = {"id": seg["id"], "name": seg["name"], "stage": seg.get("stage", "")}
            # 一家公司可出现在多个图谱节点，但全链横截面只保留一条记录。
            if code in row_map:
                row = row_map[code]
                if not any(m["id"] == seg["id"] for m in row["segments"]):
                    row["segments"].append(membership)
                seg_rows.append(row)
                continue
            q = quotes.get(code) or {}
            kf = _kline_factors(kline_map.get(key))
            vals = {f["key"]: None for f in FACTORS}
            vals.update(kf)
            vals["chg_1d"] = q.get("change")
            vals["turnover"] = q.get("turnover")
            vals["amount"] = round(q["amount"], 2) if q.get("amount") is not None else None
            vals["pe_ttm"] = q.get("pe_ttm")
            vals["pb"] = q.get("pb")
            vals["float_mv"] = q.get("float_mv")
            for k in list(vals.keys()):
                if not _valid_value(k, vals[k]):
                    vals[k] = None
            row = {
                "code": code, "key": key, "name": q.get("name") or nm,
                "segment": seg["name"], "segment_id": seg["id"], "stage": seg.get("stage", ""),
                "segments": [membership],
                "price": q.get("price"), "change": q.get("change"),
                "vals": vals, "pct": {}, "rank": {},
            }
            rows.append(row)
            row_map[code] = row
            seg_rows.append(row)
        seg_meta.append((seg, seg_rows))

    # 4) 单因子：链内分位（0-100，越高越优）与名次（1=最优）
    for f in FACTORS:
        k, d = f["key"], f["dir"]
        valid = [r for r in rows if r["vals"].get(k) is not None]
        # 从差到好排序，便于赋分位
        valid.sort(key=lambda r: r["vals"][k], reverse=(d < 0))
        n = len(valid)
        for i, r in enumerate(valid):
            r["pct"][k] = round(i / (n - 1) * 100, 1) if n > 1 else 50.0
            r["rank"][k] = n - i  # 最好的排第 1

    # 5) 综合因子：分位等权平均
    for cf in COMPOSITE_FACTORS:
        k = cf["key"]
        valid = []
        for r in rows:
            ps = [r["pct"][p] for p in cf["parts"] if p in r["pct"] and r["pct"][p] is not None]
            if not ps:
                continue
            r["vals"][k] = round(sum(ps) / len(ps), 1)
            valid.append(r)
        valid.sort(key=lambda r: r["vals"][k])
        n = len(valid)
        for i, r in enumerate(valid):
            r["pct"][k] = round(i / (n - 1) * 100, 1) if n > 1 else 50.0
            r["rank"][k] = n - i

    # 6) 环节统计
    segments = []
    for seg, seg_rows in seg_meta:
        chs = [r["change"] for r in seg_rows if r.get("change") is not None]
        avg = round(sum(chs) / len(chs), 2) if chs else None
        best = max(seg_rows, key=lambda r: r["change"] if r.get("change") is not None else -1e9, default=None)
        segments.append({
            "id": seg["id"], "name": seg["name"], "stage": seg.get("stage", ""),
            "desc": seg.get("desc", ""),
            "count": len(seg["stocks"]), "resolved": len(seg_rows),
            "avg_change": avg,
            "up": sum(1 for x in chs if x > 0), "down": sum(1 for x in chs if x < 0),
            "leader": {"name": best["name"], "key": best["key"], "change": best["change"]} if best else None,
        })

    # 7) 整体统计
    chs = [r["change"] for r in rows if r.get("change") is not None]
    amt = sum(r["vals"].get("amount") or 0 for r in rows)
    ranked_segs = [s for s in segments if s["avg_change"] is not None]
    best_seg = max(ranked_segs, key=lambda s: s["avg_change"]) if ranked_segs else None
    worst_seg = min(ranked_segs, key=lambda s: s["avg_change"]) if ranked_segs else None
    by_chg = sorted([r for r in rows if r.get("change") is not None], key=lambda r: r["change"], reverse=True)
    stats = {
        "total": len(rows), "up": sum(1 for x in chs if x > 0), "down": sum(1 for x in chs if x < 0),
        "flat": sum(1 for x in chs if x == 0),
        "avg_change": round(sum(chs) / len(chs), 2) if chs else None,
        "amount": round(amt, 2),
        "best_segment": best_seg, "worst_segment": worst_seg,
        "top_gainer": {"name": by_chg[0]["name"], "key": by_chg[0]["key"], "change": by_chg[0]["change"]} if by_chg else None,
        "top_loser": {"name": by_chg[-1]["name"], "key": by_chg[-1]["key"], "change": by_chg[-1]["change"]} if by_chg else None,
    }

    rows.sort(key=lambda r: r["change"] if r.get("change") is not None else -1e9, reverse=True)
    data = {
        "id": c["id"], "name": c["name"], "icon": c.get("icon", ""),
        "summary": c.get("summary", ""), "note": c.get("note", ""),
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": "腾讯实时行情 + 新浪日K（本地计算因子）",
        "source_mode": "韭研公社公开资料联动（非官方实时API）",
        "jiuyan_url": c.get("jiuyan_url", "https://www.jiuyangongshe.com/industryChain"),
        "sources": c.get("sources", []), "map_lanes": c.get("map_lanes", []),
        "factors": ALL_FACTORS, "groups": FACTOR_GROUPS,
        "segments": segments, "stats": stats, "rows": rows,
        "missing": missing_names,
    }
    with _RESP_LOCK:
        _RESP_CACHE[chain_id] = {"data": data, "ts": now}
    return data
