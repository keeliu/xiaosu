"""需求澄清：受控文本抽取、画像草稿、缺口问题、假设与冲突、G0 前校验。

设计原则（与 spec 对齐）：
- 只从原文证据抽取；裸词（“防火/耐热/韧性好/成本敏感”）只产生缺口，不写默认阈值；
- 每轮最多 3 个问题，阻断级（身份/关键硬约束/测试条件）优先于可后置偏好；
- 用户回答“不知道/请推荐/不确定”只记 assumed + 验证方式，不生成具体阈值；
- 冲突显式并列，不自动消解；用户明确“以最新为准/保持原值”后才关闭；
- 本模块无数据库依赖，调用方负责持久化 profile_draft_json。
"""
from __future__ import annotations

import copy
import re
from typing import Any

from ..db_types import utcnow

SCHEMA_VERSION = "1.0"

GAP_ORDER = [
    "q-identity",
    "q-application",
    "q-process",
    "q-flame",
    "q-heat",
    "q-toughness",
    "q-compliance",
    "q-cost",
    "q-color",
]

GAP_SPECS: dict[str, dict[str, Any]] = {
    "q-identity": {
        "id": "q-identity",
        "field": "identity.material_name",
        "dimension": "物料身份",
        "question": "物料身份：是否指定牌号/通用名，还是由产品库匹配？",
        "hint": "如：PA66-GF30；若暂无指定可选“由产品库匹配（不指定）”。",
        "options": ["由产品库匹配（不指定）", "指定牌号/通用名（请填写）", "不知道/请推荐"],
        "blocking": True,
        "verification": "身份线索需在匹配/验证阶段确认；不构成材料结论",
        "property_code": "identity.material_name",
    },
    "q-application": {
        "id": "q-application",
        "field": "application_tags",
        "dimension": "应用场景",
        "question": "该需求用于什么应用场景或部件？",
        "hint": "如：洗衣机门锁支架、汽车连接器、小家电外壳。",
        "options": ["洗衣机门锁支架", "汽车结构件", "小家电外壳", "不知道/请推荐"],
        "blocking": True,
        "verification": "应用场景需在验证计划中由业务方确认",
        "property_code": "application_tags",
    },
    "q-process": {
        "id": "q-process",
        "field": "identity.process",
        "dimension": "成型工艺",
        "question": "成型工艺与工艺门槛是什么？",
        "hint": "如：注塑；若不确定可选“不知道/请推荐”。",
        "options": ["注塑", "挤出", "吹塑", "模压", "不知道/请推荐"],
        "blocking": True,
        "verification": "成型工艺门槛需由工艺工程师确认",
        "property_code": "process",
    },
    "q-flame": {
        "id": "q-flame",
        "field": "constraints.ul94",
        "dimension": "阻燃",
        "question": "阻燃要求：需要什么 UL 94 等级、在什么试样厚度下测试？",
        "hint": "请同时给出等级与厚度，如：V-0, 1.5mm；只有“防火”或只给等级都不构成硬约束。",
        "options": ["V-0, 1.5mm", "V-0, 0.8mm", "V-2, 1.5mm", "不知道/请推荐"],
        "blocking": True,
        "verification": "阻燃等级与厚度需以 UL 94 测试报告/供应商 TDS 验证",
        "property_code": "ul94",
    },
    "q-heat": {
        "id": "q-heat",
        "field": "constraints.heat_aging_retention",
        "dimension": "耐热与湿热老化",
        "question": "耐热/热老化要求：温度、时长、介质与性能保持率分别是多少？",
        "hint": "如：85℃ 湿热 1000h，保持率≥80%；缺少保持率或测试条件时只记录缺口，不写默认阈值。",
        "options": ["85℃ 湿热 1000h，保持率≥80%", "120℃ 热空气 1000h，保持率≥70%", "不知道/请推荐"],
        "blocking": True,
        "verification": "热老化条件与保持率需以 IEC 60216 / 供应商 TDS 或实测验证",
        "property_code": "heat_aging_retention",
    },
    "q-toughness": {
        "id": "q-toughness",
        "field": "constraints.notched_izod",
        "dimension": "韧性",
        "question": "韧性要求：缺口冲击强度或断裂伸长率的目标是多少？",
        "hint": "如：缺口冲击 ≥ 8 kJ/m²（23℃）；或断裂伸长率 ≥ 30%。未注明测试温度时按 23℃ 常温演示口径记为待验证假设。",
        "options": ["缺口冲击 ≥ 8 kJ/m²", "断裂伸长率 ≥ 30%", "不知道/请推荐"],
        "blocking": True,
        "verification": "韧性数据需以 ISO 180 / ISO 527 或供应商 TDS 在对应温度下验证",
        "property_code": "notched_izod",
    },
    "q-compliance": {
        "id": "q-compliance",
        "field": "constraints.compliance",
        "dimension": "法规/合规",
        "question": "法规/合规门槛：需要满足哪些合规要求？",
        "hint": "如：RoHS、REACH、无卤、食品接触（GB 4806）。",
        "options": ["RoHS、REACH", "RoHS、REACH、无卤", "不知道/请推荐"],
        "blocking": True,
        "verification": "合规状态需以第三方检测报告/供应商声明验证",
        "property_code": "compliance",
    },
    "q-cost": {
        "id": "q-cost",
        "field": "constraints.cost",
        "dimension": "成本",
        "question": "成本目标：单件成本上限是多少？口径是否含税、是否含模具摊销？",
        "hint": "如：≤ ¥18/件，含税，不含模具摊销。",
        "options": ["≤ ¥18/件，含税，不含模具摊销", "≤ ¥15/件，含税，不含模具摊销", "不知道/请推荐"],
        "blocking": False,
        "verification": "成本为目标值，需按实际配方/工艺/采购价核算",
        "property_code": "cost",
    },
    "q-color": {
        "id": "q-color",
        "field": "identity.appearance",
        "dimension": "颜色/外观",
        "question": "颜色/外观有什么偏好？",
        "hint": "如：浅灰、白色、本色；颜色为偏好项，可取舍。",
        "options": ["浅灰", "白色", "本色", "不知道/请推荐"],
        "blocking": False,
        "verification": "颜色为偏好项，需以实物色板/色差仪确认",
        "property_code": "color",
    },
}

UNKNOWN_WORDS = (
    "不知道", "不清楚", "不确定", "请推荐", "你推荐", "待定", "随便", "暂无", "没要求", "无要求",
    "都可以", "由你", "没有要求", "无偏好", "不确定", "不太清楚", "给个建议", "推荐一下",
)
USE_NEW_WORDS = (
    "以最新", "按最新", "以新值", "按新值", "以本次为准", "按本次", "覆盖", "确认修改", "确认更新",
    "接受新值", "改为最新", "用新值", "就按新", "以新的为准", "按新的", "以最新值", "更新为",
)
KEEP_OLD_WORDS = ("保持原值", "以原值为准", "保留原值", "不修改", "维持原", "按原值", "以原", "保持原")

