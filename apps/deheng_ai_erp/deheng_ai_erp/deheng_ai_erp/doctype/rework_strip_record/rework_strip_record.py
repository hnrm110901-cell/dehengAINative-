import frappe
from frappe.model.document import Document
from frappe.utils import add_days, flt, today

DEFECT_RATE_ALERT_THRESHOLD = 5.0


class ReworkStripRecord(Document):
    def validate(self):
        if flt(self.defect_qty) <= 0:
            frappe.throw("不良数量必须大于 0")
        self._calculate_deduction_amount()

    def on_submit(self):
        rate = self._recalculate_supplier_defect_rate()
        if rate > DEFECT_RATE_ALERT_THRESHOLD:
            msg = (
                f"【P02 品质预警】外协厂 {self.supplier} 近 30 天不良/返电率已升至 {rate:.2f}%"
                f"（超过 {DEFECT_RATE_ALERT_THRESHOLD:.1f}% 警戒线），最新不良单：{self.name}（{self.defect_type} {int(self.defect_qty)} 件）。"
            )
            frappe.get_doc(
                {
                    "doctype": "Comment",
                    "comment_type": "Info",
                    "reference_doctype": "Supplier",
                    "reference_name": self.supplier,
                    "content": msg,
                }
            ).insert(ignore_permissions=True)
            frappe.msgprint(msg, title="外协不良率超标预警", indicator="red")

    def on_cancel(self):
        """取消不良单后同步回算供应商近 30 天不良率。"""
        self._recalculate_supplier_defect_rate()

    def _calculate_deduction_amount(self):
        """按责任归属自动核算应扣外协款：内部责任归零，外协责任默认按关联单价 * 不良数带出。"""
        if self.liable_party == "德亨内部责任":
            self.deduction_amount = 0.0
            return

        if self.liable_party == "外协厂责任" and flt(self.deduction_amount) <= 0 and self.flow_ref:
            unit_price = flt(frappe.db.get_value("Quick Subcontract Flow", self.flow_ref, "unit_price"))
            if unit_price > 0:
                self.deduction_amount = round(unit_price * flt(self.defect_qty), 2)

    def _recalculate_supplier_defect_rate(self) -> float:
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
        return rate
