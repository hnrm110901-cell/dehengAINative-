from __future__ import annotations

from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from .briefing import build_daily_briefing_report
from .config import settings
from .mcp_tools import (
    ReconcileStatementInput,
    SubcontractDraftInput,
    commit_approved_subcontract_flow,
    draft_subcontract_flow,
    query_historical_cost_for_quote,
    query_order_wip_status,
    reconcile_vendor_statement,
    reject_subcontract_flow,
)
from .reconcile_parser import parse_vendor_statement_file
from .vision_ocr import OCRParseRequest, parse_delivery_note_with_vision
from .wecom_crypto import WXBizMsgCrypt, WeComCryptError
from .wecom_handler import push_daily_overdue_briefing, send_wecom_approval_card

app = FastAPI(title="Deheng ERPNext AI Native Gateway & MCP Server", version="0.3.0")


class ApprovalActionPayload(BaseModel):
    audit_log_name: str
    approver_wecom_id: str
    action: str  # "APPROVE" or "REJECT"


def _get_wecom_crypt() -> WXBizMsgCrypt:
    try:
        return WXBizMsgCrypt(
            token=settings.wecom_callback_token,
            encoding_aes_key=settings.wecom_encoding_aes_key,
            receive_id=settings.wecom_corp_id,
        )
    except WeComCryptError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "deheng-ai-gateway", "version": "0.3.0"}


@app.get("/wecom/callback", response_class=PlainTextResponse)
async def api_wecom_verify_url(
    msg_signature: str = Query(...),
    timestamp: str = Query(...),
    nonce: str = Query(...),
    echostr: str = Query(...),
):
    """企业微信后台配置回调 URL 时的 GET 验签与解密回显。"""
    crypt = _get_wecom_crypt()
    try:
        return crypt.verify_url(msg_signature, timestamp, nonce, echostr)
    except WeComCryptError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.post("/wecom/callback")
async def api_wecom_xml_callback(
    request: Request,
    msg_signature: str = Query(...),
    timestamp: str = Query(...),
    nonce: str = Query(...),
):
    """企业微信加密 XML 事件回调：处理模板卡片按钮（确认入账 / 作废草稿）并幂等驱动 ERPNext。"""
    crypt = _get_wecom_crypt()
    body = (await request.body()).decode("utf-8")
    try:
        event = crypt.decrypt_xml_message(body, msg_signature, timestamp, nonce)
    except WeComCryptError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    event_type = event.get("Event", "")
    event_key = event.get("EventKey", "")
    from_user = event.get("FromUserName", "wecom_unknown")

    if event_type == "template_card_event" and "::" in event_key:
        action, audit_log_name = event_key.split("::", 1)
        if action == "APPROVE":
            result = await commit_approved_subcontract_flow(audit_log_name, from_user)
            return {"handled": True, "event": event_type, "result": result}
        if action == "REJECT":
            result = await reject_subcontract_flow(audit_log_name, from_user)
            return {"handled": True, "event": event_type, "result": result}

    return {"handled": False, "msg_type": event.get("MsgType"), "event": event_type}


@app.get("/mcp/wip")
async def api_query_wip(
    po_no: Optional[str] = None,
    customer_code: Optional[str] = None,
    only_overdue: bool = False,
):
    return await query_order_wip_status(po_no=po_no, customer_code=customer_code, only_overdue=only_overdue)


@app.get("/mcp/quote-history")
async def api_quote_history(customer_code: str, item_keyword: str):
    return await query_historical_cost_for_quote(
        requesting_customer_code=customer_code, item_keyword=item_keyword
    )


@app.post("/mcp/subcontract/draft")
async def api_draft_subcontract(payload: SubcontractDraftInput, send_card: bool = False):
    res = await draft_subcontract_flow(payload)
    if send_card and res.get("status") == "pending_wecom_approval":
        await send_wecom_approval_card(
            to_user=payload.wecom_user_id,
            audit_log_name=res["audit_log_name"],
            summary_title=f"外协{payload.direction}确认：{payload.supplier}",
            detail_lines=[
                {"keyname": "订单PO", "value": payload.sales_order},
                {"keyname": "子件", "value": f"{payload.component_item} ({payload.process_type})"},
                {"keyname": "数量", "value": f"合格 {payload.qty} / 不良 {payload.defect_qty}"},
            ],
        )
    return res