# ---------------------------------------------------------------- 正则
_UL94_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])(5VA|5VB|V-?2|V-?1|V-?0|HB)(?![A-Za-z0-9])", re.I)
_FLAME_RE = re.compile(r"防火|阻燃|难燃|自熄|离火自熄|UL\s*94|UL94|阻燃等级|阻燃要求|V-?0(?![A-Za-z0-9])", re.I)
_HEAT_RE = re.compile(r"耐热|耐高温|热老化|湿热|耐温|长期使用温度|工作温度|高温|热稳定|热变形|HDT|热空气|烘箱老化", re.I)
_TOUGH_RE = re.compile(r"冲击|韧性|抗冲|缺口|伸长率|断裂伸长|不断裂|脆裂|跌落|抗震|耐摔|抗弯", re.I)
_COST_RE = re.compile(r"成本|价格|单价|预算|降本|便宜|性价比|元\s*/\s*(?:件|个|只|套)|[¥￥]|成本敏感|价格敏感", re.I)
_COMPLIANCE_RE = re.compile(
    r"RoHS|REACH|合规|环保|法规|认证|食品接触|FDA|LFGB|无卤|卤素|可回收|加州65|Prop\s*65|PAHs|GB\s*4806|GB\s*31604|IEC\s*61249",
    re.I,
)
_PROCESS_RE = re.compile(r"注塑|挤出|吹塑|模压|压延|滚塑|3D\s*打印|发泡|吸塑|热成型|成型|工艺|加工", re.I)
_STRUCT_RE = re.compile(r"支架|卡扣|结构件|外壳|壳体|齿轮|连接器|接插件|家电|洗衣机|冰箱|空调|汽车|电子|电器|电动工具|管件|框架", re.I)
_COLOR_RE = re.compile(
    r"颜色|浅灰|深灰|银灰|灰色|米白|米色|白色|黑色|乳白|本色|透明|配色|色差|外观|色号|色母|蓝色|红色|绿色|黄色|橙色|紫色|棕色", re.I
)
_APP_GROUPS: list[tuple[str, list[str]]] = [
    ("洗衣机", ["洗衣机", "家电"]), ("洗碗机", ["洗碗机", "家电"]), ("热水器", ["热水器", "家电"]),
    ("微波炉", ["微波炉", "家电"]), ("电饭煲", ["电饭煲", "家电"]), ("吸尘器", ["吸尘器", "家电"]),
    ("小家电", ["小家电", "家电"]), ("冰箱", ["冰箱", "家电"]), ("空调", ["空调", "家电"]), ("家电", ["家电"]),
    ("汽车", ["汽车", "汽车零部件"]), ("新能源", ["新能源"]), ("电池", ["电池"]), ("充电桩", ["充电桩"]),
    ("储能", ["储能"]), ("光伏", ["光伏"]), ("电动工具", ["电动工具"]), ("工具", ["工具"]),
    ("连接器", ["连接器", "电子电气"]), ("接插件", ["连接器", "电子电气"]), ("电子", ["电子电气"]), ("电气", ["电子电气"]),
    ("支架", ["支架", "结构件"]), ("卡扣", ["卡扣", "结构件"]), ("外壳", ["外壳", "结构件"]), ("壳体", ["外壳", "结构件"]),
    ("结构件", ["结构件"]), ("齿轮", ["齿轮", "传动"]), ("管材", ["管材"]), ("薄膜", ["薄膜"]), ("包装", ["包装"]),
    ("食品", ["食品接触"]), ("医疗", ["医疗"]), ("玩具", ["玩具"]), ("办公", ["办公设备"]), ("机器人", ["机器人"]),
    ("无人机", ["无人机"]), ("卫浴", ["卫浴"]), ("灯具", ["灯具"]), ("电机", ["电机"]), ("泵阀", ["泵阀"]),
    ("线缆", ["线缆"]), ("建筑", ["建筑"]), ("农业", ["农业"]), ("日用品", ["日用品"]), ("运动器材", ["运动器材"]),
]
_APP_GROUPS_SORTED = sorted(_APP_GROUPS, key=lambda kv: len(kv[0]), reverse=True)

_COLOR_NAMES = [
    "浅灰", "深灰", "银灰", "灰色", "米白", "米色", "乳白", "白色", "黑色", "本色", "透明", "蓝色", "深蓝", "浅蓝",
    "红色", "绿色", "黄色", "橙色", "紫色", "棕色", "咖啡色", "银白",
]
_MATERIAL_RE = re.compile(
    r"(?<![A-Za-z0-9])("
    r"PA66|PA6|PA46|PA12|PA11|PA610|PA1010|PA|ABS|PC/ABS|PC/PBT|PC|PPO/PS|PPO|PPS|PBT|PET|POM|PMMA|PS|SAN|ASA|PVC|"
    r"TPE|TPU|TPV|PLA|EVA|HDPE|LDPE|LLDPE|LCP|PEEK|PEI|PTFE|PVDF|PP|PE|SEBS|SBS"
    r")(?![A-Za-z0-9])",
    re.I,
)
_MATERIAL_LABEL_RE = re.compile(
    r"(?:牌号|材料牌号|指定牌号|材料名称|材质|基体|通用名)\s*[:：]\s*([A-Za-z0-9][A-Za-z0-9+\-./()（） ]{0,30})"
)
_MATERIAL_MATCH_PHRASE = re.compile(r"由产品库匹配|不指定(?:牌号|材料|基体)?|牌号不限|材料不限|通用牌号|不指定")
_CN_MATERIAL_MAP = {
    "聚丙烯": "PP", "聚乙烯": "PE", "聚碳酸酯": "PC", "聚甲醛": "POM", "聚苯硫醚": "PPS",
    "聚醚醚酮": "PEEK", "聚乳酸": "PLA", "丙烯腈-丁二烯-苯乙烯": "ABS",
}
_PROCESS_NAMES = ["注塑", "挤出", "吹塑", "模压", "压延", "滚塑", "3D打印", "发泡", "吸塑", "热成型"]


def _now_iso() -> str:
    return utcnow().isoformat()


def _num(value: float) -> int | float:
    return int(value) if float(value).is_integer() else float(value)


def empty_profile() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "source": "guided",
        "scenario": "",
        "application_tags": [],
        "identity": {
            "material_name": "",
            "supplier": "",
            "category": "",
            "state": "",
            "appearance": "",
            "process": "",
            "applications": "",
            "compliance": [],
        },
        "constraints": [],
        "unknowns": [],
        "assumptions": [],
        "conflicts": [],
        "gap_questions": [],
        "external_exploration_authorized": False,
        "signals": {},
        "processed_sources": [],
        "notes": [],
    }


def normalize_profile(profile: dict[str, Any] | None) -> dict[str, Any]:
    base = empty_profile()
    if not isinstance(profile, dict):
        return base
    out = copy.deepcopy(base)
    out.update(copy.deepcopy(profile))
    ident = base["identity"]
    if isinstance(out.get("identity"), dict):
        ident.update(out["identity"])
    out["identity"] = ident
    for key in ("application_tags", "constraints", "unknowns", "assumptions", "conflicts", "gap_questions", "notes", "processed_sources"):
        if not isinstance(out.get(key), list):
            out[key] = []
    if not isinstance(out.get("signals"), dict):
        out["signals"] = {}
    for key in ("material_name", "supplier", "category", "state", "appearance", "process", "applications"):
        if out["identity"].get(key) is None:
            out["identity"][key] = ""
    if not isinstance(out["identity"].get("compliance"), list):
        out["identity"]["compliance"] = []
    return out


# ---------------------------------------------------------------- 抽取
def _find_application_tags(text: str) -> list[str]:
    tags: list[str] = []
    for keyword, mapped in _APP_GROUPS_SORTED:
        if keyword in text:
            for t in mapped:
                if t not in tags:
                    tags.append(t)
    # 保证大词优先带来的顺序稳定；去重
    return tags


def _norm_ul94(token: str) -> str:
    t = token.upper().replace(" ", "")
    if t in ("V0", "V1", "V2"):
        return f"V-{t[1]}"
    return t


