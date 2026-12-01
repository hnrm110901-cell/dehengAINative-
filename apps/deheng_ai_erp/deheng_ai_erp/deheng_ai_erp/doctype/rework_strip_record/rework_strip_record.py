import frappe
from frappe.model.document import Document
from frappe.utils import add_days, flt, today


class ReworkStripRecord(Document):
    def validate(self):
        if flt(self.defect_qty) <= 0:
            frappe.throw("不良数量必须大于 0")

    def on_submit(self):
        self._recalculate_supplier_defect_rate()

    def _recalculate_supplier_defect_rate(self):
        """重算该外协厂近 30 天不良/返电率，写回 Supplier.custom_defect_rate_30d。"""
        since = add_days(today(), -30)
        received = frappe.db.sql(
            """
            SELECT COALESCE(SUM(qty), 0)
            FROM `tabQuick Subcontract Flow`
            WHERE supplier = %s AND direction = '收回' AND docstatus = 1 AND flow_date >= %s
            """,
            (self.supplier, since),
        )[0][0]
        defects = frappe.db.sql(
            """
            SELECT COALESCE(SUM(defect_qty), 0)
            FROM `tabRework Strip Record`
            WHERE supplier = %s AND docstatus = 1 AND record_date >= %s
            """,
            (self.supplier, since),
        )[0][0]
        denom = flt(received) + flt(defects)
        rate = round((flt(defects) / denom) * 100.0, 2) if denom > 0 else 0.0
        frappe.db.set_value("Supplier", self.supplier, "custom_defect_rate_30d", rate)
