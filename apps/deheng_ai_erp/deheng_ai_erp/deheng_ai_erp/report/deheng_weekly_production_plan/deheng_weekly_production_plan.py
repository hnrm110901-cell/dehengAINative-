import frappe
from frappe.utils import flt, getdate, today


def execute(filters=None):
    """1:1 复刻德亨《其它客户生产周计划》在线看板，自动带出子件外协在途、不良脱电统计与交期预警。"""
    filters = filters or {}
    columns = [
        {"label": "客户编码", "fieldname": "customer_code", "fieldtype": "Data", "width": 90},
        {"label": "下单日期", "fieldname": "transaction_date", "fieldtype": "Date", "width": 95},
        {"label": "PO", "fieldname": "po_no", "fieldtype": "Link", "options": "Sales Order", "width": 125},
        {"label": "产品编号", "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 110},
        {"label": "产品名称", "fieldname": "item_name", "fieldtype": "Data", "width": 130},
        {"label": "颜色/色板", "fieldname": "surface_spec", "fieldtype": "Data", "width": 160},
        {"label": "订单数量", "fieldname": "qty", "fieldtype": "Float", "width": 85},
        {"label": "已出数量", "fieldname": "delivered_qty", "fieldtype": "Float", "width": 85},
        {"label": "未出数量", "fieldname": "open_qty", "fieldtype": "Float", "width": 85},
        {"label": "外协在途未回", "fieldname": "unreturned_subcontract_qty", "fieldtype": "Float", "width": 100},
        {"label": "不良/脱电件数", "fieldname": "defect_qty", "fieldtype": "Float", "width": 100},
        {"label": "生产回复交期", "fieldname": "promised_date", "fieldtype": "Date", "width": 105},
        {"label": "是否超期", "fieldname": "is_overdue", "fieldtype": "Data", "width": 85},
        {"label": "订单进度(自动汇总)", "fieldname": "ai_progress", "fieldtype": "Data", "width": 300},
        {"label": "状态", "fieldname": "stage", "fieldtype": "Data", "width": 80},
    ]

    conditions = ["so.docstatus = 1", "soi.qty > soi.delivered_qty"]
    params = {}
    if filters.get("company"):
        conditions.append("so.company = %(company)s")
        params["company"] = filters["company"]
    if filters.get("customer"):
        conditions.append("so.customer = %(customer)s")
        params["customer"] = filters["customer"]
    if filters.get("cost_center"):
        conditions.append("so.cost_center = %(cost_center)s")
        params["cost_center"] = filters["cost_center"]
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

    # 批量聚合外协在途未回（发出 - 收回）与累计不良/脱电件数，避免 N+1 查询
    flow_agg = frappe.db.sql(
        """
        SELECT sales_order, parent_item,
               SUM(CASE WHEN direction = '发出' THEN qty ELSE -qty END) AS net_out
        FROM `tabQuick Subcontract Flow`
        WHERE docstatus = 1
        GROUP BY sales_order, parent_item
        """,
        as_dict=True,
    )
    flow_map = {(f.sales_order, f.parent_item): max(flt(f.net_out), 0.0) for f in flow_agg}

    defect_agg = frappe.db.sql(
        """
        SELECT sales_order, COALESCE(parent_item, component_item) AS parent_item,
               SUM(defect_qty) AS total_defects
        FROM `tabRework Strip Record`
        WHERE docstatus = 1
        GROUP BY sales_order, COALESCE(parent_item, component_item)
        """,
        as_dict=True,
    )
    defect_map = {(d.sales_order, d.parent_item): flt(d.total_defects) for d in defect_agg}

    now_date = getdate(today())
    only_overdue = bool(filters.get("only_overdue"))
    result = []
    for r in rows:
        key = (r.po_no, r.item_code)
        r["unreturned_subcontract_qty"] = flow_map.get(key, 0.0)
        r["defect_qty"] = defect_map.get(key, 0.0)
        if r.promised_date and getdate(r.promised_date) < now_date and flt(r.open_qty) > 0:
            r["is_overdue"] = "超期预警"
        else:
            r["is_overdue"] = "正常"
        if only_overdue and r["is_overdue"] != "超期预警":
            continue
        result.append(r)

    return columns, result
