import frappe
from frappe.utils import flt, getdate, today


def execute(filters=None):
    """1:1 复刻德亨《其它客户生产周计划》在线看板，自动带出子件外协进度与交期预警。"""
    filters = filters or {}
    columns = [
        {"label": "客户编码", "fieldname": "customer_code", "fieldtype": "Data", "width": 90},
        {"label": "下单日期", "fieldname": "transaction_date", "fieldtype": "Date", "width": 95},
        {"label": "PO", "fieldname": "po_no", "fieldtype": "Link", "options": "Sales Order", "width": 120},
        {"label": "产品编号", "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 110},
        {"label": "产品名称", "fieldname": "item_name", "fieldtype": "Data", "width": 130},
        {"label": "颜色/色板", "fieldname": "surface_spec", "fieldtype": "Data", "width": 180},
        {"label": "订单数量", "fieldname": "qty", "fieldtype": "Float", "width": 85},
        {"label": "已出数量", "fieldname": "delivered_qty", "fieldtype": "Float", "width": 85},
        {"label": "未出数量", "fieldname": "open_qty", "fieldtype": "Float", "width": 85},
        {"label": "生产回复交期", "fieldname": "promised_date", "fieldtype": "Date", "width": 105},
        {"label": "是否超期", "fieldname": "is_overdue", "fieldtype": "Data", "width": 80},
        {"label": "订单进度(自动汇总)", "fieldname": "ai_progress", "fieldtype": "Data", "width": 320},
        {"label": "状态", "fieldname": "stage", "fieldtype": "Data", "width": 80},
    ]

    conditions = ["so.docstatus = 1", "soi.qty > soi.delivered_qty"]
    params = {}
    if filters.get("company"):
        conditions.append("so.company = %(company)s")
        params["company"] = filters["company"]
    if filters.get("stage"):
        conditions.append("soi.custom_current_stage = %(stage)s")
        params["stage"] = filters["stage"]

    rows = frappe.db.sql(
        f"""
        SELECT
            COALESCE(c.custom_customer_code, so.customer) AS customer_code,
            so.transaction_date,
            so.name AS po_no,
            soi.item_code,
            soi.item_name,
            COALESCE(ss.finish_desc, soi.custom_surface_spec, '') AS surface_spec,
            soi.qty,
            soi.delivered_qty,
            (soi.qty - soi.delivered_qty) AS open_qty,
            soi.custom_promised_date AS promised_date,
            COALESCE(soi.custom_ai_progress_text, '') AS ai_progress,
            COALESCE(soi.custom_current_stage, '在料') AS stage
        FROM `tabSales Order` so
        JOIN `tabSales Order Item` soi ON soi.parent = so.name
        LEFT JOIN `tabCustomer` c ON c.name = so.customer
        LEFT JOIN `tabSurface Spec` ss ON ss.name = soi.custom_surface_spec
        WHERE {' AND '.join(conditions)}
        ORDER BY soi.custom_promised_date ASC, so.transaction_date ASC
        """,
        params,
        as_dict=True,
    )

    now_date = getdate(today())
    for r in rows:
        if r.promised_date and getdate(r.promised_date) < now_date and flt(r.open_qty) > 0:
            r["is_overdue"] = "超期预警"
        else:
            r["is_overdue"] = "正常"

    return columns, rows
