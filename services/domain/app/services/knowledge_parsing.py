"""知识原件校验、文本解析与切片（带原文定位）。

解析失败不抛异常：返回 ParsedDocument(error=...)；由知识服务决定资产状态与审计。
支持：txt/md/csv 直接解码；PDF(PyMuPDF)；DOCX(python-docx)；XLSX(openpyxl)；XLS(xlrd)；图片仅在 OCR 可用时抽取。
图片 OCR 不可用/未启用时明确失败（不伪造文本），可通过 XIAOSU_OCR_ENABLED 与 OCR 依赖启用后重试解析。
"""
from __future__ import annotations

import csv
import io
import mimetypes
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..config import get_settings
from ..errors import AppError
from ..security import sha256_text

CHUNK_SIZE = 800
CHUNK_OVERLAP = 80
MAX_CHUNKS = 2000

TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
OFFICE_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xls"}
ALLOWED_EXTENSIONS = TEXT_EXTENSIONS | IMAGE_EXTENSIONS | OFFICE_EXTENSIONS
# 危险/可执行类型与宏启用文档：一律拒收
REJECTED_EXTENSIONS = {
    ".exe", ".dll", ".msi", ".com", ".scr", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".mjs", ".cjs",
    ".jse", ".wsf", ".wsh", ".hta", ".jar", ".sh", ".bash", ".py", ".pyw", ".php", ".jsp", ".asp", ".aspx",
    ".html", ".htm", ".xhtml", ".shtml", ".svg", ".svgz", ".reg", ".lnk", ".iso", ".img", ".bin", ".so", ".dylib",
    ".docm", ".dotm", ".xlsm", ".xlsb", ".xltm", ".xlam", ".pptm", ".potm", ".ppsm", ".ppam", ".sldm",
}
SUPPORTED_HUMAN = "TXT/MD/CSV/PDF/DOCX/XLSX/XLS/图片（图片需启用 OCR）"


@dataclass
class ParsedSection:
    locator: str
    text: str


@dataclass
class ParsedDocument:
    filename: str = ""
    ext: str = ""
    mime: str = ""
    text: str = ""
    sections: list[ParsedSection] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    pages: int | None = None
    parser: str = ""
    ocr_used: bool = False

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.text.strip()) and bool(self.sections)


def _ext(filename: str) -> str:
    return Path(filename or "").suffix.lower()


def safe_mime(filename: str) -> str:
    guessed = mimetypes.guess_type(filename or "")[0]
    ext = _ext(filename)
    overrides = {
        ".md": "text/markdown",
        ".markdown": "text/markdown",
        ".txt": "text/plain",
        ".csv": "text/csv",
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
    }
    return overrides.get(ext) or guessed or "application/octet-stream"


def validate_upload(filename: str, data: bytes) -> tuple[str, str]:
    """校验文件名/扩展名/大小/可执行魔数；返回 (ext, mime)。失败抛 AppError。"""
    name = (filename or "").strip()
    if not name:
        raise AppError(422, "UNSUPPORTED_FILE_TYPE", "缺少文件名，无法判断文件类型")
    ext = _ext(name)
    if not ext:
        raise AppError(422, "UNSUPPORTED_FILE_TYPE", f"文件缺少扩展名；仅支持 {SUPPORTED_HUMAN}")
    if ext in REJECTED_EXTENSIONS:
        raise AppError(
            422, "UNSAFE_FILE_TYPE",
            f"不支持的文件类型 {ext}：已拒绝可执行文件、脚本、HTML 与宏启用文档",
            detail=f"extension={ext}",
        )
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            422, "UNSUPPORTED_FILE_TYPE",
            f"不支持的文件类型 {ext}；仅支持 {SUPPORTED_HUMAN}",
            detail=f"extension={ext}",
        )
    settings = get_settings()
    max_bytes = int(settings.upload_max_mb) * 1024 * 1024
    if len(data) > max_bytes:
        raise AppError(
            413, "FILE_TOO_LARGE",
            f"文件大小 {len(data)} 字节超出上限 {settings.upload_max_mb} MB",
            detail=f"size={len(data)}; max_bytes={max_bytes}",
        )
    if len(data) == 0:
        raise AppError(422, "EMPTY_FILE", "上传文件为空")
    # 可执行/二进制魔数（即使伪造扩展名也拒收）
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF" or data[:4] == b"\xca\xfe\xba\xbe":
        raise AppError(422, "UNSAFE_FILE_TYPE", "文件内容为可执行二进制，已拒绝")
    return ext, safe_mime(name)


