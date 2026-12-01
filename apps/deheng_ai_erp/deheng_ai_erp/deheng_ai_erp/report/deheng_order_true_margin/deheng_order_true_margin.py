import frappe
from frappe.utils import flt


def execute(filters=None):
    """《德亨单笔 PO 真实毛利穿透表》：拆开 4% 综合毛利黑盒，按 PO 实时归集营收、外协净费与脱电损耗。"""
    filters = filters or {}
    columns = [
        {"label": "PO 单号", "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 140},
        {"label": "主体公司", "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 160},
        {"label": "客户", "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 140},
        {"label": "订单营收(本位币)", "fieldname": "net_revenue", "fieldtype": "Currency", "width": 120},
        {"label": "委外加工费(已收回/暂估)", "fieldname": "subcontract_cost", "fieldtype": "Currency", "width": 140},
        {"label": "外协不良扣款(冲减)", "fieldname": "vendor_deduction", "fieldtype": "Currency", "width": 125},
        {"label": "内部返工/报废损耗", "fieldname": "rework_loss", "fieldtype": "Currency", "width": 125},
        {"label": "委外净占比(%)", "fieldname": "subcontract_ratio", "fieldtype": "Percent", "width": 105},
        {"label": "PO穿透毛利(CNY)", "fieldname": "true_margin", "fieldtype": "Currency", "width": 125},
        {"label": "穿透毛利率(%)", "fieldname": "true_margin_pct", "fieldtype": "Percent", "width": 105},
    ]

    conditions = ["so.docstatus = 1"]
    params = {}
    if filters.get("company"):
        conditions.append("so.company = %(company)s")
        params["company"] = filters["company"]
    if filters.get("customer"):
        conditions.append("so.customer = %(customer)s")
        params["customer"] = filters["customer"]

    orders = frappe.db.sql(
        f"""
        SELECT so.name AS sales_order, so.company, so.customer,
               COALESCE(so.base_net_total, so.base_grand_total, 0) AS net_revenue
        FROM `tabSales Order` so
        WHERE {' AND '.join(conditions)}
        ORDER BY so.transaction_date DESC, so.name DESC
        """,
        params,
        as_dict=True,
    )

    sub_rows = frappe.db.sql(
        """
        SELECT sales_order, COALESCE(SUM(amount), 0) AS total_sub
        FROM `tabQuick Subcontract Flow`
        WHERE docstatus = 1 AND direction = '收回' AND sales_order IS NOT NULL AND sales_order != ''
        GROUP BY sales_order
        """,
        as_dict=True,
    )
    sub_map = {r.sales_order: flt(r.total_sub) for r in sub_rows}

    rework_rows = frappe.db.sql(
        """
        SELECT sales_order,
               COALESCE(SUM(CASE WHEN liable_party = '外协厂责任' THEN deduction_amount ELSE 0 END), 0) AS vendor_deduction,
               COALESCE(SUM(extra_rework_cost), 0) AS rework_loss
        FROM `tabRework Strip Record`
        WHERE docstatus = 1 AND sales_order IS NOT NULL AND sales_order != ''
        GROUP BY sales_order
        """,
        as_dict=True,
    )
    rework_map = {
        r.sales_order: (flt(r.vendor_deduction), flt(r.rework_loss)) for r in rework_rows
    }

    result = []
    for o in orders:
        rev = flt(o.net_revenue)
        sub_cost = sub_map.get(o.sales_order, 0.0)
        v_ded, rw_loss = rework_map.get(o.sales_order, (0.0, 0.0))
        net_sub = max(sub_cost - v_ded, 0.0)
        true_margin = round(rev - net_sub - rw_loss, 2)
        margin_pct = round((true_margin / rev) * 100.0, 2) if rev > 0 else 0.0
        sub_ratio = round((net_sub / rev) * 100.0, 2) if rev > 0 else 0.0
        result.append(
            {
                "sales_order": o.sales_order,
                "company": o.company,
                "customer": o.customer,
                "net_revenue": round(rev, 2),
                "subcontract_cost": round(sub_cost, 2),
                "vendor_deduction": round(v_ded, 2),
                "rework_loss": round(rw_loss, 2),
                "subcontract_ratio": sub_ratio,
                "true_margin": true_margin,
                "true_margin_pct": margin_pct,
            }
        )

    return columns, result
