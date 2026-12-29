"""图像质控、只读派生归一化与以图找品候选（确定性、本地、无 VLM）。

原则：
- 只评估可观测的图像质量（清晰度/曝光/对比度/裁剪），不推断材料、牌号、阻燃或性能结论；
- 归一化结果仅作为只读派生图，记录处理参数与前后差异，原件与哈希由调用方保持不变；
- 以图找品只返回待确认线索，不写产品、不写需求画像。
"""
from __future__ import annotations

import io
import math
import mimetypes
from datetime import date
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import UserContext
from ..config import get_settings
from ..db_types import utcnow
from ..errors import AppError, not_found
from ..models import Attachment, ImageMatchRun, Product
from ..security import safe_filename, sha256_bytes
from ..storage import get_storage
from .audit import write_audit
from .requirement_tokens import attachment_content_url

DISCLAIMER = "相同外观不等于同一牌号；仅待确认线索"
MATCH_THRESHOLD = 0.35
IMAGE_SEARCH_EXTS = {"jpg", "jpeg", "png", "webp"}
IMAGE_SEARCH_MAX_PIXELS = 40_000_000

# 阈值（可由测试与后续校准调整；仅影响质量提示，不构成材料结论）
BLUR_SEVERE = 35.0
BLUR_MILD = 120.0
LOW_DETAIL_CONTRAST = 4.0
LOW_DETAIL_EDGE = 1.2