def _extract_flame(text: str) -> dict[str, Any] | None:
    m = _UL94_TOKEN_RE.search(text)
    if not m:
        return None
    rating = _norm_ul94(m.group(1))
    tm = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm|毫米)", text, re.I)
    if not tm:
        return None
    thickness = float(tm.group(1))
    if thickness <= 0 or thickness > 50:
        return None
    std_match = re.search(r"(UL\s*94|IEC\s*60695[-\d]*|GB/T\s*2408[-\d]*)", text, re.I)
    standard = "UL 94"
    if std_match:
        raw = re.sub(r"\s+", " ", std_match.group(1)).strip()
        standard = raw.upper().replace("UL94", "UL 94") if raw.lower().startswith("ul") else raw
    th = _num(thickness)
    return {
        "id": "C-ul94",
        "dimension": "阻燃",
        "property_code": "ul94",
        "operator": "eq",
        "value": rating,
        "unit": "等级",
        "priority": "hard",
        "is_gate": False,
        "test_standard": standard,
        "condition": {"thickness_mm": th},
        "description": f"{th} mm 厚度下 UL 94 {rating}",
        "status": "confirmed",
        "evidence": None,
    }


def _extract_heat(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    # 热老化保持率：必须同时给出温度、时长与保持率，缺一不写约束
    ret_m = re.search(
        r"(?:保持率|保留率|性能保持率|性能保持)\s*(?:≥|>=|不低于|大于等于|至少|＞|>)?\s*(\d+(?:\.\d+)?)\s*%?", text
    )
    if ret_m is None:
        ret_m = re.search(r"(?:≥|>=|不低于|大于等于)\s*(\d+(?:\.\d+)?)\s*%\s*(?:的)?(?:性能)?(?:保持率|保留率)", text)
    temp_m = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:℃|°C|度)", text)
    dur_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:h|H|小时|hrs?)", text)
    if ret_m and temp_m and dur_m:
        retention = float(ret_m.group(1))
        temp = float(temp_m.group(1))
        duration = float(dur_m.group(1))
        if 0 <= retention <= 100 and 0 < duration <= 100000 and -60 <= temp <= 300:
            hum_m = re.search(r"(?:湿度|RH)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%?|(\d+(?:\.\d+)?)\s*%\s*RH", text, re.I)
            humidity = None
            if hum_m:
                humidity = float(hum_m.group(1) or hum_m.group(2))
            medium_explicit = True
            if "湿热" in text:
                medium = "湿热"
                if humidity is None:
                    humidity = 85.0  # 85/85 湿热口径（演示；在 description/verification 中说明）
            elif re.search(r"热空气|热风|烘箱|高温老化", text):
                medium = "热空气"
            elif "蒸汽" in text:
                medium = "蒸汽"
            elif re.search(r"水(?:中|煮)|热水", text):
                medium = "水"
            elif "油" in text:
                medium = "油"
            else:
                medium = "热空气"
                medium_explicit = False
            condition: dict[str, Any] = {"temperature_c": _num(temp), "duration_h": _num(duration), "medium": medium}
            if humidity is not None:
                condition["humidity_pct"] = _num(humidity)
            std_m = re.search(
                r"(IEC\s*60216[-\d]*|ISO\s*188[-\d]*|GB/T\s*7141[-\d]*|GB/T\s*3512[-\d]*|UL\s*746B)", text, re.I
            )
            std = re.sub(r"\s+", " ", std_m.group(1)).strip() if std_m else "IEC 60216 / 供应商 TDS（演示）"
            status = "confirmed"
            verification = None
            if not medium_explicit:
                status = "assumed"
                verification = "老化介质未在需求中明确，暂按“热空气”演示口径记录为待验证假设，需以供应商 TDS/实测确认"
            desc = f"{_num(temp)}℃ {medium}"
            if humidity is not None and medium == "湿热":
                desc += f"（{_num(humidity)}%RH）"
            desc += f"老化 {_num(duration)}h 后性能保持率 ≥ {_num(retention)}%"
            out.append(
                {
                    "id": "C-heat",
                    "dimension": "耐热与湿热老化",
                    "property_code": "heat_aging_retention",
                    "operator": ">=",
                    "value": _num(retention),
                    "unit": "%",
                    "priority": "hard",
                    "is_gate": False,
                    "test_standard": std,
                    "condition": condition,
                    "description": desc,
                    "status": status,
                    "verification": verification,
                    "evidence": None,
                }
            )
    # 热变形温度（仅当明确写“热变形温度/HDT”且给出载荷时）
    if re.search(r"热变形温度|HDT", text, re.I):
        hdt_m = re.search(r"(?:热变形温度|HDT)[^\d]{0,14}(?:≥|>=|不低于|大于等于|至少)?\s*(\d+(?:\.\d+)?)\s*(?:℃|°C|度)", text, re.I)
        load_m = re.search(r"(\d+(?:\.\d+)?)\s*MPa", text, re.I)
        if hdt_m and load_m:
            val = float(hdt_m.group(1))
            load = float(load_m.group(1))
            if 0 < val <= 400 and 0 < load <= 20:
                out.append(
                    {
                        "id": "C-hdt",
                        "dimension": "耐热",
                        "property_code": "hdt",
                        "operator": ">=",
                        "value": _num(val),
                        "unit": "°C",
                        "priority": "hard",
                        "is_gate": False,
                        "test_standard": "ISO 75 / GB/T 1634（演示）",
                        "condition": {"load_mpa": _num(load)},
                        "description": f"{_num(load)} MPa 载荷下热变形温度 ≥ {_num(val)}℃",
                        "status": "confirmed",
                        "evidence": None,
                    }
                )
    return out


def _extract_toughness(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    temp_m = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:℃|°C|度)", text)
    explicit_temp = float(temp_m.group(1)) if temp_m else None
    temp_val = explicit_temp if explicit_temp is not None else 23.0
    default_note = None
    if explicit_temp is None:
        default_note = "测试温度未在需求中给出，暂按 23℃ 常温（演示口径）记为待验证假设，需以对应温度下测试数据确认"

    izod_m = re.search(
        r"(?:缺口冲击强度|缺口冲击|冲击强度|悬臂梁(?:冲击)?|Izod|izod)[^\d]{0,14}(?:≥|>=|不低于|大于等于|至少|大于)?\s*(\d+(?:\.\d+)?)\s*(?:kJ\s*/\s*m²|kJ\s*/\s*m2|KJ/m2|kJ/㎡|千焦/平方米)",
        text,
        re.I,
    ) or re.search(r"(?:≥|>=)\s*(\d+(?:\.\d+)?)\s*(?:kJ\s*/\s*m²|kJ\s*/\s*m2)", text, re.I)
    if izod_m:
        val = float(izod_m.group(1))
        if 0 < val <= 200:
            std_m = re.search(r"(ISO\s*180[-\d:]*|GB/T\s*1843[-\d]*|ASTM\s*D256[-\d]*)", text, re.I)
            std = re.sub(r"\s+", " ", std_m.group(1)).strip() if std_m else "ISO 180 / GB/T 1843（演示）"
            out.append(
                {
                    "id": "C-izod",
                    "dimension": "韧性/抗冲击",
                    "property_code": "notched_izod",
                    "operator": ">=",
                    "value": _num(val),
                    "unit": "kJ/m²",
                    "priority": "hard",
                    "is_gate": False,
                    "test_standard": std,
                    "condition": {"temperature_c": _num(temp_val), "notch": "缺口"},
                    "description": f"{_num(temp_val)}℃ 下缺口冲击强度 ≥ {_num(val)} kJ/m²",
                    "status": "confirmed" if explicit_temp is not None else "assumed",
                    "verification": default_note,
                    "evidence": None,
                }
            )
    elong_m = re.search(
        r"(?:断裂伸长率|断裂标称应变|伸长率)[^\d]{0,12}(?:≥|>=|不低于|大于等于|至少|大于)?\s*(\d+(?:\.\d+)?)\s*%",
        text,
    )
    if elong_m:
        val = float(elong_m.group(1))
        if 0 < val <= 500:
            std_m = re.search(r"(ISO\s*527[-\d:]*|GB/T\s*1040[-\d]*|ASTM\s*D638[-\d]*)", text, re.I)
            std = re.sub(r"\s+", " ", std_m.group(1)).strip() if std_m else "ISO 527 / GB/T 1040（演示）"
            out.append(
                {
                    "id": "C-elongation",
                    "dimension": "韧性/延展",
                    "property_code": "elongation_at_break",
                    "operator": ">=",
                    "value": _num(val),
                    "unit": "%",
                    "priority": "hard",
                    "is_gate": False,
                    "test_standard": std,
                    "condition": {"temperature_c": _num(temp_val)},
                    "description": f"{_num(temp_val)}℃ 下断裂伸长率 ≥ {_num(val)}%",
                    "status": "confirmed" if explicit_temp is not None else "assumed",
                    "verification": default_note,
                    "evidence": None,
                }
            )
    return out