def _decode_text(data: bytes) -> str:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别文本编码（支持 UTF-8 / GB18030）")


def _normalize(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _looks_binary(text: str) -> bool:
    if not text:
        return False
    control = sum(1 for ch in text if ord(ch) < 32 and ch not in "\n\r\t")
    return control / max(1, len(text)) > 0.08


def _markdown_sections(text: str) -> list[ParsedSection]:
    pattern = re.compile(r"(?m)^(#{1,6})\s+(.+?)\s*$")
    matches = list(pattern.finditer(text))
    if not matches:
        return []
    sections: list[ParsedSection] = []
    preamble = text[:matches[0].start()].strip()
    if preamble:
        sections.append(ParsedSection("§0", preamble))
    index = 0
    for i, match in enumerate(matches):
        index += 1
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        segment = text[match.start():end].strip()
        if segment:
            sections.append(ParsedSection(f"§{index}", segment))
    return sections


def _plain_sections(text: str) -> list[ParsedSection]:
    """按空行分段并合并为约 800 字的块，定位 §1、§2…"""
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if not paragraphs:
        return []
    sections: list[ParsedSection] = []
    buffer: list[str] = []
    length = 0
    index = 0
    for paragraph in paragraphs:
        if buffer and length + len(paragraph) + 2 > CHUNK_SIZE:
            index += 1
            sections.append(ParsedSection(f"§{index}", "\n\n".join(buffer)))
            buffer = []
            length = 0
        buffer.append(paragraph)
        length += len(paragraph) + 2
    if buffer:
        index += 1
        sections.append(ParsedSection(f"§{index}", "\n\n".join(buffer)))
    return sections


def _window_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """按 ~size 字符切分，优先在句/段边界断开；相邻块保留 overlap 字符重叠。"""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks: list[str] = []
    n = len(text)
    start = 0
    separators = ("\n\n", "\n", "。", "；", "！", "？", ". ", "; ", "，", ",")
    while start < n and len(chunks) < MAX_CHUNKS:
        end = min(start + size, n)
        if end < n:
            window = text[end:min(n, end + 200)]
            best = -1
            for sep in separators:
                idx = window.find(sep)
                if idx >= 0:
                    candidate = idx + len(sep)
                    if best < 0 or candidate < best:
                        best = candidate
            if best > 0:
                end = min(n, end + best)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= n:
            break
        next_start = max(start + 1, end - overlap)
        while next_start < n and text[next_start] in " \n\t":
            next_start += 1
        start = next_start
    return chunks


def _section_chunks(sections: list[ParsedSection]) -> list[dict[str, str]]:
    chunks: list[dict[str, str]] = []
    for section in sections:
        windows = _window_text(section.text)
        for sub_index, window in enumerate(windows):
            locator = section.locator if sub_index == 0 else f"{section.locator}-{sub_index + 1}"
            chunks.append({"locator": locator, "text": window, "content_hash": sha256_text(window)})
            if len(chunks) >= MAX_CHUNKS:
                return chunks
    return chunks


# ---------------------------------------------------------------- 各格式解析器
def _parse_text_file(ext: str, data: bytes) -> ParsedDocument:
    text = _normalize(_decode_text(data))
    if _looks_binary(text):
        raise ValueError("文件内容不是可解析文本")
    if not text:
        raise ValueError("文本内容为空")
    sections = _markdown_sections(text) if ext in {".md", ".markdown"} else []
    if not sections and ext in {".txt"}:
        sections = _markdown_sections(text)
    if not sections:
        sections = _plain_sections(text)
    return ParsedDocument(text=text, sections=sections, parser="text")


def _parse_pdf(data: bytes) -> ParsedDocument:
    import fitz  # PyMuPDF

    doc = fitz.open(stream=data, filetype="pdf")
    try:
        if getattr(doc, "needs_pass", False):
            raise ValueError("PDF 已加密，无法解析；请上传未加密版本")
        pages = int(doc.page_count)
        sections: list[ParsedSection] = []
        page_texts: list[str] = []
        for page_index in range(pages):
            page = doc.load_page(page_index)
            try:
                text = _normalize(page.get_text("text") or "")
            except Exception:
                text = ""
            if text:
                sections.append(ParsedSection(f"p{page_index + 1}", text))
                page_texts.append(text)
        if not page_texts:
            raise ValueError("PDF 未抽取到可检索文本（可能为扫描件）；请启用 OCR 或上传可解析文档")
        full_text = "\n\n".join(page_texts)
        warnings: list[str] = []
        if len(page_texts) < pages:
            warnings.append(f"PDF 共 {pages} 页，仅 {len(page_texts)} 页抽取到文本；空白页/扫描页未生成片段")
        return ParsedDocument(
            text=full_text, sections=sections, pages=pages, warnings=warnings, parser="pymupdf",
        )
    finally:
        doc.close()


def _parse_docx(data: bytes) -> ParsedDocument:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(io.BytesIO(data))
    parts: list[str] = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph = Paragraph(child, doc)
            text = (paragraph.text or "").strip()
            if not text:
                continue
            style_name = ""
            try:
                style_name = (paragraph.style.name or "") if paragraph.style is not None else ""
            except Exception:
                style_name = ""
            lowered = style_name.lower()
            if lowered.startswith("heading") or style_name.startswith("标题") or lowered == "title":
                level = "##"
                match = re.search(r"(\d+)", style_name)
                if match:
                    level = "#" * max(1, min(6, int(match.group(1))))
                parts.append(f"{level} {text}")
            else:
                parts.append(text)
        elif tag == "tbl":
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                cells = [" ".join((cell.text or "").split()) for cell in row.cells]
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                parts.append("\n".join(rows))
    text = _normalize("\n\n".join(parts))
    if not text:
        raise ValueError("DOCX 未抽取到文本内容")
    sections = _markdown_sections(text) or _plain_sections(text)
    return ParsedDocument(text=text, sections=sections, parser="python-docx")


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.6g}"
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            pass
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


