from __future__ import annotations

import json
from typing import Any
import httpx
from pydantic import BaseModel, Field
from .config import settings

DELIVERY_NOTE_SYSTEM_PROMPT = """你是东莞市德亨五金制品有限公司的外协送货单解析专家。
请从用户上传的外协送货单照片和补充说明中，严格提取以下 JSON 字段：
{
  "sales_order": "PO号，如 P09055 或 PO125301，找不到填 null",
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


class OCRParseRequest(BaseModel):
    idempotency_key: str
    wecom_user_id: str
    image_url_or_data_uri: str = Field(..., description="外协送货单图片 URL 或 data:image/jpeg;base64,...")
    voice_or_text_note: str = Field("", description="外协员语音转文字或补充文字说明")
    auto_send_wecom_card: bool = False


async def parse_delivery_note_with_vision(
    image_url_or_data_uri: str,
    voice_or_text_note: str = "",
) -> dict[str, Any]:
    """调用兼容 OpenAI 协议的多模态视觉模型，将手写/打印外协送货单解析为结构化 JSON。"""
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY 未配置，请在 .env 中填写多模态模型密钥。")

    user_content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": f"补充说明（语音/文字）：{voice_or_text_note or '无'}\n请严格按 JSON 格式提取送货单信息。",
        },
        {
            "type": "image_url",
            "image_url": {"url": image_url_or_data_uri},
        },
    ]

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

    # 强制门禁校验：关键字段缺失时阻断自动建草稿，要求人工补充（对应 TEST-02/TEST-03）
    required_keys = ["sales_order", "component_item", "supplier", "direction", "qty"]
    missing = list(set(parsed.get("missing_fields") or []))
    for k in required_keys:
        if parsed.get(k) in (None, "", 0):
            if k not in missing:
                missing.append(k)

    parsed["missing_fields"] = missing
    parsed["needs_clarification"] = len(missing) > 0
    return parsed
