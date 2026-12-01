from __future__ import annotations

from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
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
from .wecom_handler import push_daily_overdue_briefing, send_wecom_approval_card
from .vision_ocr import OCRParseRequest, parse_delivery_note_with_vision

app = FastAPI(title="Deheng ERPNext AI Native Gateway & MCP Server", version="0.1.0")


class ApprovalActionPayload(BaseModel):
    audit_log_name: str
    approver_wecom_id: str
    action: str  # "APPROVE" or "REJECT"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "deheng-ai-gateway"}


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


@app.post("/cron/daily-briefing")
async def api_trigger_daily_briefing():
    wip = await query_order_wip_status(only_overdue=True)
    result = await push_daily_overdue_briefing(wip["rows"])
    return {"overdue_count": wip["count"], "wecom_response": result}
