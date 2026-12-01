from __future__ import annotations

import json
import re
from typing import Any
import httpx
from pydantic import BaseModel, Field
from .config import settings

DELIVERY_NOTE_SYSTEM_PROMPT = """你是东莞市德亨五金制品有限公司的外协送货单解析专家。
请从用户上传的外协送货单照片和补充说明中，严格提取以下 JSON 字段：
{
  "sales_order": "PO号，如 SAL-ORD-2026-00001 或 P09055，找不到填 null",
  "parent_item": "成品编号，如 DH00159 或 DH00307，找不到填 null",
  "component_item": "具体子件名称，如 扣身/底片/C扣/压针/螺杆/面板/底座，若整件则填成品名，找不到填 null",
  "supplier": "外协厂名称，如 万景通电镀加工/创达激光烧焊/钟俊元打磨加工，找不到填 null",
  "process_type": "必须从以下枚举选一：电镀/电抛/磨光/抛光/CNC/烧焊/激光/蚀刻/喷砂/喷油/其他",
  "direction": "必须为 发出 或 收回，无法判断填 null",
  "qty": 合格或发出数量(数字，找不到填 null),
  "unit_price": 单价(数字，找不到填 0),
  "defect_qty": 不良或需脱电/返电数量(数字，没有填 0),
  "defect_disposition": "退电镀厂脱电/退外协返电/车间内部返工/报废处理，无不良填 null",
  "missing_fields": ["列出缺失或字迹模糊的关键字段名"],
  "warnings": ["单位冲突、涂改痕迹、数量合计不一致等风险提示"]
}
硬性规则：
1. 绝不编造、猜测模糊的 PO 号或数量；看不清一律填 null 并写入 missing_fields。
2. 遇到件/对/套/串单位混用时，不要静默换算，必须写入 warnings 交由人工确认。
3. 仅返回合法 JSON，不要输出多余解释文本。"""

PROCESS_NORMALIZE_MAP = {
    "挂镀": "电镀",
    "滚镀": "电镀",
    "真空镀": "电镀",
    "pvd": "电镀",
    "抛光": "磨光/抛光",
    "打磨": "磨光/抛光",
    "磨光": "磨光/抛光",
    "激光": "激光/蚀刻",
    "蚀刻": "激光/蚀刻",
    "焊接": "烧焊",
    "喷油": "喷砂/喷油",
    "喷砂": "喷砂/喷油",
}

VALID_PROCESSES = {"电镀", "电抛", "磨光/抛光", "CNC", "烧焊", "激光/蚀刻", "喷砂/喷油", "其他"}


class OCRParseRequest(BaseModel):
    idempotency_key: str
    wecom_user_id: str
    image_url_or_data_uri: str = Field("", description="外协送货单图片 URL 或 data:image/jpeg;base64,...")
    voice_or_text_note: str = Field("", description="外协员语音转文字或补充文字说明")
    auto_send_wecom_card: bool = False


def normalize_process_type(raw: str | None) -> str:
    if not raw:
        return "其他"
    val = raw.strip()
    if val in VALID_PROCESSES:
        return val
    low = val.lower()
    for k, target in PROCESS_NORMALIZE_MAP.items():
        if k in low:
            return target
    return "其他"


