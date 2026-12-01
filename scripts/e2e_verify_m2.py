#!/usr/bin/env python3
"""
Milestone 2 真库全链路验真脚本（在 ERPNext 容器内执行，直接校验 MariaDB 真实落库与门禁拦截）：
1. M2-1: Quick Subcontract Flow 提交 + 取消冲红联动 Stock Entry
2. M2-2: Rework Strip Record 自动扣款公式 + 内部责任归零 + 不良率 >5% 写入供应商 Comment 预警
3. M2-3: Surface Spec 实体色板必填强校验 + H03 仅外观确认拦截 SO + Mold Registry C-13 独占归属校验
4. M2-4: Deheng Weekly Production Plan 返回 unreturned_subcontract_qty & defect_qty
5. M2-5: 4 张经营 Number Card 与「德亨AI驾驶舱」Workspace 完整挂接
"""

import uuid
import frappe
from frappe.utils import flt, today


def run():
    suffix = uuid.uuid4().hex[:6].upper()
    so = frappe.get_all("Sales Order", filters={"docstatus": 1}, fields=["name", "company", "customer"], limit=1)[0]
    so_doc = frappe.get_doc("Sales Order", so.name)
    item_code = so_doc.items[0].item_code
    supplier = "万景通电镀加工"

    print("==> [1/5] M2-1 外协流转提交与取消冲红闭环")
    qsf = frappe.get_doc(
        {
            "doctype": "Quick Subcontract Flow",
            "company": so.company,
            "sales_order": so.name,
            "parent_item": item_code,
            "component_item": item_code,
            "supplier": supplier,
            "process_type": "电镀",
            "direction": "发出",
            "flow_date": today(),
            "qty": 100,
            "unit_price": 2.5,
            "source_channel": "网页手工",
        }
    )
    qsf.insert(ignore_permissions=True)
    qsf.submit()
    assert flt(qsf.amount) == 250.0, qsf.amount
    linked_se = qsf.linked_stock_entry
    assert linked_se, "应自动生成关联 Stock Entry"
    qsf.cancel()
    if frappe.db.exists("Stock Entry", linked_se):
        assert frappe.db.get_value("Stock Entry", linked_se, "docstatus") == 2, "取消后关联 SE 应为已取消"
    print(f"    OK: {qsf.name} 提交(amount=250)并取消冲红成功，关联 SE={linked_se} 已同步清理/冲红")

    print("==> [2/5] M2-2 不良脱电自动扣款公式 + 内部责任归零 + >5% 不良率预警")
    qsf2 = frappe.get_doc(
        {
            "doctype": "Quick Subcontract Flow",
            "company": so.company,
            "sales_order": so.name,
            "parent_item": item_code,
            "component_item": item_code,
            "supplier": supplier,
            "process_type": "电镀",
            "direction": "收回",
            "flow_date": today(),
            "qty": 50,
            "unit_price": 3.0,
            "source_channel": "网页手工",
        }
    )
    qsf2.insert(ignore_permissions=True)
    qsf2.submit()

    rsr_vendor = frappe.get_doc(
        {
            "doctype": "Rework Strip Record",
            "flow_ref": qsf2.name,
            "sales_order": so.name,
            "parent_item": item_code,
            "component_item": item_code,
            "supplier": supplier,
            "record_date": today(),
            "defect_qty": 10,
            "defect_type": "电镀不良/起泡",
            "disposition": "退电镀厂脱电",
            "liable_party": "外协厂责任",
        }
    )
    rsr_vendor.insert(ignore_permissions=True)
    rsr_vendor.submit()
    assert flt(rsr_vendor.deduction_amount) == 30.0, f"应自动按 3.0*10 算出 30.0，实际={rsr_vendor.deduction_amount}"

    rsr_internal = frappe.get_doc(
        {
            "doctype": "Rework Strip Record",
            "flow_ref": qsf2.name,
            "sales_order": so.name,
            "parent_item": item_code,
            "component_item": item_code,
            "supplier": supplier,
            "record_date": today(),
            "defect_qty": 2,
            "defect_type": "打磨划伤",
            "disposition": "车间内部返工",
            "liable_party": "德亨内部责任",
            "deduction_amount": 999.0,
        }
    )
    rsr_internal.insert(ignore_permissions=True)
    assert flt(rsr_internal.deduction_amount) == 0.0, "德亨内部责任必须强制扣款归零"

    sup_rate = flt(frappe.db.get_value("Supplier", supplier, "custom_defect_rate_30d"))
    alert_cnt = frappe.db.count(
        "Comment",
        {"reference_doctype": "Supplier", "reference_name": supplier, "content": ["like", "%P02 品质预警%"]},
    )
    assert sup_rate > 5.0 and alert_cnt >= 1, f"rate={sup_rate}, alert_cnt={alert_cnt}"
    print(f"    OK: 外协扣款自动核算=30.0 | 内部责任强制归零 | 30天不良率={sup_rate}% | 供应商预警评论={alert_cnt}条")

    print("==> [3/5] M2-3 色板 H03 封样强门禁 + 模具 C-13 权属与寿命校验")
    # 3a. 全范围量产封样缺实体色板号 -> 必拦截
    blocked_swatch = False
    try:
        frappe.get_doc(
            {
                "doctype": "Surface Spec",
                "color_code": f"SPEC-NO-SWATCH-{suffix}",
                "finish_desc": "真空电镀浅金",
                "approval_scope": "全范围量产封样",
            }
        ).insert(ignore_permissions=True)
    except frappe.ValidationError:
        blocked_swatch = True
    assert blocked_swatch, "全范围量产封样缺实体色板编号未被拦截"

    # 3b. 仅外观确认色板 -> 拦截 Sales Order 提交
    spec_visual = frappe.get_doc(
        {
            "doctype": "Surface Spec",
            "color_code": f"SPEC-VIS-{suffix}",
            "finish_desc": "浅金(仅外观确认)",
            "approval_scope": "仅外观确认",
        }
    ).insert(ignore_permissions=True)

    so_test = frappe.get_doc(
        {
            "doctype": "Sales Order",
            "company": so.company,
            "customer": so.customer,
            "transaction_date": today(),
            "delivery_date": today(),
            "items": [
                {
                    "item_code": item_code,
                    "qty": 10,
                    "rate": 25.0,
                    "delivery_date": today(),
                    "custom_surface_spec": spec_visual.name,
                }
            ],
        }
    ).insert(ignore_permissions=True)
    blocked_h03 = False
    try:
        so_test.submit()
    except frappe.ValidationError:
        blocked_h03 = True
    assert blocked_h03, "H03 门禁未拦截仅外观确认色板的量产订单提交"
    frappe.delete_doc("Sales Order", so_test.name, ignore_permissions=True)

    # 3c. 独占模具未绑客户 -> 必拦截；绑客户且模次达 90% -> 成功保存
    blocked_mold = False
    try:
        frappe.get_doc(
            {
                "doctype": "Mold Registry",
                "mold_no": f"MOLD-BAD-{suffix}",
                "item_code": item_code,
                "ownership": "客户所有(独占)",
            }
        ).insert(ignore_permissions=True)
    except frappe.ValidationError:
        blocked_mold = True
    assert blocked_mold, "C-13 独占模具未绑客户未被拦截"

    mold_ok = frappe.get_doc(
        {
            "doctype": "Mold Registry",
            "mold_no": f"MOLD-OK-{suffix}",
            "item_code": item_code,
            "customer": so.customer,
            "ownership": "客户所有(独占)",
            "max_shots": 100000,
            "used_shots": 90000,
            "status": "量产在用",
        }
    ).insert(ignore_permissions=True)
    assert mold_ok.name == f"MOLD-OK-{suffix}"
    print(f"    OK: 实体色板强拦截=PASS | H03 拦截量产SO=PASS | C-13 独占模具校验=PASS | 寿命模具={mold_ok.name}")

    print("==> [4/5] M2-4 升级版《德亨生产周计划》看板列与聚合验证")
    from deheng_ai_erp.deheng_ai_erp.report.deheng_weekly_production_plan.deheng_weekly_production_plan import execute

    cols, rows = execute({})
    col_names = {c["fieldname"] for c in cols}
    assert "unreturned_subcontract_qty" in col_names and "defect_qty" in col_names, col_names
    assert len(rows) >= 1 and "unreturned_subcontract_qty" in rows[0] and "defect_qty" in rows[0]
    print(f"    OK: 看板共 {len(cols)} 列、{len(rows)} 行，首行在途未回={rows[0]['unreturned_subcontract_qty']}、不良={rows[0]['defect_qty']}")

    print("==> [5/5] M2-5 Apple HIG 经营数字卡片与「德亨AI驾驶舱」校验")
    cards = ["在制未完结订单", "累计外协流转单", "不良脱电返电单", "AI待企微确认单"]
    for c in cards:
        assert frappe.db.exists("Number Card", c), f"缺少 Number Card: {c}"
    ws = frappe.get_doc("Workspace", "德亨AI驾驶舱")
    assert len(ws.number_cards) == 4, f"Workspace number_cards={len(ws.number_cards)}"
    print(f"    OK: 4 张 Number Card 已全部挂接至 Workspace「{ws.name}」")

    frappe.db.commit()
    print("\nALL_E2E_M2_CHECKS_PASSED")
