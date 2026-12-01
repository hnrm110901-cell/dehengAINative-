#!/usr/bin/env python3
"""
Milestone 1 端到端真库联调验真脚本：
通过 services/ai_gateway 真实连接本机 ERPNext v15 (http://localhost:18080)，验证：
1. L0 只读：查询《德亨生产周计划》Script Report
2. C-13 保密隔离：按客户编码查询历史报价，禁止跨独占客户泄露
3. L2 审批写回 + 幂等防重：建 AI Task Audit Log -> 重复拦截 -> 企微确认写入 Quick Subcontract Flow & Rework Strip Record
4. L2 审批驳回：企微驳回 -> AI Task Audit Log 状态更新为已驳回
5. P03 月结对账：自动核对收回流水与脱电不良扣款差异
"""

import asyncio
import datetime
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "ai_gateway"))

# 自动加载根目录 .env
env_file = ROOT / ".env"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

from app.erpnext_client import erp_client
from app.main import (
    ApprovalActionPayload,
    api_draft_subcontract,
    api_quote_history,
    api_query_wip,
    api_reconcile_vendor,
    api_wecom_approval_callback,
    health,
)
from app.mcp_tools import ReconcileStatementInput, SubcontractDraftInput, VendorStatementRow


async def run_all() -> None:
    print("==> [1/6] Health Check")
    h = await health()
    assert h["status"] == "ok", h
    print("    OK:", h)

    print("==> [2/6] L0 只读：查询真库《德亨生产周计划》")
    wip = await api_query_wip()
    assert wip["auth_level"] == "L0" and wip["count"] >= 1, wip
    first_row = wip["rows"][0]
    so_name = first_row["po_no"]
    parent_item = first_row["item_code"]
    print(f"    OK: 返回 {wip['count']} 条在制行，首条 PO={so_name}, 产品={parent_item}")

    print("==> [3/6] C-13 保密隔离：授权客户 vs 未授权客户")
    q_ok = await api_quote_history(customer_code="CUST-01", item_keyword="扣")
    assert q_ok["isolation_enforced"] is True and len(q_ok["allowed_scope"]) >= 1, q_ok
    q_blocked = await api_quote_history(customer_code="NON-EXIST-999", item_keyword="扣")
    assert q_blocked["isolation_enforced"] is True, q_blocked
    # 未授权客户只可能看到公模可复用，绝不含独占客户
    print(f"    OK: CUST-01 授权范围={q_ok['allowed_scope']} | 越权范围={q_blocked['allowed_scope']}")

    print("==> [4/6] L2 审批写回 + 幂等防重：外协收回 + 脱电不良")
    suppliers = await erp_client.get_list("Supplier", fields=["name"], limit=1)
    supplier = suppliers[0]["name"]
    idem_approve = f"e2e-approve-{uuid.uuid4().hex[:10]}"
    draft_payload = SubcontractDraftInput(
        idempotency_key=idem_approve,
        wecom_user_id="zhang_san_3f",
        sales_order=so_name,
        parent_item=parent_item,
        component_item=parent_item,
        supplier=supplier,
        process_type="电镀",
        direction="收回",
        qty=200,
        unit_price=1.5,
        defect_qty=12,
        defect_disposition="退电镀厂脱电",
    )
    d1 = await api_draft_subcontract(draft_payload, send_card=False)
    assert d1["status"] == "pending_wecom_approval", d1
    audit_name = d1["audit_log_name"]

    # 幂等重复提交校验
    d_dup = await api_draft_subcontract(draft_payload, send_card=False)
    assert d_dup["status"] == "duplicate_ignored", d_dup

    # 模拟企微审批通过
    committed = await api_wecom_approval_callback(
        ApprovalActionPayload(
            audit_log_name=audit_name,
            approver_wecom_id="liu_xueyong",
            action="APPROVE",
        )
    )
    assert committed["status"] == "committed", committed
    assert committed["quick_subcontract_flow"], committed
    assert committed["rework_strip_record"], committed
    print(
        f"    OK: 审计单={audit_name} -> 外协单={committed['quick_subcontract_flow']} | 脱电单={committed['rework_strip_record']}"
    )

    print("==> [5/6] L2 审批驳回闭环")
    idem_reject = f"e2e-reject-{uuid.uuid4().hex[:10]}"
    draft_reject = SubcontractDraftInput(
        idempotency_key=idem_reject,
        wecom_user_id="li_si_1f",
        sales_order=so_name,
        parent_item=parent_item,
        component_item=parent_item,
        supplier=supplier,
        process_type="磨光/抛光",
        direction="发出",
        qty=50,
    )
    d2 = await api_draft_subcontract(draft_reject, send_card=False)
    rej = await api_wecom_approval_callback(
        ApprovalActionPayload(
            audit_log_name=d2["audit_log_name"],
            approver_wecom_id="liu_xueyong",
            action="REJECT",
        )
    )
    assert rej["status"] == "rejected", rej
    print(f"    OK: 驳回审计单={d2['audit_log_name']} 状态已更新为已驳回")

    print("==> [6/6] P03 外协厂月结对账差异核对")
    month_str = datetime.date.today().strftime("%Y-%m")
    rec = await api_reconcile_vendor(
        ReconcileStatementInput(
            supplier=supplier,
            billing_month=month_str,
            vendor_rows=[
                VendorStatementRow(
                    sales_order=so_name,
                    component_item=parent_item,
                    billed_qty=999,  # 故意虚报数量验证差异拦截
                    billed_unit_price=1.5,
                    billed_amount=1498.5,
                )
            ],
        )
    )
    assert rec["discrepancy_count"] >= 1, rec
    print(
        f"    OK: 供应商={supplier} | 检出差异行={rec['discrepancy_count']} | 差异详情={rec['discrepancies'][0]}"
    )

    print("\nALL_E2E_M1_CHECKS_PASSED")


if __name__ == "__main__":
    asyncio.run(run_all())
