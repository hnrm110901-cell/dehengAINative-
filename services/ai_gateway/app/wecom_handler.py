from __future__ import annotations

from typing import Any
import httpx
from .config import settings


async def get_wecom_access_token() -> str:
    url = "https://qyapi.weixin.qq.com/cgi-bin/gettoken"
    params = {"corpid": settings.wecom_corp_id, "corpsecret": settings.wecom_agent_secret}
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        if data.get("errcode", 0) != 0:
            raise RuntimeError(f"WeCom token error: {data}")
        return data["access_token"]


async def send_wecom_approval_card(
    to_user: str,
    audit_log_name: str,
    summary_title: str,
    detail_lines: list[dict[str, str]],
) -> dict[str, Any]:
    """向企业微信发送 L2 交互式审批卡片（用户点击[确认]后触发幂等写回 ERPNext）。"""
    token = await get_wecom_access_token()
    url = f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={token}"
    payload = {
        "touser": to_user,
        "msgtype": "template_card",
        "agentid": int(settings.wecom_agent_id or 0),
        "template_card": {
            "card_type": "button_interaction",
            "main_title": {"title": summary_title, "desc": f"审计单号: {audit_log_name}"},
            "horizontal_content_list": detail_lines,
            "task_id": audit_log_name,
            "button_list": [
                {"text": "确认入账", "style": 1, "key": f"APPROVE::{audit_log_name}"},
                {"text": "作废草稿", "style": 3, "key": f"REJECT::{audit_log_name}"},
            ],
        },
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()


async def push_daily_overdue_briefing(
    overdue_rows: list[dict[str, Any]] | None = None,
    markdown_content: str | None = None,
) -> dict[str, Any]:
    """每天 08:30 向管理层企微群推送外协逾期与返电异常晨报。"""
    token = await get_wecom_access_token()
    url = f"https://qyapi.weixin.qq.com/cgi-bin/appchat/send?access_token={token}"
    if markdown_content:
        content = markdown_content
    elif not overdue_rows:
        content = "**【德亨 08:30 生产与外协晨报】**\n今日无超期未交订单。"
    else:
        lines = [f"**【德亨 08:30 生产与外协逾期预警】** 共 {len(overdue_rows)} 条超期："]
        for r in overdue_rows[:15]:
            lines.append(
                f"- PO `{r.get('po_no')}` | {r.get('item_code')} | 未出 {int(r.get('open_qty', 0))} | 交期 {r.get('promised_date')} | 状态：{r.get('stage')}"
            )
        content = "\n".join(lines)

    payload = {
        "chatid": settings.wecom_briefing_chat_id,
        "msgtype": "markdown",
        "markdown": {"content": content},
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()
