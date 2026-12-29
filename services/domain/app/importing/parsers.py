"""导入文件解析：CSV（UTF-8/GBK 自动识别）、XLSX（openpyxl）、XLS（xlrd）。

解析结果保留物理行号（表头通常为第 1 行，数据行从第 2 行开始），
并统一转换为可 JSON 序列化的字符串/数值。
"""
from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from ..errors import AppError

ALLOWED_EXTENSIONS: dict[str, str] = {".csv": "csv", ".xlsx": "xlsx", ".xls": "xls"}
SUPPORTED_FORMATS_TEXT = "仅支持 .xlsx、.xls、.csv 文件"
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"PK\x03\x04"


@dataclass
class ParsedRow:
    row_no: int
    raw: dict[str, Any]


@dataclass
class ParsedFile:
    format: str
    encoding: str
    columns: list[str] = field(default_factory=list)
    rows: list[ParsedRow] = field(default_factory=list)


def _cell_value(value: Any) -> Any:
    """把 Excel/CSV 单元格转换成 JSON 安全的标量。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        return float(f"{value:.12g}")
    if isinstance(value, int):
        return value
    text = str(value).replace("\ufeff", "").strip()
    return text


def _validate_header(cells: list[Any]) -> list[str]:
    cols = [str(_cell_value(c)).replace("\ufeff", "").strip() for c in cells]
    while cols and not cols[-1]:
        cols.pop()
    if not any(cols):
        raise AppError(422, "IMPORT_PARSE_FAILED", "未识别到表头", "第一行非空内容必须是列名")
    if any(not c for c in cols):
        raise AppError(
            422, "IMPORT_PARSE_FAILED", "表头存在空列名",
            "请补全表头或删除表头中间的空白列后重新上传",
        )
    duplicates = sorted({c for c in cols if cols.count(c) > 1})
    if duplicates:
        raise AppError(
            422, "IMPORT_PARSE_FAILED", "表头存在重复列名",
            "重复列名：" + "、".join(duplicates),
        )
    return cols


def _row_dict(columns: list[str], cells: list[Any]) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for idx, name in enumerate(columns):
        value = cells[idx] if idx < len(cells) else ""
        record[name] = _cell_value(value)
    return record


def _decode_csv(data: bytes) -> tuple[str, str]:
    if data.startswith(_ZIP_MAGIC) or data.startswith(_OLE_MAGIC):
        raise AppError(
            422, "IMPORT_FORMAT_INVALID", "文件内容与扩展名不符",
            "该文件实际为 Office 文档，请使用 .xlsx 或 .xls 扩展名上传",
        )
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        try:
            return data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError as exc:
            raise AppError(422, "IMPORT_PARSE_FAILED", "CSV 文件编码无法识别", "请改用 UTF-8 或 GBK 编码保存文件") from exc
    if b"\x00" in data[:4096]:
        raise AppError(422, "IMPORT_PARSE_FAILED", "CSV 文件内容不是文本", "文件包含二进制内容，请确认文件格式")
    for encoding in ("utf-8-sig", "gb18030", "gbk"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise AppError(
        422, "IMPORT_PARSE_FAILED", "CSV 文件编码无法识别",
        "请使用 UTF-8 或 GBK/GB18030 编码保存文件后重新上传",
    )


def _limit_error(max_rows: int) -> AppError:
    return AppError(
        422, "IMPORT_LIMIT_EXCEEDED", f"导入行数超过上限（{max_rows} 行）",
        f"请拆分文件后分批导入，单次最多 {max_rows} 行数据",
    )


def _parse_csv(data: bytes, max_rows: int) -> tuple[list[str], list[ParsedRow], str]:
    text, encoding = _decode_csv(data)
    if not text.strip():
        raise AppError(422, "IMPORT_PARSE_FAILED", "文件为空", "CSV 文件没有可解析的内容")
    reader = csv.reader(io.StringIO(text))
    columns: list[str] | None = None
    rows: list[ParsedRow] = []
    try:
        for row_no, cells in enumerate(reader, start=1):
            values = [("" if c is None else str(c).strip()) for c in cells]
            if columns is None:
                if not any(values):
                    continue
                columns = _validate_header(values)
                continue
            if not any(values):
                continue
            rows.append(ParsedRow(row_no=row_no, raw=_row_dict(columns, values)))
            if len(rows) > max_rows:
                raise _limit_error(max_rows)
    except csv.Error as exc:
        raise AppError(422, "IMPORT_PARSE_FAILED", "CSV 解析失败", f"CSV 格式错误：{exc}") from exc
    if columns is None:
        raise AppError(422, "IMPORT_PARSE_FAILED", "未识别到表头", "文件为空或没有表头行")
    if not rows:
        raise AppError(422, "IMPORT_PARSE_FAILED", "文件没有数据行", "仅检测到表头，请至少填写一行数据后重新上传")
    return columns, rows, encoding


def _parse_xlsx(data: bytes, max_rows: int) -> tuple[list[str], list[ParsedRow]]:
    if not data.startswith(_ZIP_MAGIC):
        raise AppError(
            422, "IMPORT_FORMAT_INVALID", "文件内容不是有效的 XLSX",
            "扩展名为 .xlsx 但文件内容不是 Office Open XML；如为旧版 Excel 请改用 .xls",
        )
    try:
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
        raise AppError(422, "IMPORT_PARSE_FAILED", "XLSX 文件解析失败", "文件可能已损坏或被加密，请重新导出后上传") from exc
    except Exception as exc:  # noqa: BLE001 - openpyxl 可能抛出多种异常
        raise AppError(422, "IMPORT_PARSE_FAILED", "XLSX 文件解析失败", f"无法读取工作簿：{type(exc).__name__}") from exc
    try:
        if not wb.sheetnames:
            raise AppError(422, "IMPORT_PARSE_FAILED", "XLSX 文件没有工作表", "请在第一张工作表中填写表头与数据")
        ws = wb[wb.sheetnames[0]]
        columns: list[str] | None = None
        rows: list[ParsedRow] = []
        for row_no, row_values in enumerate(ws.iter_rows(values_only=True), start=1):
            values = list(row_values) if row_values is not None else []
            if columns is None:
                if not any(_cell_value(v) != "" for v in values):
                    continue
                columns = _validate_header(values)
                continue
            if not any(_cell_value(v) != "" for v in values):
                continue
            rows.append(ParsedRow(row_no=row_no, raw=_row_dict(columns, values)))
            if len(rows) > max_rows:
                raise _limit_error(max_rows)
    finally:
        try:
            wb.close()
        except Exception:  # noqa: BLE001
            pass
    if columns is None:
        raise AppError(422, "IMPORT_PARSE_FAILED", "未识别到表头", "第一张工作表为空或没有表头行")
    if not rows:
        raise AppError(422, "IMPORT_PARSE_FAILED", "文件没有数据行", "仅检测到表头，请至少填写一行数据后重新上传")
    return columns, rows


def _parse_xls(data: bytes, max_rows: int) -> tuple[list[str], list[ParsedRow]]:
    if not data.startswith(_OLE_MAGIC):
        raise AppError(
            422, "IMPORT_FORMAT_INVALID", "文件内容不是有效的 XLS",
            "扩展名为 .xls 但文件内容不是旧版 Excel 二进制格式；如为 .xlsx 请修改扩展名后上传",
        )
    try:
        import xlrd

        wb = xlrd.open_workbook(file_contents=data)
    except Exception as exc:  # noqa: BLE001
        raise AppError(422, "IMPORT_PARSE_FAILED", "XLS 文件解析失败", "文件可能已损坏或被加密，请重新导出后上传") from exc
    if wb.nsheets < 1:
        raise AppError(422, "IMPORT_PARSE_FAILED", "XLS 文件没有工作表", "请在第一张工作表中填写表头与数据")
    sheet = wb.sheet_by_index(0)
    columns: list[str] | None = None
    rows: list[ParsedRow] = []
    for r in range(sheet.nrows):
        cells: list[Any] = []
        for c in range(sheet.ncols):
            cell = sheet.cell(r, c)
            value: Any = cell.value
            if cell.ctype == xlrd.XL_CELL_DATE:
                try:
                    value = xlrd.xldate_as_datetime(value, wb.datemode)
                except Exception:  # noqa: BLE001
                    value = cell.value
            if cell.ctype == xlrd.XL_CELL_BOOLEAN:
                value = bool(value)
            cells.append(value)
        if columns is None:
            if not any(_cell_value(v) != "" for v in cells):
                continue
            columns = _validate_header(cells)
            continue
        if not any(_cell_value(v) != "" for v in cells):
            continue
        rows.append(ParsedRow(row_no=r + 1, raw=_row_dict(columns, cells)))
        if len(rows) > max_rows:
            raise _limit_error(max_rows)
    if columns is None:
        raise AppError(422, "IMPORT_PARSE_FAILED", "未识别到表头", "第一张工作表为空或没有表头行")
    if not rows:
        raise AppError(422, "IMPORT_PARSE_FAILED", "文件没有数据行", "仅检测到表头，请至少填写一行数据后重新上传")
    return columns, rows


def parse_import_file(data: bytes, filename: str, max_rows: int) -> ParsedFile:
    """按扩展名与内容解析导入文件；格式/编码/行数错误统一转为 422 AppError。"""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            422, "IMPORT_FORMAT_INVALID", f"不支持的文件格式：{ext or '无扩展名'}",
            SUPPORTED_FORMATS_TEXT,
        )
    if not data:
        raise AppError(422, "IMPORT_PARSE_FAILED", "文件为空", "上传的文件没有内容")
    fmt = ALLOWED_EXTENSIONS[ext]
    if fmt == "csv":
        columns, rows, encoding = _parse_csv(data, max_rows)
    elif fmt == "xlsx":
        columns, rows = _parse_xlsx(data, max_rows)
        encoding = "xlsx"
    else:
        columns, rows = _parse_xls(data, max_rows)
        encoding = "xls"
    return ParsedFile(format=fmt, encoding=encoding, columns=columns, rows=rows)