def _extract_cost(text: str) -> dict[str, Any] | None:
    candidates: list[tuple[int, float]] = []
    for m in re.finditer(r"[¥￥]\s*(\d+(?:\.\d+)?)", text):
        candidates.append((m.start(), float(m.group(1))))
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*元(?:\s*/\s*(?:件|个|只|套))?", text):
        candidates.append((m.start(), float(m.group(1))))
    for m in re.finditer(
        r"(?:成本|单价|预算|价格)(?:上限|目标|控制在|不超过|≤|<=|不高于|控制在)?\s*[:：]?\s*[¥￥]?\s*(\d+(?:\.\d+)?)", text
    ):
        candidates.append((m.start(), float(m.group(1))))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    value = candidates[0][1]
    if not (0 < value <= 100000):
        return None
    tax: bool | None = None
    if re.search(r"不含税|未税|不含增值税", text):
        tax = False
    elif "含税" in text:
        tax = True
    mold: bool | None = None
    if re.search(r"不含模具|模具另计|模具费另计|不含模具摊销|模具摊销另计", text):
        mold = False
    elif re.search(r"含模具|包含模具|模具摊销计入|含模具摊销", text):
        mold = True
    condition: dict[str, Any] = {}
    if tax is not None:
        condition["tax_included"] = tax
    if mold is not None:
        condition["include_mold_amortization"] = mold
    tax_txt = "含税" if tax is True else ("不含税" if tax is False else "税口径待确认")
    mold_txt = "含模具摊销" if mold is True else ("不含模具摊销" if mold is False else "模具摊销口径待确认")
    status = "confirmed" if (tax is not None and mold is not None) else "assumed"
    verification = None
    if status == "assumed":
        verification = "成本口径（含税/模具摊销）未完整给出，已按待验证假设计入；需业务确认后再作为目标成本"
    return {
        "id": "C-cost",
        "dimension": "成本",
        "property_code": "cost",
        "operator": "<=",
        "value": _num(value),
        "unit": "CNY/piece",
        "priority": "target",
        "is_gate": False,
        "test_standard": "",
        "condition": condition,
        "description": f"单件成本 ≤ ¥{_num(value)}（{tax_txt}，{mold_txt}）",
        "status": status,
        "verification": verification,
        "evidence": None,
    }


def _extract_compliance(text: str) -> list[str]:
    found: list[tuple[int, str]] = []
    patterns: list[tuple[str, str]] = [
        (r"RoHS\s*(?:2\.0|3\.0)?", "RoHS"),
        (r"REACH", "REACH"),
        (r"无卤(?:素)?|halogen[-\s]?free|IEC\s*61249", "无卤"),
        (r"FDA", "FDA"),
        (r"LFGB", "LFGB"),
        (r"GB\s*31604(?:\.\d+)?", "GB 31604"),
        (r"GB\s*4806(?:\.\d+)?", "GB 4806"),
        (r"加州65|Prop\s*65|CA\s*Prop\s*65", "加州65"),
        (r"PAHs", "PAHs"),
        (r"食品接触", "GB 4806"),
    ]
    for pat, label in patterns:
        for m in re.finditer(pat, text, re.I):
            found.append((m.start(), label))
    found.sort(key=lambda x: x[0])
    out: list[str] = []
    for _, label in found:
        if label not in out:
            out.append(label)
    return out