# ---------------------------------------------------------------- 基础工具
def _load_image(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("无法解析图片文件（可能损坏或不是受支持的图片格式）") from exc
    return ImageOps.exif_transpose(img)


def _gray_array(image: Image.Image, size: int = 256) -> np.ndarray:
    gray = image.convert("L")
    gray.thumbnail((size, size), Image.Resampling.LANCZOS, reducing_gap=2.0)
    return np.asarray(gray, dtype=np.float32)


def _laplacian_variance(arr: np.ndarray) -> float:
    if arr.shape[0] < 3 or arr.shape[1] < 3:
        return 0.0
    lap = (
        -4.0 * arr[1:-1, 1:-1]
        + arr[:-2, 1:-1]
        + arr[2:, 1:-1]
        + arr[1:-1, :-2]
        + arr[1:-1, 2:]
    )
    return float(lap.var())


def _edge_strength(arr: np.ndarray) -> float:
    if arr.shape[1] < 2 or arr.shape[0] < 2:
        return 0.0
    gx = np.abs(np.diff(arr, axis=1)).mean()
    gy = np.abs(np.diff(arr, axis=0)).mean()
    return float(gx + gy)


def foreground_mask(image: Image.Image) -> tuple[np.ndarray | None, bool]:
    """估计前景掩码（透明通道优先，否则以四角背景色差估计）；仅用于结构与主色启发式。"""
    rgba = image.convert("RGBA")
    arr = np.asarray(rgba)
    h, w = arr.shape[:2]
    if h < 8 or w < 8:
        return None, False
    alpha = arr[..., 3].astype(np.float32)
    transparent_pixels = float((alpha < 250).mean())
    has_alpha = transparent_pixels > 0.05
    if has_alpha:
        mask = alpha > 128.0
        return mask, True
    rgb = arr[..., :3].astype(np.float32)
    k = max(2, min(8, min(h, w) // 20))
    corners = np.concatenate(
        [
            rgb[:k, :k].reshape(-1, 3),
            rgb[:k, -k:].reshape(-1, 3),
            rgb[-k:, :k].reshape(-1, 3),
            rgb[-k:, -k:].reshape(-1, 3),
        ],
        axis=0,
    )
    bg = np.median(corners, axis=0)
    diff = np.abs(rgb - bg).mean(axis=2)
    mask = diff > 26.0
    if mask.mean() < 0.015:
        return None, False
    return mask, False


def detect_structure_tags(image: Image.Image) -> list[str]:
    """由宽高比与前景几何估计可见结构标签；不是材料或品类识别。"""
    w, h = image.size
    ratio = w / max(h, 1)
    tags: list[str] = []
    mask, has_alpha = foreground_mask(image)
    shape = "方形" if 0.8 <= ratio <= 1.25 else ("长条" if ratio >= 1.8 else "长方形")
    if mask is not None:
        ys, xs = np.where(mask)
        if len(xs) > 0:
            x0, x1 = int(xs.min()), int(xs.max())
            y0, y1 = int(ys.min()), int(ys.max())
            bw = max(1, x1 - x0 + 1)
            bh = max(1, y1 - y0 + 1)
            bbox_ratio = bw / bh
            fill = float(mask[y0 : y1 + 1, x0 : x1 + 1].mean())
            # 圆形：外接矩形四角大多为背景且填充率较高
            cw = max(1, int(bw * 0.12))
            ch = max(1, int(bh * 0.12))
            corners = [
                mask[y0 : y0 + ch, x0 : x0 + cw],
                mask[y0 : y0 + ch, x1 - cw + 1 : x1 + 1],
                mask[y1 - ch + 1 : y1 + 1, x0 : x0 + cw],
                mask[y1 - ch + 1 : y1 + 1, x1 - cw + 1 : x1 + 1],
            ]
            corner_hit = float(np.mean([c.mean() for c in corners]))
            if 0.7 <= bbox_ratio <= 1.42 and corner_hit <= 0.35 and fill >= 0.62:
                shape = "圆形"
            elif shape == "圆形":
                shape = "方形"
            if 0.8 <= bbox_ratio <= 1.25 and shape not in ("圆形",):
                shape = "方形"
        tags.append(shape)
    else:
        tags.append(shape)
    if has_alpha:
        tags.append("透明")
    if ratio >= 1.8 or (mask is not None and ratio >= 1.5):
        tags.append("长条")
    # 去重保序
    return list(dict.fromkeys(tags))


def _gray_world_normalize(image: Image.Image) -> tuple[Image.Image, list[float]]:
    """灰世界白平衡 + 自动对比度，输出只读派生图（不宣称真实色号）。"""
    rgb = image.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32)
    means = arr.reshape(-1, 3).mean(axis=0)
    target = float(means.mean()) if means.mean() > 0 else 127.0
    gains = [float(target / m) if m > 1e-6 else 1.0 for m in means]
    balanced = arr * np.asarray(gains, dtype=np.float32).reshape(1, 1, 3)
    balanced = np.clip(balanced, 0, 255).astype(np.uint8)
    derived = Image.fromarray(balanced, mode="RGB")
    derived = ImageOps.autocontrast(derived, cutoff=0.5)
    return derived, [round(g, 4) for g in gains]


def analyze_image(data: bytes, filename: str = "") -> dict[str, Any]:
    """图片质控与归一化。输入原始字节；返回质量指标、派生图字节与处理前后差异。"""
    image = _load_image(data)
    width, height = image.size
    if width * height > IMAGE_SEARCH_MAX_PIXELS:
        raise ValueError("图片像素过大，请压缩后重试")

    arr = _gray_array(image, 256)
    blur_score = _laplacian_variance(arr)
    brightness = float(arr.mean())
    contrast = float(arr.std())
    edge = _edge_strength(arr)
    over_ratio = float((arr >= 250).mean())
    under_ratio = float((arr <= 8).mean())
    clipping_ratio = float(((arr >= 250) | (arr <= 5)).mean())

    # 近似纯色/平滑渐变没有可评估的高频纹理；仍有明显边缘能量的模糊图不会被当作“低细节”放过
    low_detail = contrast < LOW_DETAIL_CONTRAST or (edge < LOW_DETAIL_EDGE and blur_score < 1.5)
    overexposed = (over_ratio >= 0.35 and brightness >= 225.0) or brightness >= 245.0
    underexposed = (under_ratio >= 0.35 and brightness <= 60.0) or brightness <= 20.0
    severe_over = (over_ratio >= 0.55 and brightness >= 240.0) or brightness >= 248.0
    severe_under = (under_ratio >= 0.55 and brightness <= 40.0) or brightness <= 12.0
    severe_blur = (not low_detail) and blur_score < BLUR_SEVERE
    mild_blur = (not low_detail) and BLUR_SEVERE <= blur_score < BLUR_MILD

    warnings: list[str] = []
    if low_detail:
        warnings.append("图像细节较少（近似纯色或平滑渐变），清晰度评估仅供参考")
    elif severe_blur:
        warnings.append("图片严重模糊：建议对焦后补拍清晰照片，暂不提供高置信外观候选")
    elif mild_blur:
        warnings.append("图片清晰度偏低：建议靠近拍摄或补拍")
    if severe_over or overexposed:
        warnings.append("图片过曝（高光区域过多）：建议避免强光/反光后补拍")
    elif over_ratio > 0.25:
        warnings.append("高光区域较多，可能影响颜色判断")
    if severe_under or underexposed:
        warnings.append("图片欠曝（暗部区域过多）：建议补光后补拍")
    elif under_ratio > 0.25:
        warnings.append("暗部区域较多，可能影响颜色判断")
    if min(width, height) < 160:
        warnings.append("图片分辨率较低，细节可能不足")
    severe_reasons: list[str] = []
    if severe_blur:
        severe_reasons.append("模糊")
    if severe_over or overexposed:
        severe_reasons.append("过曝")
    if severe_under or underexposed:
        severe_reasons.append("欠曝")
    passed = not severe_reasons

    # 只读派生图：限制长边 1600 后做灰世界白平衡 + 自动对比度，输出 PNG
    work = image.convert("RGB")
    if max(work.size) > 1600:
        work.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    before_rgb = np.asarray(work, dtype=np.float32).reshape(-1, 3).mean(axis=0)
    before_gray = _gray_array(work, 256)
    normalized, gains = _gray_world_normalize(work)
    after_gray = _gray_array(normalized, 256)
    after_rgb = np.asarray(normalized, dtype=np.float32).reshape(-1, 3).mean(axis=0)
    buf = io.BytesIO()
    normalized.save(buf, format="PNG", optimize=False)
    normalized_bytes = buf.getvalue()

    quality = {
        "blur_score": round(blur_score, 2),
        "brightness": round(brightness, 2),
        "contrast": round(contrast, 2),
        "edge_strength": round(edge, 2),
        "overexposed": bool(overexposed),
        "underexposed": bool(underexposed),
        "overexposed_ratio": round(over_ratio, 4),
        "underexposed_ratio": round(under_ratio, 4),
        "clipping_ratio": round(clipping_ratio, 4),
        "width": width,
        "height": height,
        "warnings": warnings,
        "passed": passed,
        "severe_issues": severe_reasons,
        "low_detail": bool(low_detail),
        "note": "仅评估可观测的图像质量，不推断材质、牌号、阻燃或性能结论",
    }
    differences = {
        "brightness_before": round(float(before_gray.mean()), 2),
        "brightness_after": round(float(after_gray.mean()), 2),
        "contrast_before": round(float(before_gray.std()), 2),
        "contrast_after": round(float(after_gray.std()), 2),
        "mean_rgb_before": [round(float(x), 2) for x in before_rgb],
        "mean_rgb_after": [round(float(x), 2) for x in after_rgb],
        "white_balance_gains_rgb": gains,
        "operations": ["exif_transpose", "resize_max_1600", "gray_world_white_balance", "autocontrast", "png"],
        "note": "归一化为只读派生图，仅用于可读性参考；校正后颜色不代表真实色号，原件与哈希保持不变",
    }
    return {
        "quality": quality,
        "normalized_bytes": normalized_bytes,
        "normalized_mime": "image/png",
        "differences": differences,
    }


def ocr_image_bytes(data: bytes, filename: str = "") -> tuple[str, str | None]:
    """可选的 OCR；未启用或依赖不可用时返回空文本，不猜测内容。"""
    settings = get_settings()
    if not settings.ocr_enabled:
        return "", None
    try:
        import pytesseract  # type: ignore
    except Exception:
        return "", "OCR 组件不可用"
    try:
        image = _load_image(data).convert("RGB")
        text = pytesseract.image_to_string(image, lang="chi_sim+eng") or ""
        return text.strip(), None
    except Exception as exc:  # 识别失败不应使上传失败
        return "", f"OCR 识别失败：{type(exc).__name__}"


# ---------------------------------------------------------------- 颜色与结构评分
def parse_hex_color(value: str | None) -> tuple[int, int, int] | None:
    raw = (value or "").strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        return None
    try:
        return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    except ValueError:
        return None


def rgb_to_lab(rgb: tuple[float, float, float] | np.ndarray) -> tuple[float, float, float]:
    def _lin(c: float) -> float:
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (_lin(float(x)) for x in rgb)
    x = r * 0.4124564 + g * 0.3575761 + b * 0.1804375
    y = r * 0.2126729 + g * 0.7151522 + b * 0.0721750
    z = r * 0.0193339 + g * 0.1191920 + b * 0.9503041
    xr, yr, zr = x / 0.95047, y / 1.0, z / 1.08883

    def _f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0

    fx, fy, fz = _f(xr), _f(yr), _f(zr)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def delta_e76(lab1: tuple[float, float, float], lab2: tuple[float, float, float]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(lab1, lab2)))


def median_subject_color(image: Image.Image) -> tuple[int, int, int]:
    """取前景（或中心区域）像素中位数作为主色；用于与产品参考色比较。"""
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    mask, _ = foreground_mask(image)
    if mask is not None and float(mask.mean()) >= 0.03:
        pixels = rgb[mask]
    else:
        h, w = rgb.shape[:2]
        y0, y1 = h // 4, max(h // 4 + 1, h - h // 4)
        x0, x1 = w // 4, max(w // 4 + 1, w - w // 4)
        pixels = rgb[y0:y1, x0:x1].reshape(-1, 3)
    med = np.median(pixels, axis=0)
    return int(round(float(med[0]))), int(round(float(med[1]))), int(round(float(med[2])))


def data_completeness(product: Product) -> float:
    checks = [
        bool((product.grade_code or "").strip()),
        bool((product.name or "").strip()),
        bool((product.supplier or "").strip()),
        bool((product.polymer_code or "").strip()),
        parse_hex_color(product.color_hex) is not None,
        bool(product.shape_tags_json),
        bool(product.features_json or product.application_tags_json),
        product.version_no is not None,
    ]
    return round(sum(1 for c in checks if c) / len(checks), 4)


def structure_score(product: Product, detected_tags: list[str]) -> tuple[float, list[str]]:
    product_tags = [str(t) for t in (product.shape_tags_json or []) if str(t).strip()]
    if not product_tags:
        return 0.5, []
    detected = set(detected_tags)
    hits = [t for t in product_tags if t in detected]
    return round(len(hits) / len(product_tags), 4), hits


def _confidence(overall: float) -> str:
    if overall >= 0.72:
        return "high"
    if overall >= 0.5:
        return "medium"
    return "low"


def score_products(products: list[Product], image: Image.Image, quality: dict[str, Any]) -> list[dict[str, Any]]:
    detected_tags = detect_structure_tags(image)
    subject_rgb = median_subject_color(image)
    subject_lab = rgb_to_lab(subject_rgb)
    scored: list[dict[str, Any]] = []
    for product in products:
        color_hex = parse_hex_color(product.color_hex)
        if color_hex is None:
            color_score = 0.0
            delta_e = None
        else:
            delta_e = delta_e76(rgb_to_lab(color_hex), subject_lab)
            color_score = max(0.0, 1.0 - delta_e / 100.0)
        aspect, tags_hit = structure_score(product, detected_tags)
        completeness = data_completeness(product)
        overall = 0.65 * color_score + 0.15 * aspect + 0.20 * completeness
        overall = round(overall, 4)
        if overall < MATCH_THRESHOLD:
            continue
        hit_features: list[str] = []
        differences: list[str] = []
        if delta_e is not None:
            hit_features.append(f"主色接近参考色（ΔE76≈{delta_e:.1f}）")
            differences.append(f"颜色差异 ΔE76≈{delta_e:.1f}（受光照/白平衡影响，仅供参考）")
            if delta_e > 25:
                differences.append("色差较大，可能受拍摄光照影响，需以实物/色板确认")
        else:
            differences.append("产品参考色缺失，无法比较颜色")
        if tags_hit:
            hit_features.append("可见结构标签命中：" + "、".join(tags_hit))
        else:
            differences.append(f"结构标签未命中（图片可见结构：{'、'.join(detected_tags) or '未知'}；产品标签：{'、'.join(str(t) for t in (product.shape_tags_json or [])) or '无'}）")
        hit_features.append(f"数据完整度 {completeness:.2f}")
        differences.append("图片无法确认材质、牌号、阻燃或性能；应用场景未知，需人工核对")
        scored.append(
            {
                "product_id": product.id,
                "grade_code": product.grade_code,
                "name": product.name,
                "supplier": product.supplier,
                "polymer_code": product.polymer_code,
                "color_hex": product.color_hex,
                "similarity": overall,
                "color_score": round(color_score, 4),
                "aspect_score": aspect,
                "data_completeness": completeness,
                "delta_e": round(delta_e, 2) if delta_e is not None else None,
                "confidence": _confidence(overall) if quality.get("passed") else "low",
                "hit_features": hit_features,
                "differences": differences,
                "reference_image_url": f"/api/v1/products/{product.id}/image",
                "evidence_version": product.version_no,
                "note": DISCLAIMER,
                "status": "pending_confirmation",
            }
        )
    scored.sort(key=lambda c: (-c["similarity"], c["grade_code"] or ""))
    top = scored[:5]
    for idx, item in enumerate(top, start=1):
        item["rank"] = idx
    return top


# ---------------------------------------------------------------- 以图找品
def run_image_search(
    db: Session,
    user: UserContext,
    *,
    data: bytes,
    filename: str,
    content_type: str | None = None,
    requirement_id: str | None = None,
) -> dict[str, Any]:
    from ..models import Requirement

    settings = get_settings()
    original_name = safe_filename(filename or "image")
    ext = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    if ext not in IMAGE_SEARCH_EXTS:
        raise AppError(
            422,
            "UPLOAD_REJECTED",
            "仅支持 JPG/JPEG/PNG/WEBP 图片",
            errors=[{"field": "file", "reason": "unsupported_type", "filename": original_name}],
        )
    if not data:
        raise AppError(422, "UPLOAD_REJECTED", "上传文件为空", errors=[{"field": "file", "reason": "empty"}])
    if len(data) > settings.upload_max_mb * 1024 * 1024:
        raise AppError(
            413,
            "UPLOAD_REJECTED",
            f"图片过大（上限 {settings.upload_max_mb} MB）",
            errors=[{"field": "file", "reason": "too_large"}],
        )
    req = None
    if requirement_id:
        req = db.scalar(
            select(Requirement).where(Requirement.id == requirement_id, Requirement.tenant_id == user.tenant_id).limit(1)
        )
        if req is None:
            raise not_found("需求", requirement_id)
    try:
        info = analyze_image(data, original_name)
    except ValueError as exc:
        raise AppError(422, "UPLOAD_REJECTED", f"图片无法解析：{exc}", errors=[{"field": "file", "reason": "invalid_image"}]) from exc
    quality = info["quality"]
    normalized_bytes = info["normalized_bytes"]
    normalized_mime = info["normalized_mime"]
    differences = info["differences"]
    image = _load_image(data)
    mime = (content_type or "").split(";")[0].strip() or mimetypes.guess_type(original_name)[0] or "image/jpeg"

    storage = get_storage()
    stored_original = storage.save_bytes(data, category="image_search", filename=original_name, mime=mime)
    stored_normalized = storage.save_bytes(
        normalized_bytes,
        category="image_search/normalized",
        filename=f"normalized_{original_name.rsplit('.', 1)[0]}.png",
        mime=normalized_mime,
    )

    today = date.today()
    products = list(
        db.scalars(
            select(Product).where(Product.tenant_id == user.tenant_id, Product.status == "published")
        ).all()
    )
    valid_products: list[Product] = []
    for p in products:
        if p.valid_from is not None and p.valid_from > today:
            continue
        if p.valid_to is not None and p.valid_to < today:
            continue
        valid_products.append(p)

    candidates: list[dict[str, Any]] = []
    if not quality.get("passed", False):
        reasons = "、".join(quality.get("severe_issues", [])) or "质量不足"
        message = f"图片质量不足（{reasons}），请补拍后再试；本次未返回外观候选"
    elif not valid_products:
        message = "未找到达到阈值的已发布有效产品候选；图片不能单独确定材料，请补充牌号或物性要求"
    else:
        candidates = score_products(valid_products, image, quality)
        if candidates:
            message = f"返回 {len(candidates)} 个外观候选（阈值 {MATCH_THRESHOLD}），均为待确认线索，不会自动写入需求画像"
        else:
            message = "未找到达到阈值的产品候选；图片外观相似度不足，请补充牌号或物性要求，系统不会强推候选"

    run = ImageMatchRun(
        tenant_id=user.tenant_id,
        requirement_id=requirement_id or None,
        quality_json={"quality": quality, "differences": differences, "normalized_mime": normalized_mime, "threshold": MATCH_THRESHOLD, "detected_structure_tags": detect_structure_tags(image)},
        normalized_uri=stored_normalized.uri,
        params_version="v1",
        engine="local-color-structure",
        candidates_json=candidates,
        created_by=user.id,
    )
    db.add(run)
    db.flush()
    attachment = Attachment(
        tenant_id=user.tenant_id,
        entity_type="image_search",
        entity_id=run.id,
        kind="image_search",
        original_name=original_name,
        mime=mime,
        size=len(data),
        sha256=sha256_bytes(data),
        object_uri=stored_original.uri,
        image_quality_json={
            "quality": quality,
            "differences": differences,
            "normalized_uri": stored_normalized.uri,
            "normalized_mime": normalized_mime,
            "params_version": "v1",
        },
        parse_status="parsed",
        uploaded_by=user.id,
    )
    db.add(attachment)
    db.flush()
    run.attachment_id = attachment.id
    write_audit(
        db,
        actor=user,
        action="product.image_search",
        object_type="image_match_run",
        object_id=run.id,
        summary=f"以图找品：{original_name}，候选 {len(candidates)} 个（不自动绑定）",
        detail={
            "requirement_id": requirement_id,
            "attachment_id": attachment.id,
            "quality_passed": bool(quality.get("passed")),
            "candidate_count": len(candidates),
            "candidate_product_ids": [c["product_id"] for c in candidates],
            "threshold": MATCH_THRESHOLD,
            "auto_bound": False,
            "profile_modified": False,
        },
        tenant_id=user.tenant_id,
    )
    db.commit()
    db.refresh(run)
    return {
        "run_id": run.id,
        "requirement_id": requirement_id,
        "attachment_id": attachment.id,
        "quality": quality,
        "differences": differences,
        "normalized": {
            "mime": normalized_mime,
            "differences": differences,
            "note": "只读派生图；原件与哈希保持不变",
        },
        "candidates": candidates,
        "threshold": MATCH_THRESHOLD,
        "message": message,
        "disclaimer": DISCLAIMER,
        "note": "候选仅作为待确认线索，不自动写入牌号、基体或性能结论；确认需由用户完成",
        "content_url": attachment_content_url(attachment.id),
        "created_at": utcnow().isoformat(),
    }
