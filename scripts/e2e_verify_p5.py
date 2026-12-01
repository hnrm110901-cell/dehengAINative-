#!/usr/bin/env python3
"""
Phase 5 业财税纵深内核真库全量验收脚本：
1. 合批毛胚发外（允许跨 PO 共享毛胚）vs 非合批缺 PO 强拦截
2. 串/米双单位防错拦截 + 20串×210=4200件 正常提交与委外收回自动暂估标记
3. Surface Spec 磨光胚待确认前置门禁拦截
4. 原生 Accounting Dimension (Sales Order / PO) 生效验证
5. 两张业财纵深穿透报表（单笔 PO 真实毛利穿透表 + 外协虚仓在途库存金额表）真库实算验证
"""

import uuid
import frappe
from frappe.utils import flt, today


def run():
    suffix = uuid.uuid4().hex[:6].upper()
    so = frappe.get_all("Sales Order", filters={"docstatus": 1}, fields=["name", "company"], limit=1)[0]
    so_doc = frappe.get_doc("Sales Order", so.name)
    item_code = so_doc.items[0].item_code
    supplier = "万景通电镀加工"

    print("==> [1/5] 合批毛胚发外 vs 非合批缺 PO 拦截")
    blocked_no_po = False
    try:
        frappe.get_doc(
            {
                "doctype": "Quick Subcontract Flow",
                "company": so.company,
                "is_batch_pool": 0,
                "parent_item": item_code,
                "component_item": item_code,
                "supplier": supplier,
                "process_type": "电镀",
                "direction": "发出",
                "flow_date": today(),
                "qty": 100,
            }
        ).insert(ignore_permissions=True)
    except frappe.ValidationError:
        blocked_no_po = True
    assert blocked_no_po, "非合批且无 PO 必须拦截"

    batch_doc = frappe.get_doc(
        {
            "doctype": "Quick Subcontract Flow",
            "company": so.company,
            "is_batch_pool": 1,
            "parent_item": item_code,
            "component_item": item_code,
            "supplier": supplier,
            "process_type": "电镀",
            "direction": "发出",
            "flow_date": today(),
            "qty": 500,
            "unit_price": 1.2,
            "source_channel": "网页手工",
        }
    ).insert(ignore_permissions=True)
    batch_doc.submit()
    assert batch_doc.accrual_status == "无需暂估"
    print(f"    OK: 缺PO强拦截=PASS | 合批毛胚单={batch_doc.name} 提交成功(500件)")

    print("==> [2/5] 串/米双单位防错拦截 + 20串×210=4200件收回自动暂估")
    blocked_meter = False
    try:
        frappe.get_doc(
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
                "source_uom": "米",
                "source_qty": 1000,
                "conversion_factor": 1,
                "qty": 1000,
            }
        ).insert(ignore_permissions=True)
    except frappe.ValidationError:
        blocked_meter = True
    assert blocked_meter, "1000米按1:1入账必须被双单位防错拦截"

    dual_doc = frappe.get_doc(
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
            "source_uom": "串",
            "source_qty": 20,
            "conversion_factor": 210,
            "qty": 4200,
            "unit_price": 0.5,
            "source_channel": "网页手工",
        }
    ).insert(ignore_permissions=True)
    dual_doc.submit()
    assert flt(dual_doc.amount) == 2100.0
    assert dual_doc.accrual_status == "已按收回暂估"
    print(f"    OK: 1000米防呆拦截=PASS | 20串->4200件收回单={dual_doc.name} | 暂估状态={dual_doc.accrual_status}")

    print("==> [3/5] Surface Spec 磨光胚待确认前置门禁拦截")
    blocked_polish = False
    try:
        frappe.get_doc(
            {
                "doctype": "Surface Spec",
                "color_code": f"OEZ-{suffix}",
                "finish_desc": "OEZ铂金色",
                "customer_color_alias": "F9038=F1613",
                "physical_swatch_no": f"SW-{suffix}",
                "pre_polish_status": "磨光胚待确认",
                "approval_scope": "全范围量产封样",
            }
        ).insert(ignore_permissions=True)
    except frappe.ValidationError:
        blocked_polish = True
    assert blocked_polish, "磨光胚待确认不可直接升级全范围量产封样"
    print("    OK: 磨光胚待确认前置门禁拦截=PASS")

    print("==> [4/5] 原生 Accounting Dimension (Sales Order / PO) 生效验证")
    dim = frappe.db.get_value("Accounting Dimension", {"document_type": "Sales Order"}, ["name", "label", "disabled"], as_dict=True)
    assert dim and not dim.disabled, f"Accounting Dimension 未启用: {dim}"
    print(f"    OK: 原生会计维度已激活 -> {dim.name} ({dim.label})")

    print("==> [5/5] 两张业财纵深穿透报表真库实算验证")
    from deheng_ai_erp.deheng_ai_erp.report.deheng_order_true_margin.deheng_order_true_margin import execute as exec_margin
    from deheng_ai_erp.deheng_ai_erp.report.deheng_subcontract_wip_valuation.deheng_subcontract_wip_valuation import execute as exec_wip

    m_cols, m_rows = exec_margin({})
    assert len(m_rows) >= 1 and "true_margin_pct" in m_rows[0], m_rows
    w_cols, w_rows = exec_wip({})
    assert len(w_rows) >= 1 and "wip_valuation" in w_rows[0], w_rows
    print(
        f"    OK: PO真实毛利表({len(m_rows)}行, 首行毛利率={m_rows[0]['true_margin_pct']}%) | 外协在途估值表({len(w_rows)}行, 首行在途={w_rows[0]['wip_qty']}件/¥{w_rows[0]['wip_valuation']})"
    )

    frappe.db.commit()
    print("\nALL_E2E_P5_CHECKS_PASSED")
