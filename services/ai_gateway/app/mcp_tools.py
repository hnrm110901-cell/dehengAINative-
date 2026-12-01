from __future__ import annotations

import calendar
import json
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field
from .erpnext_client import erp_client


class SubcontractDraftInput(BaseModel):
    idempotency_key: str = Field(..., description="唯一防重键（例如 wecom_msg_id）")
    wecom_user_id: str
    company: str = "东莞市德亨五金制品有限公司"
    sales_order: str
    parent_item: str
    component_item: str
    supplier: str
    process_type: Literal["电镀", "电抛", "磨光/抛光", "CNC", "烧焊", "激光/蚀刻", "喷砂/喷油", "其他"]
    direction: Literal["发出", "收回"]
    qty: float = Field(..., gt=0)
    unit_price: float = 0.0
    defect_qty: float = Field(0.0, ge=0)
    defect_disposition: str = "退电镀厂脱电"
    delivery_note_photo: Optional[str] = None


class VendorStatementRow(BaseModel):
    sales_order: str
    component_item: str
    billed_qty: float
    billed_unit_price: float
    billed_amount: float


class ReconcileStatementInput(BaseModel):
    supplier: str
    billing_month: str = Field(..., description="格式 YYYY-MM")
    vendor_rows: list[VendorStatementRow]


async def query_order_wip_status(
    po_no: str | None = None,
    customer_code: str | None = None,
    only_overdue: bool = False,
) -> dict[str, Any]:
    """[L0 只读] 查询《德亨生产周计划》实时在制、子件外协与超期预警。"""
    report = await erp_client.run_report("Deheng Weekly Production Plan", {})
    rows = report.get("result", [])
    filtered = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        if po_no and r.get("po_no") != po_no:
            continue
        if customer_code and r.get("customer_code") != customer_code:
            continue
        if only_overdue and r.get("is_overdue") != "超期预警":
            continue
        filtered.append(r)
    return {"auth_level": "L0", "count": len(filtered), "rows": filtered}


async def query_historical_cost_for_quote(
    requesting_customer_code: str,
    item_keyword: str,
) -> dict[str, Any]:
    """[L0 只读 + 强客户保密隔离] 仅检索本客户或公模历史单据，绝不跨客户泄露独占款。"""
    allowed_customers = await erp_client.get_list(
        "Customer",
        fields=["name", "custom_customer_code", "custom_ip_isolation"],
        filters=[
            ["Customer", "custom_customer_code", "=", requesting_customer_code],
        ],
        limit=10,
    )
    public_customers = await erp_client.get_list(
        "Customer",
        fields=["name", "custom_customer_code", "custom_ip_isolation"],
        filters=[["Customer", "custom_ip_isolation", "=", "公模可复用"]],
        limit=50,
    )
    allowed_names = list({c["name"] for c in (allowed_customers + public_customers)})
    if not allowed_names:
        return {
            "auth_level": "L0",
            "isolation_enforced": True,
            "matches": [],
            "warning": "无匹配的授权客户或公模范围，已拒绝越权检索。",
        }

    orders = await erp_client.get_list(
        "Sales Order",
        fields=["name", "customer", "transaction_date", "currency", "grand_total"],
        filters=[
            ["Sales Order", "customer", "in", allowed_names],
            ["Sales Order", "docstatus", "=", 1],
        ],
        limit=20,
        order_by="transaction_date desc",
    )
    return {
        "auth_level": "L0",
        "isolation_enforced": True,
        "allowed_scope": allowed_names,
        "item_keyword": item_keyword,
        "historical_orders": orders,
    }


async def draft_subcontract_flow(payload: SubcontractDraftInput) -> dict[str, Any]:
    """[L2 审批写回 - 阶段1] 写入 AI Task Audit Log 待企微人工确认，绝不静默入账。"""
    existing = await erp_client.get_list(
        "AI Task Audit Log",
        fields=["name", "approval_status", "target_docname"],
        filters=[["AI Task Audit Log", "idempotency_key", "=", payload.idempotency_key]],
        limit=1,
    )
    if existing:
        return {"status": "duplicate_ignored", "audit_log": existing[0]}

    audit = await erp_client.create_doc(
        "AI Task Audit Log",
        {
            "idempotency_key": payload.idempotency_key,
            "agent_id": "AG-MFG",
            "auth_level": "L2",
            "wecom_user_id": payload.wecom_user_id,
            "approval_status": "待企微确认",
            "raw_input": f"{payload.supplier} {payload.process_type} {payload.direction} {payload.qty} (不良:{payload.defect_qty})",
            "proposed_json": payload.model_dump_json(),
            "target_doctype": "Quick Subcontract Flow",
        },
    )
    return {
        "status": "pending_wecom_approval",
        "audit_log_name": audit.get("name"),
        "proposed": payload.model_dump(),
    }


