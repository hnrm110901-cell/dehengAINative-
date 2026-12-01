import frappe
from frappe.model.document import Document
from frappe.utils import flt


class MoldRegistry(Document):
    def validate(self):
        """C-13 独占模具客户归属校验 + 模具寿命 85% 到期预警。"""
        if self.ownership == "客户所有(独占)" and not self.customer:
            frappe.throw(
                "C-13 保密与权属门禁：模具权属为【客户所有(独占)】时必须绑定【关联客户】，严禁跨客户复用。",
                title="独占模具必须指定客户",
            )

        max_shots = flt(getattr(self, "max_shots", 0))
        used_shots = flt(getattr(self, "used_shots", 0))
        if used_shots < 0 or max_shots < 0:
            frappe.throw("模具设计寿命与已打模次不能为负数")
        if max_shots > 0 and used_shots >= max_shots * 0.85:
            ratio = round((used_shots / max_shots) * 100, 1)
            frappe.msgprint(
                f"模具 {self.mold_no} 已累计生产 {int(used_shots)} / {int(max_shots)} 模次（{ratio}%），"
                "已达寿命警戒线，请及时安排修模或开备模。",
                title="模具寿命预警",
                indicator="orange",
            )
