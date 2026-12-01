import frappe
from frappe.utils import date_diff, flt, today


def execute(filters=None):
    """《外协虚仓在途库存金额表》：照亮 60+ 外协厂在途子件数量、滞留天数与加工费估值盲区。"""
    filters = filters or {}
    columns = [
        {"label": "外协厂", "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 160},
        {"label": "工序", "fieldname": "process_type", "fieldtype": "Data", "width": 95},
        {"label": "子件/款号", "fieldname": "component_item", "fieldtype": "Link", "options": "Item", "width": 120},
        {"label": "累计发出(件)", "fieldname": "issued_qty", "fieldtype": "Float", "width": 100},
        {"label": "累计收回(件)", "fieldname": "received_qty", "fieldtype": "Float", "width": 100},
        {"label": "外协在途未回(件)", "fieldname": "wip_qty", "fieldtype": "Float", "width": 120},
        {"label": "平均单价(CNY)", "fieldname": "avg_unit_price", "fieldtype": "Currency", "width": 105},
        {"label": "在途加工估值(CNY)", "fieldname": "wip_valuation", "fieldtype": "Currency", "width": 130},
        {"label": "最早发出日期", "fieldname": "earliest_issue_date", "fieldtype": "Date", "width": 105},
        {"label": "最长滞留(天)", "fieldname": "max_aging_days", "fieldtype": "Int", "width": 95},
    ]

    conditions = ["docstatus = 1"]
    params = {}
    if filters.get("supplier"):
        conditions.append("supplier = %(supplier)s")
        params["supplier"] = filters["supplier"]
    if filters.get("process_type"):
        conditions.append("process_type = %(process_type)s")
        params["process_type"] = filters["process_type"]

    rows = frappe.db.sql(
        f"""
        SELECT
            supplier,
            process_type,
            component_item,
            COALESCE(SUM(CASE WHEN direction = '发出' THEN qty ELSE 0 END), 0) AS issued_qty,
            COALESCE(SUM(CASE WHEN direction = '收回' THEN qty ELSE 0 END), 0) AS received_qty,
            COALESCE(AVG(NULLIF(unit_price, 0)), 0) AS avg_unit_price,
            MIN(CASE WHEN direction = '发出' THEN flow_date ELSE NULL END) AS earliest_issue_date
        FROM `tabQuick Subcontract Flow`
        WHERE {' AND '.join(conditions)}
        GROUP BY supplier, process_type, component_item
        ORDER BY (COALESCE(SUM(CASE WHEN direction = '发出' THEN qty ELSE 0 END), 0) - COALESCE(SUM(CASE WHEN direction = '收回' THEN qty ELSE 0 END), 0)) DESC
        """,
        params,
        as_dict=True,
    )

    now_str = today()
    result = []
    for r in rows:
        wip_qty = max(flt(r.issued_qty) - flt(r.received_qty), 0.0)
        avg_price = round(flt(r.avg_unit_price), 2)
        aging = date_diff(now_str, r.earliest_issue_date) if (wip_qty > 0 and r.earliest_issue_date) else 0
        result.append(
            {
                "supplier": r.supplier,
                "process_type": r.process_type,
                "component_item": r.component_item,
                "issued_qty": flt(r.issued_qty),
                "received_qty": flt(r.received_qty),
                "wip_qty": wip_qty,
                "avg_unit_price": avg_price,
                "wip_valuation": round(wip_qty * avg_price, 2),
                "earliest_issue_date": r.earliest_issue_date,
                "max_aging_days": max(int(aging), 0),
            }
        )

    return columns, result