def _extract_process(text: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for name in _PROCESS_NAMES:
        m = re.search(re.escape(name).replace("3D", r"3D\s*"), text, re.I)
        if m:
            found.append((m.start(), name))
    found.sort(key=lambda x: x[0])
    out: list[str] = []
    for _, name in found:
        if name not in out:
            out.append(name)
    return out


def _extract_color(text: str) -> str:
    best: tuple[int, int, str] | None = None
    for name in sorted(_COLOR_NAMES, key=len, reverse=True):
        m = re.search(re.escape(name), text)
        if m:
            cand = (m.start(), -len(name), name)
            if best is None or cand < best:
                best = cand
    return best[2] if best else ""


def _extract_identity(text: str) -> dict[str, Any]:
    ident: dict[str, Any] = {}
    match_phrase = _MATERIAL_MATCH_PHRASE.search(text)
    material = ""
    m = _MATERIAL_LABEL_RE.search(text)
    if m:
        raw = m.group(1).strip()
        # 取第一个词（空格/中文括号前）
        token = re.split(r"[\s（(]", raw)[0].strip(" -/")
        if token and not re.match(r"^(?:要求|需要|需|暂无|待定|不限)", token):
            material = token
    if not material:
        mm = _MATERIAL_RE.search(text)
        if mm:
            material = mm.group(1).upper()
    if not material:
        for cn, code in _CN_MATERIAL_MAP.items():
            if cn in text:
                material = code
                break
    if material:
        ident["material_name"] = material
    elif match_phrase:
        ident["material_name"] = "由产品库匹配"
    compliance = _extract_compliance(text)
    if compliance:
        ident["compliance"] = compliance
    process = _extract_process(text)
    if process:
        ident["process"] = process[0]
    color = _extract_color(text)
    if color:
        ident["appearance"] = color
    return ident


def extract_from_text(text: str) -> dict[str, Any]:
    """受控抽取：返回 identity / constraints / application_tags / flags / notes。"""
    raw = (text or "").strip()
    flags = {
        "flame": bool(_FLAME_RE.search(raw)),
        "heat": bool(_HEAT_RE.search(raw)),
        "toughness": bool(_TOUGH_RE.search(raw)),
        "cost": bool(_COST_RE.search(raw)),
        "compliance": bool(_COMPLIANCE_RE.search(raw)),
        "process": bool(_PROCESS_RE.search(raw)),
        "structural": bool(_STRUCT_RE.search(raw)),
        "color": bool(_COLOR_RE.search(raw)),
    }
    identity = _extract_identity(raw)
    constraints: list[dict[str, Any]] = []
    flame = _extract_flame(raw)
    if flame:
        constraints.append(flame)
        flags["flame"] = True
    heats = _extract_heat(raw)
    if heats:
        constraints.extend(heats)
        flags["heat"] = True
    tough = _extract_toughness(raw)
    if tough:
        constraints.extend(tough)
        flags["toughness"] = True
    cost = _extract_cost(raw)
    if cost:
        constraints.append(cost)
        flags["cost"] = True
    compliance = identity.get("compliance") or []
    if compliance:
        constraints.append(
            {
                "id": "C-compliance",
                "dimension": "法规/合规",
                "property_code": "compliance",
                "operator": "contains_all",
                "value": list(compliance),
                "unit": "标准",
                "priority": "hard",
                "is_gate": True,
                "test_standard": "",
                "condition": {},
                "description": "合规门槛：" + "、".join(compliance),
                "status": "confirmed",
                "evidence": None,
            }
        )
        flags["compliance"] = True
    process = _extract_process(raw)
    if process:
        constraints.append(
            {
                "id": "C-process",
                "dimension": "成型工艺",
                "property_code": "process",
                "operator": "contains",
                "value": list(process),
                "unit": "工艺枚举",
                "priority": "hard",
                "is_gate": True,
                "test_standard": "",
                "condition": {},
                "description": "成型工艺门槛：" + "、".join(process),
                "status": "confirmed",
                "evidence": None,
            }
        )
        flags["process"] = True
    color = identity.get("appearance") or ""
    if color:
        constraints.append(
            {
                "id": "C-color",
                "dimension": "颜色/外观",
                "property_code": "color",
                "operator": "eq",
                "value": color,
                "unit": "",
                "priority": "preference",
                "is_gate": False,
                "test_standard": "",
                "condition": {},
                "description": f"外观颜色偏好：{color}（偏好项，可取舍）",
                "status": "confirmed",
                "evidence": None,
            }
        )
        flags["color"] = True
    app_tags = _find_application_tags(raw)
    return {
        "identity": identity,
        "constraints": constraints,
        "application_tags": app_tags,
        "flags": flags,
        "notes": [],
    }


# ---------------------------------------------------------------- 约束/冲突
def _condition_key(condition: dict[str, Any] | None) -> str:
    if not condition:
        return ""
    items = []
    for k in sorted(condition or {}):
        v = condition[k]
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        items.append(f"{k}={v}")
    return ";".join(items)


def _value_key(value: Any) -> str:
    if isinstance(value, list):
        return "[" + ",".join(sorted(str(x) for x in value)) + "]"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _constraint_equiv(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return (
        a.get("property_code") == b.get("property_code")
        and _value_key(a.get("value")) == _value_key(b.get("value"))
        and (a.get("operator") or "") == (b.get("operator") or "")
        and (a.get("unit") or "") == (b.get("unit") or "")
        and _condition_key(a.get("condition")) == _condition_key(b.get("condition"))
    )


def _drop_assumptions_for(profile: dict[str, Any], property_code: str) -> None:
    if not property_code:
        return
    # 兼容种子/历史数据中可能存在的字符串形式假设/未知项（保留不删除）
    profile["assumptions"] = [
        a for a in profile.get("assumptions", []) if not (isinstance(a, dict) and a.get("property_code") == property_code)
    ]
    profile["unknowns"] = [
        u for u in profile.get("unknowns", []) if not (isinstance(u, dict) and u.get("property_code") == property_code)
    ]


def _add_constraint(profile: dict[str, Any], new: dict[str, Any], source: str) -> dict[str, Any] | None:
    """加入约束；同属性不同值记为冲突并保留原值。返回新增/替换的约束或 None。"""
    prop = new.get("property_code")
    if not prop:
        return None
    incoming = copy.deepcopy(new)
    incoming.setdefault("status", "confirmed")
    incoming.setdefault("source", source)
    existing_list = profile.setdefault("constraints", [])
    same_prop = [c for c in existing_list if c.get("property_code") == prop]
    if any(_constraint_equiv(c, incoming) for c in same_prop):
        return None
    # 旧值为 assumed/unknown 时，以新值替换（补全信息）
    assumed = [c for c in same_prop if c.get("status") in ("assumed", "unknown")]
    if assumed and len(assumed) == len(same_prop):
        target = assumed[0]
        for c in assumed[1:]:
            existing_list.remove(c)
        idx = existing_list.index(target)
        incoming["id"] = target.get("id") or incoming.get("id")
        existing_list[idx] = incoming
        _drop_assumptions_for(profile, prop)
        return incoming
    if same_prop:
        existing = same_prop[0]
        # 已有未关闭冲突且新值与之相同 -> 去重
        for cf in profile.get("conflicts", []):
            if cf.get("property_code") == prop and cf.get("status", "open") == "open":
                inc = cf.get("incoming_constraint") or {}
                if _constraint_equiv(inc, incoming):
                    return None
        existing_view = {
            "value": existing.get("value"),
            "operator": existing.get("operator"),
            "unit": existing.get("unit"),
            "condition": existing.get("condition", {}),
            "test_standard": existing.get("test_standard", ""),
            "priority": existing.get("priority"),
            "description": existing.get("description", ""),
            "constraint_id": existing.get("id"),
        }
        incoming_view = {
            "value": incoming.get("value"),
            "operator": incoming.get("operator"),
            "unit": incoming.get("unit"),
            "condition": incoming.get("condition", {}),
            "test_standard": incoming.get("test_standard", ""),
            "priority": incoming.get("priority"),
            "description": incoming.get("description", ""),
            "constraint_id": incoming.get("id"),
        }
        conflict_id = f"conflict-{prop}-{len(profile.get('conflicts', [])) + 1}"
        profile.setdefault("conflicts", []).append(
            {
                "id": conflict_id,
                "field": f"constraints.{prop}",
                "property_code": prop,
                "dimension": incoming.get("dimension", existing.get("dimension", "")),
                "existing": existing_view,
                "incoming": incoming_view,
                "existing_constraint_id": existing.get("id"),
                "incoming_constraint": incoming,
                "status": "open",
                "message": f"“{existing.get('dimension') or prop}”出现冲突：原值 {existing.get('description') or existing.get('value')}；新值 {incoming.get('description') or incoming.get('value')}。请选择以最新值覆盖或保持原值。",
                "impact": "确认前不覆盖原硬约束，也不将新值写入画像；G0 基线确认将被阻止",
                "source": source,
                "created_at": _now_iso(),
            }
        )
        return None
    incoming.setdefault("id", f"C-{prop}")
    existing_list.append(incoming)
    _drop_assumptions_for(profile, prop)
    return incoming


def apply_text(profile: dict[str, Any], text: str, *, source: str = "text") -> dict[str, Any]:
    """把一段文本的受控抽取结果合并进画像；返回抽取结果（含 flags）。"""
    raw = (text or "").strip()
    if not raw:
        return {"identity": {}, "constraints": [], "application_tags": [], "flags": {}, "notes": []}
    ex = extract_from_text(raw)
    signals = profile.setdefault("signals", {})
    for k, v in ex["flags"].items():
        signals[k] = bool(signals.get(k) or v)
    if ex["application_tags"]:
        profile["application_tags"] = list(
            dict.fromkeys([*profile.get("application_tags", []), *ex["application_tags"]])
        )
    ident = profile.setdefault("identity", {})
    for k, v in ex["identity"].items():
        if k == "compliance":
            if isinstance(v, list) and v:
                merged = list(dict.fromkeys([*ident.get("compliance", []), *v]))
                ident["compliance"] = merged
            continue
        if k == "material_name":
            if v == "由产品库匹配":
                if not ident.get("material_name"):
                    ident["material_name"] = v
            elif v and (
                not ident.get("material_name")
                or ident.get("material_name") in ("由产品库匹配", "待确认（未指定牌号）", "待确认")
            ):
                # 后续明确给出的牌号可覆盖先前的假设/未知
                ident["material_name"] = v
            continue
        if v and not ident.get(k):
            ident[k] = v
    if not profile.get("scenario"):
        profile["scenario"] = raw[:240]
    added: list[dict[str, Any]] = []
    for c in ex["constraints"]:
        result = _add_constraint(profile, c, source)
        if result is not None:
            added.append(result)
    ex["added"] = added
    return ex


def apply_source(profile: dict[str, Any], source_key: str, text: str) -> dict[str, Any] | None:
    """幂等地应用一段来源文本（标题/描述/附件）；同一来源只抽取一次，避免覆盖用户后续修正。"""
    used = profile.setdefault("processed_sources", [])
    if source_key in used:
        return None
    result = apply_text(profile, text, source=source_key)
    used.append(source_key)
    return result


def freeze_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """冻结 / 对外返回的画像：去掉内部信号与抽取账本，保留约束、缺口、假设与冲突。"""
    p = normalize_profile(profile)
    out = copy.deepcopy(p)
    out.pop("signals", None)
    out.pop("processed_sources", None)
    return out


def resolve_conflicts(profile: dict[str, Any], text: str) -> list[dict[str, Any]]:
    """依据用户明确表述关闭冲突：以最新值覆盖 / 保持原值。返回被处理的冲突。"""
    open_conflicts = [c for c in profile.get("conflicts", []) if c.get("status", "open") == "open"]
    if not open_conflicts:
        return []
    t = text or ""
    use_new = any(word in t for word in USE_NEW_WORDS)
    keep_old = any(word in t for word in KEEP_OLD_WORDS)
    if use_new == keep_old:
        return []
    handled: list[dict[str, Any]] = []
    now = _now_iso()
    for cf in open_conflicts:
        prop = cf.get("property_code")
        if use_new:
            incoming = copy.deepcopy(cf.get("incoming_constraint") or {})
            if incoming:
                target = next((c for c in profile["constraints"] if c.get("id") == cf.get("existing_constraint_id")), None)
                if target is None:
                    target = next((c for c in profile["constraints"] if c.get("property_code") == prop), None)
                incoming["id"] = (target or {}).get("id") or incoming.get("id")
                incoming["status"] = incoming.get("status") or "confirmed"
                incoming["source"] = "user_conflict_resolution"
                if target is not None:
                    profile["constraints"][profile["constraints"].index(target)] = incoming
                else:
                    profile["constraints"].append(incoming)
                _drop_assumptions_for(profile, prop or "")
            cf["status"] = "resolved"
            cf["resolution"] = "以用户最新表述为准，覆盖原值"
        else:
            cf["status"] = "resolved"
            cf["resolution"] = "保持原值，丢弃新值"
        cf["resolved_at"] = now
        handled.append(cf)
    return handled


def _add_assumption(
    profile: dict[str, Any],
    gap: dict[str, Any],
    answer: str,
    *,
    property_code: str | None = None,
    confirmed: bool = False,
    confirmed_by: str | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    prop = property_code or gap.get("property_code") or GAP_SPECS.get(gap.get("id", ""), {}).get("property_code", "")
    entry = {
        "id": f"A-{gap['id']}",
        "gap_id": gap["id"],
        "field": gap.get("field", ""),
        "property_code": prop,
        "dimension": gap.get("dimension", ""),
        "question": gap.get("question", ""),
        "answer": answer,
        "assumption": f"“{gap.get('dimension') or gap.get('id')}”暂按未知/待验证假设处理，不生成默认阈值、标准或权重",
        "verification": gap.get("verification") or "需在验证计划中确认",
        "status": "pending_verification",
        "confirmed": bool(confirmed),
        "confirmed_by": confirmed_by,
        "confirmed_at": now if confirmed else None,
        "created_at": now,
    }
    profile["assumptions"] = [
        a for a in profile.get("assumptions", []) if not (isinstance(a, dict) and a.get("gap_id") == gap["id"])
    ]
    profile["assumptions"].append(entry)
    profile["unknowns"] = [
        u for u in profile.get("unknowns", []) if not (isinstance(u, dict) and u.get("question_id") == gap["id"])
    ]
    profile["unknowns"].append(
        {
            "question_id": gap["id"],
            "field": gap.get("field", ""),
            "property_code": prop,
            "reason": "user_unknown",
            "answer": answer,
            "note": "保持 unknown/待验证假设，不计为已确认事实",
        }
    )
    return entry


# ---------------------------------------------------------------- 缺口缺口
def _has_constraint(profile: dict[str, Any], prop: str, *, require_complete: bool = False) -> bool:
    for c in profile.get("constraints", []):
        if c.get("property_code") != prop:
            continue
        if c.get("status") not in ("confirmed", "assumed"):
            continue
        if require_complete:
            cond = c.get("condition") or {}
            if prop == "ul94":
                if not (c.get("value") and cond.get("thickness_mm") is not None):
                    continue
            if prop == "heat_aging_retention":
                if not (c.get("value") is not None and cond.get("temperature_c") is not None and cond.get("duration_h") is not None and cond.get("medium")):
                    continue
            if prop in ("notched_izod", "elongation_at_break"):
                if c.get("value") is None:
                    continue
        return True
    return False


def gap_is_resolved(gap_id: str, profile: dict[str, Any]) -> bool:
    ident = profile.get("identity") or {}
    if gap_id == "q-identity":
        name = (ident.get("material_name") or "").strip()
        return bool(name) and name not in ("由产品库匹配", "待确认（未指定牌号）", "待确认") and not name.startswith("待确认")
    if gap_id == "q-application":
        return bool(profile.get("application_tags"))
    if gap_id == "q-process":
        return bool(ident.get("process")) or _has_constraint(profile, "process")
    if gap_id == "q-flame":
        return _has_constraint(profile, "ul94", require_complete=True)
    if gap_id == "q-heat":
        return _has_constraint(profile, "heat_aging_retention", require_complete=True) or _has_constraint(profile, "hdt")
    if gap_id == "q-toughness":
        return _has_constraint(profile, "notched_izod") or _has_constraint(profile, "elongation_at_break")
    if gap_id == "q-compliance":
        return _has_constraint(profile, "compliance")
    if gap_id == "q-cost":
        return _has_constraint(profile, "cost")
    if gap_id == "q-color":
        return bool(ident.get("appearance")) or _has_constraint(profile, "color")
    return False


def _new_gap(gap_id: str) -> dict[str, Any]:
    spec = GAP_SPECS[gap_id]
    return {
        "id": spec["id"],
        "field": spec["field"],
        "dimension": spec["dimension"],
        "question": spec["question"],
        "hint": spec["hint"],
        "options": list(spec["options"]),
        "blocking": bool(spec["blocking"]),
        "priority": "blocking" if spec["blocking"] else "deferable",
        "property_code": spec["property_code"],
        "status": "open",
        "answer": None,
        "answered_at": None,
        "verification": spec["verification"],
        "note": "",
    }


def recompute_gaps(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """按触发信号补齐缺口、关闭已由画像内容解决的缺口，并按影响排序。"""
    normalized = normalize_profile(profile)
    # 原地更新：调用方（对话/分析/G0/详情）持有的 profile 需要看到补齐后的缺口与状态
    profile.clear()
    profile.update(normalized)
    signals = profile.get("signals") or {}
    gaps: list[dict[str, Any]] = profile.get("gap_questions", [])
    # 兼容种子/历史数据：未带 status 的缺口视为 open（前端同样以缺省 open 处理）
    for g in gaps:
        if isinstance(g, dict) and not g.get("status"):
            g["status"] = "open"
        if isinstance(g, dict) and g.get("blocking") is None:
            g["blocking"] = str(g.get("priority") or "").lower() in ("blocking", "blocker", "hard")
            g["priority"] = "blocking" if g["blocking"] else "deferable"
    by_id = {g["id"]: g for g in gaps}
    now = _now_iso()

    def ensure(gap_id: str) -> None:
        if gap_id in by_id:
            return
        if gap_is_resolved(gap_id, profile):
            return
        gap = _new_gap(gap_id)
        # 文本中明确“由产品库匹配/不指定”：按假设处理（不产生默认牌号）
        if gap_id == "q-identity" and (profile.get("identity") or {}).get("material_name") == "由产品库匹配":
            gap["status"] = "assumed"
            gap["answer"] = "由产品库匹配（来自需求文本）"
            gap["answered_at"] = now
            _add_assumption(profile, gap, gap["answer"])
        gaps.append(gap)
        by_id[gap_id] = gap

    ensure("q-identity")
    ensure("q-application")
    if signals.get("process") or signals.get("structural"):
        ensure("q-process")
    if signals.get("flame"):
        ensure("q-flame")
    if signals.get("heat"):
        ensure("q-heat")
    if signals.get("toughness") or signals.get("structural"):
        ensure("q-toughness")
    if signals.get("compliance"):
        ensure("q-compliance")
    if signals.get("cost"):
        ensure("q-cost")
    if signals.get("color"):
        ensure("q-color")

    for gap in gaps:
        if gap.get("status") != "answered" and gap_is_resolved(gap["id"], profile):
            previous = gap.get("status")
            gap["status"] = "answered"
            if previous == "assumed":
                gap["answer"] = "后续已补充明确值：" + (gap.get("answer") or "")
            elif not gap.get("answer"):
                gap["answer"] = "已由需求文本/附件/答复确认"
            gap["answered_at"] = gap.get("answered_at") or now
            gap["note"] = ""
            # 关闭对应假设/未知
            profile["assumptions"] = [
                a for a in profile.get("assumptions", []) if not (isinstance(a, dict) and a.get("gap_id") == gap["id"])
            ]
            profile["unknowns"] = [
                u for u in profile.get("unknowns", []) if not (isinstance(u, dict) and u.get("question_id") == gap["id"])
            ]
        elif gap.get("status") == "open" and gap.get("blocking") and gap_is_resolved(gap["id"], profile):
            gap["status"] = "answered"
            gap["answer"] = gap.get("answer") or "已由需求文本/附件/答复确认"
            gap["answered_at"] = now

    gaps.sort(key=lambda g: (GAP_ORDER.index(g["id"]) if g["id"] in GAP_ORDER else 999, g.get("id", "")))
    profile["gap_questions"] = gaps
    return gaps


def current_round(profile: dict[str, Any], limit: int = 3) -> list[dict[str, Any]]:
    """本轮最多 limit 个待答问题，阻断级优先，已回答/已假设的不重复。"""
    gaps = recompute_gaps(profile)
    open_gaps = [g for g in gaps if g.get("status") == "open"]
    # 阻断级在前，其余保持目录顺序
    open_gaps.sort(key=lambda g: (0 if g.get("blocking") else 1, GAP_ORDER.index(g["id"]) if g["id"] in GAP_ORDER else 999))
    return open_gaps[:limit]


def blocking_errors(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """G0 阻断项：未答阻断级缺口 + 未解决冲突。"""
    errors: list[dict[str, Any]] = []
    for g in profile.get("gap_questions", []):
        if g.get("status") == "open" and g.get("blocking"):
            errors.append(
                {
                    "field": g.get("field", ""),
                    "reason": "gap_open",
                    "question_id": g["id"],
                    "question": g.get("question", ""),
                    "blocking": True,
                }
            )
    for cf in profile.get("conflicts", []):
        if cf.get("status", "open") == "open":
            errors.append(
                {
                    "field": cf.get("field", ""),
                    "reason": "conflict_unresolved",
                    "conflict_id": cf.get("id"),
                    "property_code": cf.get("property_code"),
                    "message": cf.get("message", ""),
                }
            )
    return errors


def prepare_for_baseline(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """规范化约束状态并返回阻断错误；调用方在无错误时创建不可变基线。"""
    recompute_gaps(profile)
    errors = blocking_errors(profile)
    for idx, c in enumerate(profile.get("constraints", [])):
        st = c.get("status") or "confirmed"
        c["status"] = st
        if st not in ("confirmed", "assumed"):
            errors.append(
                {
                    "field": f"constraints[{idx}].status",
                    "reason": "unknown_constraint_status",
                    "property_code": c.get("property_code"),
                    "message": "unknown 不能进入基线；请确认或转为 assumed 并给出验证方式",
                }
            )
        if c.get("id") is None:
            c["id"] = f"C-{c.get('property_code') or idx}"
        if c.get("priority") not in ("hard", "target", "preference"):
            c["priority"] = "target" if c.get("property_code") == "cost" else "hard"
        if st == "assumed" and not (c.get("verification") or c.get("evidence")):
            c["verification"] = "G0 显式接受为待验证假设，需在验证计划/匹配阶段确认"
    # 关闭所有 assumed 缺口对应假设的确认信息（G0 即用户显式接受）
    now = _now_iso()
    for a in profile.get("assumptions", []):
        if isinstance(a, dict) and not a.get("confirmed"):
            a["confirmed"] = True
            a["confirmed_at"] = now
            a["status"] = "accepted_for_baseline"
    profile["schema_version"] = profile.get("schema_version") or SCHEMA_VERSION
    return errors


# ---------------------------------------------------------------- 回答处理
def _clean_answer(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "、".join(str(v) for v in value)
    if isinstance(value, dict):
        return "；".join(f"{k}={v}" for k, v in value.items())
    return str(value).strip()


def is_unknown_answer(value: Any) -> bool:
    v = _clean_answer(value)
    if not v:
        return True
    return any(word in v for word in UNKNOWN_WORDS)


def _mark_answered(gap: dict[str, Any], answer: str) -> None:
    gap["status"] = "answered"
    gap["answer"] = answer
    gap["answered_at"] = _now_iso()
    gap["note"] = ""


def _mark_assumed(profile: dict[str, Any], gap: dict[str, Any], answer: str) -> None:
    gap["status"] = "assumed"
    gap["answer"] = answer
    gap["answered_at"] = _now_iso()
    gap["note"] = "按未知/待验证假设记录，不生成默认阈值"
    _add_assumption(profile, gap, answer)


def apply_answer(profile: dict[str, Any], question_id: str, value: Any) -> dict[str, Any]:
    """应用一条对缺口问题的回答。返回 {question_id, status, resolved, note}。"""
    gaps = recompute_gaps(profile)
    gap = next((g for g in gaps if g["id"] == question_id), None)
    if gap is None:
        return {"question_id": question_id, "status": "ignored", "resolved": False, "note": "未知或当前未触发的问题"}
    if gap.get("status") == "answered":
        return {"question_id": question_id, "status": "answered", "resolved": True, "note": "该问题已回答，不重复追问"}
    answer = _clean_answer(value)
    if not answer:
        _mark_assumed(profile, gap, answer or "（未填写）")
        return {"question_id": question_id, "status": "assumed", "resolved": False, "note": "未回答，保持待验证假设"}

    if question_id == "q-identity":
        if "请填写" in answer and not _MATERIAL_RE.search(answer):
            gap["note"] = "请填写具体牌号/通用名后再提交，未记录为已确认身份"
            return {"question_id": question_id, "status": "open", "resolved": False, "note": gap["note"]}
        if any(k in answer for k in ("由产品库匹配", "不指定", "牌号不限", "材料不限", "通用牌号", "通用名")):
            profile["identity"]["material_name"] = "由产品库匹配"
            _mark_assumed(profile, gap, answer)
            return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "身份按“由产品库匹配”待验证假设，不指定具体基体"}
        if is_unknown_answer(answer):
            profile["identity"]["material_name"] = "待确认（未指定牌号）"
            _mark_assumed(profile, gap, answer)
            return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "身份保持未知/待验证假设，未生成默认牌号"}
        cleaned = re.sub(r"^(?:牌号|材料|指定|通用名|材料牌号)\s*[:：]?\s*", "", answer).strip()
        cleaned = cleaned[:80]
        if not cleaned:
            cleaned = "待确认（未指定牌号）"
            profile["identity"]["material_name"] = cleaned
            _mark_assumed(profile, gap, answer)
            return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "身份保持未知/待验证假设"}
        profile["identity"]["material_name"] = cleaned
        _mark_answered(gap, answer)
        profile["unknowns"] = [u for u in profile.get("unknowns", []) if u.get("question_id") != question_id]
        return {"question_id": question_id, "status": "answered", "resolved": True, "note": f"物料身份记录为 {cleaned}"}

    if question_id == "q-application":
        if is_unknown_answer(answer):
            _mark_assumed(profile, gap, answer)
            return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "应用场景保持未知/待验证假设"}
        tags = _find_application_tags(answer)
        if not tags:
            raw_tag = re.split(r"[、,，;；/]", answer)[0].strip()[:30]
            if raw_tag:
                tags = [raw_tag]
        if tags:
            profile["application_tags"] = list(dict.fromkeys([*profile.get("application_tags", []), *tags]))
            _mark_answered(gap, answer)
            return {"question_id": question_id, "status": "answered", "resolved": True, "note": "已记录应用场景：" + "、".join(tags)}
        _mark_assumed(profile, gap, answer)
        return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "应用场景未能识别，保持待验证假设"}

    if question_id == "q-color":
        if is_unknown_answer(answer):
            _mark_assumed(profile, gap, answer)
            return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "颜色为偏好项，保持未知/待验证假设"}
        color = _extract_color(answer) or answer[:40]
        if not profile["identity"].get("appearance"):
            profile["identity"]["appearance"] = color
        if not _has_constraint(profile, "color"):
            _add_constraint(
                profile,
                {
                    "id": "C-color",
                    "dimension": "颜色/外观",
                    "property_code": "color",
                    "operator": "eq",
                    "value": color,
                    "unit": "",
                    "priority": "preference",
                    "is_gate": False,
                    "test_standard": "",
                    "condition": {},
                    "description": f"外观颜色偏好：{color}（偏好项，可取舍）",
                    "status": "confirmed",
                    "evidence": None,
                },
                "answer:q-color",
            )
        profile["signals"]["color"] = True
        _mark_answered(gap, answer)
        return {"question_id": question_id, "status": "answered", "resolved": True, "note": f"颜色偏好记录为 {color}"}

    if question_id not in GAP_SPECS:
        # 种子/历史自定义缺口：以用户原文作为答复关闭（仅当非“不知道”）；同时尝试受控抽取补充画像
        apply_text(profile, answer, source=f"answer:{question_id}")
        resolve_conflicts(profile, answer)
        if is_unknown_answer(answer):
            _mark_assumed(profile, gap, answer)
            return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "按未知/待验证假设记录，不生成默认阈值"}
        _mark_answered(gap, answer)
        return {"question_id": question_id, "status": "answered", "resolved": True, "note": "已记录自由文本答复并关闭该问题"}

    # 其余问题：先按受控文本抽取；解析失败时区分“不知道”与“不完整”
    apply_text(profile, answer, source=f"answer:{question_id}")
    resolve_conflicts(profile, answer)
    resolved = gap_is_resolved(question_id, profile)
    if resolved:
        _mark_answered(gap, answer)
        return {"question_id": question_id, "status": "answered", "resolved": True, "note": "已更新画像并关闭该缺口"}
    if is_unknown_answer(answer):
        _mark_assumed(profile, gap, answer)
        return {"question_id": question_id, "status": "assumed", "resolved": True, "note": "按未知/待验证假设记录，不生成默认阈值"}
    gap["answer"] = answer
    gap["note"] = gap.get("hint") or "答复未包含足够条件，请补充后重新回答"
    return {"question_id": question_id, "status": "open", "resolved": False, "note": "答复缺少必要条件/单位/等级，未写入约束；请补充（如等级+厚度、温度+时长+保持率）"}


