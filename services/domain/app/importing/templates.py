"""导入模板列、必填列、中文/英文别名与列映射建议。"""
from __future__ import annotations

import csv
import io
import re
from typing import Any

from ..constants import IMPORT_KINDS
from ..errors import AppError

# 标准列（顺序即模板列顺序）。
TEMPLATE_HEADERS: dict[str, list[str]] = {
    "product": [
        "supplier", "grade_code", "name", "polymer_code", "color", "material_category",
        "reinforcement", "application_tags", "process_methods", "compliance", "cost_min",
        "cost_max", "shape_tags",
    ],
    "property": [
        "product_code", "property_code", "value_num", "value_text", "unit", "test_standard",
        "condition_json", "value_type", "specimen", "orientation", "valid_until",
    ],
    "formula": [
        "product_code", "formula_code", "version_no", "base_polymer_code", "component_code",
        "component_name", "role", "mass_pct", "unit_cost_per_kg", "price_currency",
        "evidence_asset_key",
    ],
    "process": [
        "window_code", "version_no", "product_code", "basis_formula_ref", "stage", "param_code",
        "param_name", "min_val", "typ_val", "max_val", "unit", "condition_json", "risk_notes",
    ],
    "patent": [
        "asset_type", "title", "publication_number", "applicant", "jurisdiction", "legal_status",
        "legal_status_observed_at", "source_url", "license", "valid_from", "valid_to", "abstract",
    ],
    "literature": [
        "asset_type", "title", "authors", "doi", "journal", "year", "source_url", "license",
        "abstract",
    ],
}

# 必须映射的列（映射校验/预检缺失列）。
REQUIRED_COLUMNS: dict[str, list[str]] = {
    "product": ["supplier", "grade_code", "name", "polymer_code", "color"],
    "property": ["product_code", "property_code", "unit", "test_standard"],
    "formula": ["product_code", "formula_code", "version_no", "base_polymer_code", "component_code", "role", "mass_pct"],
    "process": ["window_code", "param_code", "param_name", "unit"],
    "patent": ["asset_type", "title"],
    "literature": ["asset_type", "title"],
}

# 多列中至少映射一列；缺失时统一以下面的标签上报。
REQUIRED_ANY_COLUMNS: dict[str, list[tuple[str, ...]]] = {
    "property": [("value_num", "value_text")],
}

DEDUPE_POLICIES = ("skip", "overwrite_draft", "new_version", "manual")
IMPORT_MODES = ("auto", "sync", "async")
RECEIPT_TYPES = ("errors", "duplicates", "success", "pending", "all")
TEMPLATE_FORMATS = ("csv", "xlsx")


def kind_label(kind: str) -> str:
    return IMPORT_KINDS.get(kind, kind)


def ensure_kind(kind: str) -> str:
    value = (kind or "").strip()
    if value not in TEMPLATE_HEADERS:
        raise AppError(
            422, "IMPORT_KIND_INVALID", f"不支持的导入类型：{kind or '（空）'}",
            "仅支持产品资料、物性表、配方库、工艺说明、专利与标准、技术文献",
        )
    return value


_REQUIRED_SUFFIX_RE = re.compile(r"[（(]\s*(必填|必填项|选填|可选|required|optional)\s*[)）]\s*$", re.IGNORECASE)
_BRACKETS_RE = re.compile(r"[（(][^（()）]*[)）]")
_NON_WORD_RE = re.compile(r"[\s_\-/\\:：.·]+")


def normalize_header(value: Any) -> str:
    """表头归一：去 BOM/必填后缀/空格/下划线/连字符并转小写。"""
    text = str(value if value is not None else "").replace("\ufeff", "").strip()
    text = _REQUIRED_SUFFIX_RE.sub("", text).strip()
    text = text.rstrip("*＊ ").strip().lower()
    return _NON_WORD_RE.sub("", text)


def _alias_map(kind: str) -> dict[str, str]:
    """返回 {归一别名: 标准列}；仅保留该 kind 模板中真实存在的列。"""
    allowed = set(TEMPLATE_HEADERS[kind])
    table = _BASE_ALIASES.get(kind, {})
    result: dict[str, str] = {}
    for alias, canonical in table.items():
        if canonical not in allowed:
            continue
        key = normalize_header(alias)
        if key:
            result.setdefault(key, canonical)
    return result