def parse_note_offline(note: str) -> dict[str, Any]:
    """离线/无 LLM 密钥时的规则兜底解析（严格防幻觉 + 覆盖德亨 20串(4200)、1000米、合批毛胚与全批不良）。"""
    text = (note or "").strip()
    po_m = re.search(r"(SAL-ORD-\d{4}-\d+|PO[-A-Z0-9]+|LD\d+-\d+|P\d{4,})", text, re.IGNORECASE)
    item_m = re.search(r"(DH\d{3,6}[A-Z0-9-]*|RM-[A-Z0-9-]+|\b30\d{4}\b)", text, re.IGNORECASE)
    sup_m = re.search(r"(?:发往|收回自|供应商[:：]?|外协厂[:：]?|发)\s*([\u4e00-\u9fa5A-Za-z0-9]+(?:加工|烧焊|电镀|五金|厂|隆盛达|洪丽|钟俊元|创达))", text)
    if not sup_m:
        sup_m = re.search(r"([\u4e00-\u9fa5A-Za-z0-9]{2,12}(?:电镀加工|打磨加工|激光烧焊|CNC加工|隆盛达|钟俊元|创达))", text)
    direction = (
        "收回"
        if any(k in text for k in ("收回", "已回", "电镀回", "退回", "送回"))
        else ("发出" if any(k in text for k in ("发出", "发往", "发电镀", "发烧焊", "发")) else None)
    )

    is_batch_pool = any(k in text for k in ("合批", "通用毛胚", "多PO"))
    warnings: list[str] = []
    source_uom = "件"
    source_qty: float | None = None
    qty: float | None = None

    # 场景 A：明确写出“20串(4200)”双单位换算
    dual_m = re.search(r"(\d+(?:\.\d+)?)\s*(串|米|对|套)\s*[（(]\s*(\d+(?:\.\d+)?)\s*(?:件|个|条)?\s*[）)]", text)
    # 场景 B：仅写了“1000米”/“20串”但未给标准件换算 -> 必须拦截禁止静默 1:1 入账
    raw_nonstd_m = re.search(r"(\d+(?:\.\d+)?)\s*(串|米|对|套)", text)

    if dual_m:
        source_qty = float(dual_m.group(1))
        source_uom = dual_m.group(2)
        qty = float(dual_m.group(3))
        warnings.append(f"已识别双单位 {source_qty:g}{source_uom} -> {qty:g}件，请确认换算口径。")
    elif raw_nonstd_m:
        source_qty = float(raw_nonstd_m.group(1))
        source_uom = raw_nonstd_m.group(2)
        qty = None  # 强制置空，触发人工确认换算系数，绝不静默当 1000 条/件入账
        warnings.append(f"检测到非标准单位【{source_qty:g}{source_uom}】且缺少标准件换算，已阻断自动入账。")
    else:
        qty_m = re.search(r"(?:数量|合格|发出|收回|电镀回|已回|发|回)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:件|pcs|个|条)?", text, re.IGNORECASE)
        if not qty_m:
            qty_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:件|pcs|个|条)", text, re.IGNORECASE)
        qty = float(qty_m.group(1)) if qty_m else None

    price_m = re.search(r"单价\s*[:：]?\s*(\d+(?:\.\d+)?)", text)
    defect_m = re.search(r"(?:不良|脱电|返电)\s*[:：]?\s*(\d+(?:\.\d+)?)", text)
    all_defect = bool(re.search(r"(\d+(?:\.\d+)?)\s*[（(]\s*不良\s*[）)]", text))
    defect_qty = float(defect_m.group(1)) if defect_m else (qty if (all_defect and qty) else 0.0)
    if all_defect and qty:
        warnings.append(f"检测到整批 {qty:g} 件标记为【不良】，建议联动触发一楼子件补单。")

    supplier_val = sup_m.group(1) if sup_m else None
    text_for_process = text.replace(supplier_val, " ") if supplier_val else text
    process_raw = None
    for kw in ("电镀", "电抛", "磨光/抛光", "打磨", "抛光", "CNC", "烧焊", "激光", "蚀刻", "喷砂", "喷油"):
        if kw.lower() in text_for_process.lower():
            process_raw = kw
            break

    return {
        "sales_order": po_m.group(1) if po_m else None,
        "is_batch_pool": is_batch_pool,
        "parent_item": item_m.group(1) if item_m else None,
        "component_item": item_m.group(1) if item_m else None,
        "supplier": supplier_val,
        "process_type": normalize_process_type(process_raw),
        "direction": direction,
        "source_uom": source_uom,
        "source_qty": source_qty,
        "qty": qty,
        "unit_price": float(price_m.group(1)) if price_m else 0.0,
        "defect_qty": defect_qty,
        "defect_disposition": "退电镀厂脱电" if defect_qty > 0 else None,
        "missing_fields": [],
        "warnings": warnings,
        "parser_mode": "offline_rule_fallback",
    }


def _apply_clarification_gate(parsed: dict[str, Any]) -> dict[str, Any]:
    parsed["process_type"] = normalize_process_type(parsed.get("process_type"))
    required_keys = ["component_item", "supplier", "direction", "qty"]
    if not parsed.get("is_batch_pool"):
        required_keys.insert(0, "sales_order")
    missing = list(set(parsed.get("missing_fields") or []))
    for k in required_keys:
        if parsed.get(k) in (None, "", 0):
            if k not in missing:
                missing.append(k)
    parsed["missing_fields"] = sorted(missing)
    parsed["needs_clarification"] = len(missing) > 0
    return parsed


async def parse_delivery_note_with_vision(
    image_url_or_data_uri: str,
    voice_or_text_note: str = "",
) -> dict[str, Any]:
    """调用多模态视觉模型解析外协送货单；未配 LLM_API_KEY 且有文字说明时自动走离线防幻觉兜底。"""
    if not settings.llm_api_key:
        if voice_or_text_note.strip():
            return _apply_clarification_gate(parse_note_offline(voice_or_text_note))
        raise RuntimeError("LLM_API_KEY 未配置，请在 .env 中填写多模态模型密钥或提供文字说明。")

    user_content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": f"补充说明（语音/文字）：{voice_or_text_note or '无'}\n请严格按 JSON 格式提取送货单信息。",
        }
    ]
    if image_url_or_data_uri:
        user_content.append({"type": "image_url", "image_url": {"url": image_url_or_data_uri}})

    payload = {
        "model": settings.llm_model_vision,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": DELIVERY_NOTE_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    }

    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    url = f"{settings.llm_api_base.rstrip('/')}/chat/completions"

    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]

    parsed = json.loads(content)
    parsed["parser_mode"] = "vision_llm"
    return _apply_clarification_gate(parsed)