def apply_dialogue(
    profile: dict[str, Any],
    *,
    message: str | None = None,
    answers: list[dict[str, Any]] | None = None,
    confirm_assumed: bool = False,
    actor_id: str | None = None,
) -> dict[str, Any]:
    """应用用户消息与结构化答复；返回 answers 结果与新增冲突、解决的冲突。"""
    normalized = normalize_profile(profile)
    # 原地更新，确保调用方持有的画像对象包含答复/抽取结果
    profile.clear()
    profile.update(normalized)
    results: list[dict[str, Any]] = []
    if message and message.strip():
        apply_text(profile, message, source="message")
        resolved_conflicts = resolve_conflicts(profile, message)
    else:
        resolved_conflicts = []
    for item in answers or []:
        qid = str(item.get("question_id") or item.get("id") or "").strip()
        if not qid:
            continue
        results.append(apply_answer(profile, qid, item.get("value")))
    if confirm_assumed:
        now = _now_iso()
        for g in profile.get("gap_questions", []):
            if g.get("status") == "assumed":
                g["assumed_confirmed"] = True
                g["assumed_confirmed_by"] = actor_id
                g["assumed_confirmed_at"] = now
        for a in profile.get("assumptions", []):
            if not isinstance(a, dict):
                continue
            a["confirmed"] = True
            a["confirmed_by"] = actor_id
            a["confirmed_at"] = now
            a["status"] = "accepted_for_baseline"
    recompute_gaps(profile)
    return {
        "results": results,
        "resolved_conflicts": [c.get("id") for c in resolved_conflicts],
        "open_conflicts": [c for c in profile.get("conflicts", []) if c.get("status", "open") == "open"],
    }