def suggest_mapping(kind: str, raw_columns: list[str]) -> dict[str, str]:
    """按标准列精确匹配 + 常见别名给出建议映射（原始表头 -> 标准列）。"""
    ensure_kind(kind)
    headers = TEMPLATE_HEADERS[kind]
    exact = {normalize_header(h): h for h in headers}
    aliases = _alias_map(kind)
    used: set[str] = set()
    mapping: dict[str, str] = {}
    for raw in raw_columns:
        norm = normalize_header(raw)
        canonical = exact.get(norm)
        if canonical is None:
            canonical = aliases.get(norm)
        if canonical is None:
            stripped = _BRACKETS_RE.sub("", norm)
            canonical = exact.get(stripped) or aliases.get(stripped)
        if canonical is None or canonical in used:
            continue
        mapping[raw] = canonical
        used.add(canonical)
    return mapping


def mapping_any_label(group: tuple[str, ...]) -> str:
    return "/".join(group)


def missing_required_for_mapping(kind: str, mapped_canonicals: set[str] | list[str]) -> list[str]:
    mapped = set(mapped_canonicals)
    missing = [col for col in REQUIRED_COLUMNS[kind] if col not in mapped]
    for group in REQUIRED_ANY_COLUMNS.get(kind, []):
        if not any(col in mapped for col in group):
            missing.append(mapping_any_label(group))
    return missing


def check_mapping(kind: str, mapping: dict[str, str], raw_columns: list[str]) -> tuple[dict[str, str], list[dict[str, str]]]:
    """校验列映射；返回 (生效映射, 错误列表)。错误项形状 {field, reason}。"""
    allowed = set(TEMPLATE_HEADERS[kind])
    raw_set = set(raw_columns)
    errors: list[dict[str, str]] = []
    seen: dict[str, str] = {}
    effective: dict[str, str] = {}
    for raw, canonical in (mapping or {}).items():
        if raw not in raw_set:
            errors.append({"field": "mapping", "reason": f"源列不存在于文件中：{raw}"})
            continue
        if canonical not in allowed:
            errors.append({"field": "mapping", "reason": f"不支持的标准列：{canonical}（源列：{raw}）"})
            continue
        if canonical in seen:
            errors.append({"field": canonical, "reason": f"多个源列映射到同一标准列：{seen[canonical]}、{raw}"})
            continue
        seen[canonical] = raw
        effective[raw] = canonical
    for missing in missing_required_for_mapping(kind, set(seen)):
        if missing in seen:
            continue
        if "/" in missing and missing not in TEMPLATE_HEADERS[kind]:
            reason = "value_num 与 value_text 至少映射一列"
        else:
            reason = "缺少必填列"
        errors.append({"field": missing, "reason": reason})
    return effective, errors


def template_required_columns(kind: str) -> list[str]:
    cols = list(REQUIRED_COLUMNS[kind])
    for group in REQUIRED_ANY_COLUMNS.get(kind, []):
        cols.append(mapping_any_label(group))
    return cols


def build_template(kind: str, fmt: str = "csv") -> tuple[bytes, str, str]:
    """生成仅含表头的模板；返回 (内容, media_type, filename)。"""
    kind = ensure_kind(kind)
    fmt = (fmt or "csv").strip().lower()
    if fmt not in TEMPLATE_FORMATS:
        raise AppError(422, "IMPORT_FORMAT_INVALID", "模板仅支持 csv 或 xlsx 格式", f"收到的格式：{fmt}")
    headers = TEMPLATE_HEADERS[kind]
    label = kind_label(kind)
    filename = f"import-template-{kind}.{fmt}"
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(headers)
        return ("\ufeff" + buf.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", filename

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "导入模板"
    ws.append(headers)
    for idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=idx)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="F2F2F2")
        ws.column_dimensions[get_column_letter(idx)].width = max(14, min(34, len(header) + 10))
    ws.freeze_panes = "A2"

    guide = wb.create_sheet("填写说明")
    guide.append([f"{label}导入模板（仅表头，请勿修改第一行表头）"])
    guide.append(["必填列", "、".join(template_required_columns(kind))])
    guide.append(["列表字段", "多个值用英文分号 ; 或竖线 | 分隔；CSV 中含逗号的值请使用双引号包裹"])
    guide.append(["说明", "第一张表为数据表；本说明页不会导入。导入结果进入草稿/待审核，不会直接发布。"])
    guide.column_dimensions["A"].width = 14
    guide.column_dimensions["B"].width = 100

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename


# 常见中文/英文别名（按 kind 区分；同名列只映射到该 kind 的标准列）。
_BASE_ALIASES: dict[str, dict[str, str]] = {
    "product": {
        "供应商": "supplier", "厂商": "supplier", "厂家": "supplier", "供应商名称": "supplier", "supplier_name": "supplier",
        "牌号": "grade_code", "型号": "grade_code", "产品牌号": "grade_code", "grade": "grade_code",
        "产品名称": "name", "品名": "name", "名称": "name", "product_name": "name",
        "基体": "polymer_code", "基体聚合物": "polymer_code", "聚合物": "polymer_code", "基材": "polymer_code",
        "树脂": "polymer_code", "材料体系": "polymer_code", "polymer": "polymer_code", "polymer_family": "polymer_code",
        "颜色": "color", "色号": "color", "colour": "color",
        "材料类别": "material_category", "材料分类": "material_category", "类别": "material_category", "category": "material_category",
        "增强": "reinforcement", "填料": "reinforcement", "增强填料": "reinforcement", "增强或填料": "reinforcement", "增强填料体系": "reinforcement",
        "应用": "application_tags", "典型应用": "application_tags", "应用标签": "application_tags", "应用领域": "application_tags", "applications": "application_tags",
        "加工方法": "process_methods", "加工工艺": "process_methods", "工艺方法": "process_methods", "成型方法": "process_methods", "process": "process_methods",
        "合规": "compliance", "法规": "compliance", "法规状态": "compliance", "认证": "compliance", "compliance_status": "compliance",
        "最低成本": "cost_min", "成本下限": "cost_min", "成本min": "cost_min", "costmin": "cost_min",
        "最高成本": "cost_max", "成本上限": "cost_max", "成本max": "cost_max", "costmax": "cost_max",
        "形状": "shape_tags", "形状标签": "shape_tags", "形态": "shape_tags", "规格": "shape_tags", "形状规格": "shape_tags",
    },
    "property": {
        "产品编码": "product_code", "产品代码": "product_code", "产品牌号": "product_code", "产品牌号编码": "product_code",
        "牌号": "product_code", "grade_code": "product_code", "product": "product_code",
        "属性": "property_code", "属性编码": "property_code", "属性名称": "property_code", "属性名": "property_code",
        "物性": "property_code", "物性编码": "property_code", "物性名称": "property_code", "物性代码": "property_code", "property": "property_code", "property_name": "property_code",
        "数值": "value_num", "值": "value_num", "value": "value_num", "val": "value_num", "num": "value_num",
        "文本值": "value_text", "文本": "value_text", "等级": "value_text", "等级值": "value_text", "描述": "value_text", "value_text": "value_text",
        "单位": "unit", "units": "unit",
        "测试标准": "test_standard", "测试方法": "test_standard", "方法标准": "test_standard", "方法": "test_standard", "标准": "test_standard",
        "test_method": "test_standard", "method": "test_standard", "standard": "test_standard",
        "测试条件": "condition_json", "条件": "condition_json", "condition": "condition_json", "conditions": "condition_json",
        "值类型": "value_type", "数据类型": "value_type", "type": "value_type", "valuetype": "value_type",
        "试样": "specimen", "试样类型": "specimen", "样品": "specimen",
        "方向": "orientation", "取向": "orientation",
        "有效期至": "valid_until", "有效期": "valid_until", "到期日": "valid_until", "失效日期": "valid_until", "validuntil": "valid_until",
    },
    "formula": {
        "产品编码": "product_code", "产品代码": "product_code", "产品牌号": "product_code", "产品": "product_code",
        "配方编码": "formula_code", "配方编号": "formula_code", "配方代码": "formula_code", "配方名称": "formula_code",
        "版本": "version_no", "版本号": "version_no", "version": "version_no", "versionno": "version_no",
        "基体": "base_polymer_code", "基体聚合物": "base_polymer_code", "基体编码": "base_polymer_code", "基体聚合物编码": "base_polymer_code",
        "基体树脂": "base_polymer_code", "basepolymer": "base_polymer_code", "basepolymercode": "base_polymer_code",
        "组分编码": "component_code", "组分代码": "component_code", "物料编码": "component_code", "原料编码": "component_code",
        "物料": "component_code", "组分": "component_code", "componentcode": "component_code",
        "组分名称": "component_name", "物料名称": "component_name", "原料名称": "component_name", "组分名": "component_name", "componentname": "component_name",
        "功能角色": "role", "角色": "role", "作用": "role", "组分角色": "role",
        "质量分数": "mass_pct", "质量百分比": "mass_pct", "添加量": "mass_pct", "份数": "mass_pct", "占比": "mass_pct", "masspct": "mass_pct", "pct": "mass_pct",
        "单价": "unit_cost_per_kg", "单位成本": "unit_cost_per_kg", "元每千克": "unit_cost_per_kg", "unitcostperkg": "unit_cost_per_kg", "unitcost": "unit_cost_per_kg",
        "币种": "price_currency", "货币": "price_currency", "currency": "price_currency", "pricecurrency": "price_currency",
        "证据": "evidence_asset_key", "证据编号": "evidence_asset_key", "证据资产": "evidence_asset_key", "来源证据": "evidence_asset_key",
        "evidence": "evidence_asset_key", "evidenceassetkey": "evidence_asset_key",
    },
    "process": {
        "工艺窗口编码": "window_code", "窗口编码": "window_code", "工艺编码": "window_code", "工艺窗口": "window_code", "工艺名称": "window_code", "windowcode": "window_code",
        "版本": "version_no", "版本号": "version_no", "version": "version_no", "versionno": "version_no",
        "产品编码": "product_code", "产品代码": "product_code", "产品牌号": "product_code", "产品": "product_code",
        "依据配方": "basis_formula_ref", "配方依据": "basis_formula_ref", "依据来源": "basis_formula_ref", "配方依据编号": "basis_formula_ref",
        "阶段": "stage", "工序": "stage", "工段": "stage",
        "参数编码": "param_code", "参数代码": "param_code", "参数代号": "param_code", "paramcode": "param_code",
        "参数名称": "param_name", "参数名": "param_name", "参数": "param_name", "paramname": "param_name", "parameter": "param_name",
        "最小值": "min_val", "下限": "min_val", "最小": "min_val", "min": "min_val", "minval": "min_val",
        "典型值": "typ_val", "推荐值": "typ_val", "中值": "typ_val", "目标值": "typ_val", "typ": "typ_val", "typval": "typ_val",
        "最大值": "max_val", "上限": "max_val", "最大": "max_val", "max": "max_val", "maxval": "max_val",
        "单位": "unit", "units": "unit",
        "测试条件": "condition_json", "条件": "condition_json", "condition": "condition_json", "conditions": "condition_json",
        "风险备注": "risk_notes", "风险说明": "risk_notes", "备注": "risk_notes", "注意事项": "risk_notes", "risks": "risk_notes", "notes": "risk_notes", "risknotes": "risk_notes",
    },
    "patent": {
        "资产类型": "asset_type", "类型": "asset_type", "资料类型": "asset_type", "文献类型": "asset_type", "assettype": "asset_type",
        "标题": "title", "名称": "title", "题名": "title",
        "公开号": "publication_number", "专利号": "publication_number", "授权号": "publication_number", "标准号": "publication_number",
        "公开公告号": "publication_number", "书籍号": "publication_number", "编号": "publication_number",
        "publicationnumber": "publication_number", "patentnumber": "publication_number", "standardnumber": "publication_number",
        "申请人": "applicant", "专利权人": "applicant", "申请单位": "applicant",
        "司法辖区": "jurisdiction", "国家地区": "jurisdiction", "地区": "jurisdiction", "辖区": "jurisdiction", "国家": "jurisdiction",
        "法律状态": "legal_status", "状态": "legal_status", "legalstatus": "legal_status",
        "法律状态观察日": "legal_status_observed_at", "观察日": "legal_status_observed_at", "查询日期": "legal_status_observed_at",
        "查询时间": "legal_status_observed_at", "legalstatusobservedat": "legal_status_observed_at",
        "来源": "source_url", "来源链接": "source_url", "原文链接": "source_url", "链接": "source_url", "url": "source_url", "sourceurl": "source_url",
        "许可": "license", "授权": "license", "许可协议": "license",
        "生效日期": "valid_from", "起始日期": "valid_from", "有效期起": "valid_from", "validfrom": "valid_from",
        "失效日期": "valid_to", "截止日期": "valid_to", "有效期止": "valid_to", "validto": "valid_to",
        "摘要": "abstract", "内容摘要": "abstract", "abstract": "abstract",
    },
    "literature": {
        "资产类型": "asset_type", "类型": "asset_type", "资料类型": "asset_type", "文献类型": "asset_type", "assettype": "asset_type",
        "标题": "title", "名称": "title", "题名": "title",
        "作者": "authors", "作者列表": "authors", "作者姓名": "authors", "authors": "authors",
        "doi": "doi", "DOI": "doi",
        "期刊": "journal", "期刊名称": "journal", "刊物": "journal", "journal": "journal",
        "年份": "year", "年": "year", "发表年份": "year", "year": "year",
        "来源": "source_url", "来源链接": "source_url", "原文链接": "source_url", "链接": "source_url", "url": "source_url", "sourceurl": "source_url",
        "许可": "license", "授权": "license", "许可协议": "license",
        "摘要": "abstract", "内容摘要": "abstract", "abstract": "abstract",
    },
}