@app.post("/wecom/approval-callback")
async def api_wecom_approval_callback(payload: ApprovalActionPayload):
    if payload.action == "APPROVE":
        return await commit_approved_subcontract_flow(
            audit_log_name=payload.audit_log_name, approver_wecom_id=payload.approver_wecom_id
        )
    if payload.action == "REJECT":
        return await reject_subcontract_flow(
            audit_log_name=payload.audit_log_name, approver_wecom_id=payload.approver_wecom_id
        )
    raise HTTPException(status_code=400, detail="Unsupported action")


@app.post("/mcp/reconcile/vendor")
async def api_reconcile_vendor(payload: ReconcileStatementInput):
    return await reconcile_vendor_statement(payload)


@app.post("/mcp/reconcile/vendor-file")
async def api_reconcile_vendor_file(
    supplier: str = Form(...),
    billing_month: str = Form(...),
    file: UploadFile = File(...),
):
    """P03 文件版月结对账：上传外协厂 .xlsx / .csv / HTML伪装.xls 对账单，自动核对差异与脱电扣款。"""
    raw = await file.read()
    parsed = parse_vendor_statement_file(raw, filename=file.filename or "")
    if not parsed["rows"]:
        return {
            "status": "parse_failed",
            "detected_format": parsed["detected_format"],
            "warnings": parsed["warnings"],
            "skipped_rows": parsed["skipped_rows"],
        }
    reconcile_res = await reconcile_vendor_statement(
        ReconcileStatementInput(
            supplier=supplier,
            billing_month=billing_month,
            vendor_rows=parsed["rows"],
        )
    )
    return {
        "status": "ok",
        "parse_meta": {
            "detected_format": parsed["detected_format"],
            "header_row_index": parsed.get("header_row_index"),
            "parsed_row_count": len(parsed["rows"]),
            "skipped_row_count": len(parsed["skipped_rows"]),
        },
        "reconcile": reconcile_res,
    }


@app.post("/mcp/subcontract/parse-photo")
async def api_parse_delivery_note_photo(req: OCRParseRequest):
    """拍照/语音解析外协送货单 -> 若缺项则返回澄清提醒，齐全则建 L2 审批草稿并可选推企微卡片。"""
    parsed = await parse_delivery_note_with_vision(
        image_url_or_data_uri=req.image_url_or_data_uri,
        voice_or_text_note=req.voice_or_text_note,
    )
    if parsed["needs_clarification"]:
        return {
            "status": "needs_clarification",
            "missing_fields": parsed["missing_fields"],
            "warnings": parsed.get("warnings", []),
            "parsed": parsed,
        }

    draft_input = SubcontractDraftInput(
        idempotency_key=req.idempotency_key,
        wecom_user_id=req.wecom_user_id,
        sales_order=parsed["sales_order"],
        parent_item=parsed.get("parent_item") or parsed["component_item"],
        component_item=parsed["component_item"],
        supplier=parsed["supplier"],
        process_type=parsed.get("process_type") or "其他",
        direction=parsed["direction"],
        qty=float(parsed["qty"]),
        unit_price=float(parsed.get("unit_price") or 0.0),
        defect_qty=float(parsed.get("defect_qty") or 0.0),
        defect_disposition=parsed.get("defect_disposition") or "退电镀厂脱电",
        delivery_note_photo=req.image_url_or_data_uri if req.image_url_or_data_uri.startswith("http") else None,
    )
    return await api_draft_subcontract(draft_input, send_card=req.auto_send_wecom_card)


@app.get("/cron/daily-briefing/preview")
async def api_preview_daily_briefing(stale_days: int = 3):
    """预览每日 08:30 三维管理早报（超期订单 + 滞留外协 + 不良率 Top3），无需企微密钥。"""
    return await build_daily_briefing_report(stale_days=stale_days)


@app.post("/cron/daily-briefing")
async def api_trigger_daily_briefing(stale_days: int = 3):
    report = await build_daily_briefing_report(stale_days=stale_days)
    result = await push_daily_overdue_briefing(markdown_content=report["markdown"])
    return {
        "overdue_count": report["overdue_count"],
        "stale_subcontract_count": report["stale_subcontract_count"],
        "wecom_response": result,
    }