# ---------------------------------------------------------------- 画像合并与消息
def merge_profile(draft: dict[str, Any], provided: dict[str, Any] | None) -> dict[str, Any]:
    """把用户在 G0 提交的画像覆盖到草稿：dict 键做浅合并，其他显式键覆盖；缺口重新计算。"""
    merged = normalize_profile(draft)
    if provided:
        for key, value in provided.items():
            if key in ("signals", "gap_questions"):
                continue  # 内部信号与缺口由系统重算
            if key == "identity" and isinstance(value, dict):
                merged["identity"].update(copy.deepcopy(value))
            elif key == "assumptions" and isinstance(value, list):
                merged["assumptions"] = copy.deepcopy(value)
            elif key == "conflicts" and isinstance(value, list):
                merged["conflicts"] = copy.deepcopy(value)
            else:
                merged[key] = copy.deepcopy(value)
    merged = normalize_profile(merged)
    recompute_gaps(merged)
    return merged


def build_assistant_content(profile: dict[str, Any], *, title: str | None = None) -> str:
    """生成澄清助手消息文本（确定性，不伪造模型结论）。"""
    rnd = current_round(profile)
    blocking = [g for g in rnd if g.get("blocking")]
    deferable = [g for g in rnd if not g.get("blocking")]
    parts: list[str] = []
    if title:
        parts.append(f"已根据「{title}」及附件内容整理需求画像草稿（尚未确认 G0）。")
    else:
        parts.append("已根据需求文本及附件内容整理需求画像草稿（尚未确认 G0）。")
    if profile.get("identity", {}).get("material_name"):
        parts.append(f"物料身份：{profile['identity']['material_name']}。")
    hard = [c for c in profile.get("constraints", []) if c.get("priority") == "hard"]
    if hard:
        parts.append("已识别硬约束：" + "；".join(c.get("description") or str(c.get("value")) for c in hard) + "。")
    if profile.get("conflicts"):
        opens = [c for c in profile["conflicts"] if c.get("status", "open") == "open"]
        if opens:
            parts.append("存在待确认冲突：" + "；".join(c.get("message", "") for c in opens))
    if rnd:
        if blocking:
            parts.append("本轮优先确认（阻断级）：")
            parts.extend(f"{i + 1}. [{g['id']}] {g['question']}" for i, g in enumerate(blocking))
        if deferable:
            parts.append("可后置偏好：")
            for g in deferable:
                parts.append(f"- [{g['id']}] {g['question']}")
        parts.append("若暂无明确要求，可在答复中选择“不知道/请推荐”，系统只记录为待验证假设，不会生成默认阈值。")
    else:
        parts.append("阻断级缺口已清空；如画像与冲突均已确认，可执行 G0 确认当前基线。")
    return "\n".join(parts)


def build_profile_summary(profile: dict[str, Any]) -> str:
    hard = [c for c in profile.get("constraints", []) if c.get("priority") == "hard"]
    if not hard:
        return "暂无已确认硬约束"
    return "；".join(c.get("description") or f"{c.get('property_code')}={c.get('value')}" for c in hard)