def _table_payload(sheet_index: int, sheet_name: str, rows: list[tuple[int, list[str]]]) -> tuple[str, list[ParsedSection]]:
    """把工作表行按 ~700 字符分组为带 row 定位的片段。"""
    if not rows:
        return "", []
    text_lines: list[str] = []
    sections: list[ParsedSection] = []
    buffer: list[str] = []
    start_row: int | None = None
    last_row: int | None = None
    length = 0

    def flush():
        nonlocal buffer, start_row, last_row, length
        if not buffer or start_row is None or last_row is None:
            return
        locator = f"table-{sheet_index}:row-{start_row}" if start_row == last_row else (
            f"table-{sheet_index}:row-{start_row}-{last_row}"
        )
        heading = f"## {sheet_name}"
        sections.append(ParsedSection(locator, heading + "\n" + "\n".join(buffer)))
        buffer = []
        start_row = None
        last_row = None
        length = 0

    for row_no, cells in rows:
        line = " | ".join(cells).strip()
        if not line:
            continue
        text_lines.append(line)
        if buffer and length + len(line) + 1 > 700:
            flush()
        if start_row is None:
            start_row = row_no
        buffer.append(line)
        last_row = row_no
        length += len(line) + 1
    flush()
    heading = f"## {sheet_name}"
    full = heading + "\n" + "\n".join(text_lines)
    return full, sections


def _parse_xlsx(data: bytes) -> ParsedDocument:
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        parts: list[str] = []
        sections: list[ParsedSection] = []
        sheet_count = 0
        for sheet_index, sheet in enumerate(workbook.worksheets, start=1):
            sheet_count += 1
            rows: list[tuple[int, list[str]]] = []
            for row_index, values in enumerate(sheet.iter_rows(values_only=True), start=1):
                cells = [_cell_text(value) for value in values]
                while cells and not cells[-1]:
                    cells.pop()
                if not cells or not any(cells):
                    continue
                rows.append((row_index, cells))
            sheet_text, sheet_sections = _table_payload(sheet_index, sheet.title or f"Sheet{sheet_index}", rows)
            if sheet_text:
                parts.append(sheet_text)
                sections.extend(sheet_sections)
        text = _normalize("\n\n".join(parts))
        if not text:
            raise ValueError("XLSX 未抽取到表格内容")
        return ParsedDocument(text=text, sections=sections, pages=sheet_count, parser="openpyxl")
    finally:
        try:
            workbook.close()
        except Exception:
            pass