async def commit_approved_subcontract_flow(audit_log_name: str, approver_wecom_id: str) -> dict[str, Any]:
    """[L2 审批写回 - 阶段2] 收到企微人工点击'确认'后，幂等写入 ERPNext 并提交。"""
    logs = await erp_client.get_list(
        "AI Task Audit Log",
        fields=["name", "approval_status", "proposed_json", "target_docname"],
        filters=[["AI Task Audit Log", "name", "=", audit_log_name]],
        limit=1,
    )
    if not logs:
        return {"status": "error", "message": "未找到对应的审批日志"}
    log = logs[0]
    if log["approval_status"] == "已批准执行":
        return {"status": "already_committed", "target_docname": log.get("target_docname")}

    data = json.loads(log["proposed_json"])
    flow_doc = await erp_client.create_doc(
        "Quick Subcontract Flow",
        {
            "company": data["company"],
            "sales_order": data["sales_order"],
            "parent_item": data["parent_item"],
            "component_item": data["component_item"],
            "supplier": data["supplier"],
            "process_type": data["process_type"],
            "direction": data["direction"],
            "qty": data["qty"],
            "unit_price": data.get("unit_price", 0.0),
            "delivery_note_photo": data.get("delivery_note_photo"),
            "source_channel": "企微AI确认",
            "docstatus": 1,
        },
    )

    rework_doc_name = None
    if data.get("defect_qty", 0) > 0:
        rework_doc = await erp_client.create_doc(
            "Rework Strip Record",
            {
                "flow_ref": flow_doc.get("name"),
                "sales_order": data["sales_order"],
                "parent_item": data["parent_item"],
                "component_item": data["component_item"],
                "supplier": data["supplier"],
                "defect_qty": data["defect_qty"],
                "defect_type": "电镀不良/起泡",
                "disposition": data.get("defect_disposition", "退电镀厂脱电"),
                "liable_party": "外协厂责任",
                "docstatus": 1,
            },
        )
        rework_doc_name = rework_doc.get("name")

    await erp_client.update_doc(
        "AI Task Audit Log",
        audit_log_name,
        {
            "approval_status": "已批准执行",
            "approver_wecom_id": approver_wecom_id,
            "target_docname": flow_doc.get("name"),
        },
    )
    return {
        "status": "committed",
        "quick_subcontract_flow": flow_doc.get("name"),
        "rework_strip_record": rework_doc_name,
    }


async def reject_subcontract_flow(audit_log_name: str, approver_wecom_id: str) -> dict[str, Any]:
    """[L2 审批驳回] 收到企微人工点击'驳回'后，将审计日志状态更新为已驳回，绝不写业务单据。"""
    logs = await erp_client.get_list(
        "AI Task Audit Log",
        fields=["name", "approval_status"],
        filters=[["AI Task Audit Log", "name", "=", audit_log_name]],
        limit=1,
    )
    if not logs:
        return {"status": "error", "message": "未找到对应的审批日志"}
    if logs[0]["approval_status"] == "已批准执行":
        return {"status": "already_committed", "audit_log_name": audit_log_name}

    await erp_client.update_doc(
        "AI Task Audit Log",
        audit_log_name,
        {
            "approval_status": "已拒绝",
            "approver_wecom_id": approver_wecom_id,
        },
    )
    return {"status": "rejected", "audit_log_name": audit_log_name}


async def reconcile_vendor_statement(payload: ReconcileStatementInput) -> dict[str, Any]:
    """[L0 差异核对 - P03] 比对外协厂月结对账单 vs ERPNext 收回流水与脱电不良扣款。"""
    year_str, month_str = payload.billing_month.split("-")
    last_day = calendar.monthrange(int(year_str), int(month_str))[1]
    month_start = f"{payload.billing_month}-01"
    month_end = f"{payload.billing_month}-{last_day:02d}"

    erp_flows = await erp_client.get_list(
        "Quick Subcontract Flow",
        fields=["sales_order", "component_item", "qty", "unit_price", "amount"],
        filters=[
            ["Quick Subcontract Flow", "supplier", "=", payload.supplier],
            ["Quick Subcontract Flow", "direction", "=", "收回"],
            ["Quick Subcontract Flow", "docstatus", "=", 1],
            ["Quick Subcontract Flow", "flow_date", ">=", month_start],
            ["Quick Subcontract Flow", "flow_date", "<=", month_end],
        ],
        limit=500,
    )
    defects = await erp_client.get_list(
        "Rework Strip Record",
        fields=["sales_order", "component_item", "defect_qty", "disposition", "deduction_amount"],
        filters=[
            ["Rework Strip Record", "supplier", "=", payload.supplier],
            ["Rework Strip Record", "liable_party", "=", "外协厂责任"],
            ["Rework Strip Record", "docstatus", "=", 1],
            ["Rework Strip Record", "record_date", ">=", month_start],
            ["Rework Strip Record", "record_date", "<=", month_end],
        ],
        limit=500,
    )

    erp_qty_map: dict[tuple[str, str], float] = {}
    for f in erp_flows:
        key = (f["sales_order"], f["component_item"])
        erp_qty_map[key] = erp_qty_map.get(key, 0.0) + float(f["qty"])

    discrepancies = []
    for row in payload.vendor_rows:
        key = (row.sales_order, row.component_item)
        erp_qty = erp_qty_map.get(key, 0.0)
        if abs(row.billed_qty - erp_qty) > 0.01:
            discrepancies.append(
                {
                    "sales_order": row.sales_order,
                    "component_item": row.component_item,
                    "vendor_billed_qty": row.billed_qty,
                    "erp_received_qty": erp_qty,
                    "qty_diff": round(row.billed_qty - erp_qty, 2),
                }
            )

    total_deduction = sum(float(d.get("deduction_amount") or 0.0) for d in defects)
    return {
        "auth_level": "L0",
        "supplier": payload.supplier,
        "billing_month": payload.billing_month,
        "discrepancy_count": len(discrepancies),
        "discrepancies": discrepancies,
        "pending_defect_deduction_cny": round(total_deduction, 2),
        "defect_records": defects,
        "note": "仅输出核对底稿，付款与发票过账必须由财务人工复核批准（L3 禁区）。",
    }