def _parse_xls(data: bytes) -> ParsedDocument:
    import xlrd

    book = xlrd.open_workbook(file_contents=data)
    parts: list[str] = []
    sections: list[ParsedSection] = []
    for sheet_index in range(book.nsheets):
        sheet = book.sheet_by_index(sheet_index)
        rows: list[tuple[int, list[str]]] = []
        for row_index in range(sheet.nrows):
            cells: list[str] = []
            for col_index in range(sheet.ncols):
                cell = sheet.cell(row_index, col_index)
                value: Any = cell.value
                try:
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        value = xlrd.xldate_as_datetime(cell.value, book.datemode)
                except Exception:
                    value = cell.value
                cells.append(_cell_text(value))
            while cells and not cells[-1]:
                cells.pop()
            if not cells or not any(cells):
                continue
            rows.append((row_index + 1, cells))
        sheet_text, sheet_sections = _table_payload(sheet_index + 1, sheet.name or f"Sheet{sheet_index + 1}", rows)
        if sheet_text:
            parts.append(sheet_text)
            sections.extend(sheet_sections)
    text = _normalize("\n\n".join(parts))
    if not text:
        raise ValueError("XLS 未抽取到表格内容")
    return ParsedDocument(text=text, sections=sections, pages=book.nsheets, parser="xlrd")


def _parse_image(data: bytes) -> ParsedDocument:
    settings = get_settings()
    if not settings.ocr_enabled:
        raise ValueError("图片未启用 OCR（XIAOSU_OCR_ENABLED=false），未抽取到文本；启用 OCR 后可重试解析")
    try:
        import pytesseract  # type: ignore
        from PIL import Image
    except Exception:
        raise ValueError("图片 OCR 依赖不可用（未安装 pytesseract/Pillow）；未抽取到文本")
    try:
        image = Image.open(io.BytesIO(data))
        try:
            text = pytesseract.image_to_string(image, lang="chi_sim+eng")
        except Exception:
            text = pytesseract.image_to_string(image)
    except Exception as exc:
        raise ValueError(f"图片 OCR 失败：{type(exc).__name__}")
    text = _normalize(text or "")
    if not text:
        raise ValueError("图片 OCR 未识别到文本")
    sections = _plain_sections(text)
    return ParsedDocument(text=text, sections=sections, warnings=["文本来自图片 OCR，需人工校对"], parser="ocr", ocr_used=True)


_PARSERS: dict[str, Callable[[bytes], ParsedDocument]] = {
    ".pdf": _parse_pdf,
    ".docx": _parse_docx,
    ".xlsx": _parse_xlsx,
    ".xls": _parse_xls,
}


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    """解析原件；不抛异常（除校验类 AppError 外），失败写入 error。"""
    ext = _ext(filename)
    mime = safe_mime(filename)
    try:
        if ext in TEXT_EXTENSIONS:
            parsed = _parse_text_file(ext, data)
        elif ext in IMAGE_EXTENSIONS:
            parsed = _parse_image(data)
        elif ext in _PARSERS:
            parsed = _PARSERS[ext](data)
        else:
            return ParsedDocument(filename=filename, ext=ext, mime=mime, error=f"不支持的文件类型 {ext}", parser="")
        parsed.filename = filename
        parsed.ext = ext
        parsed.mime = mime
        if not parsed.text.strip() and parsed.error is None:
            parsed.error = "未抽取到可检索文本"
        if parsed.error is None and len(parsed.sections) == 0:
            parsed.error = "未生成可检索片段"
        return parsed
    except ValueError as exc:
        return ParsedDocument(filename=filename, ext=ext, mime=mime, error=str(exc)[:400], parser=ext.lstrip("."))
    except Exception as exc:  # 损坏文件/依赖异常等
        return ParsedDocument(
            filename=filename, ext=ext, mime=mime,
            error=f"解析失败（{type(exc).__name__}）：{str(exc)[:200]}",
            parser=ext.lstrip("."),
        )


def build_chunks(parsed: ParsedDocument) -> list[dict[str, Any]]:
    """由解析结果生成片段：{chunk_no, locator, text, content_hash}。"""
    if parsed.error or not parsed.text.strip():
        return []
    sections = parsed.sections or _plain_sections(parsed.text)
    raw_chunks = _section_chunks(sections)
    if len(raw_chunks) > MAX_CHUNKS:
        raw_chunks = raw_chunks[:MAX_CHUNKS]
        if "文档过长，仅索引前 2000 个片段" not in parsed.warnings:
            parsed.warnings.append("文档过长，仅索引前 2000 个片段")
    return [
        {
            "chunk_no": index,
            "locator": chunk["locator"],
            "text": chunk["text"],
            "content_hash": chunk["content_hash"],
            "asset_id": None,
        }
        for index, chunk in enumerate(raw_chunks)
    ]


__all__ = [
    "ParsedDocument",
    "ParsedSection",
    "ALLOWED_EXTENSIONS",
    "REJECTED_EXTENSIONS",
    "IMAGE_EXTENSIONS",
    "validate_upload",
    "parse_document",
    "build_chunks",
    "safe_mime",
    "CHUNK_SIZE",
    "CHUNK_OVERLAP",
]
