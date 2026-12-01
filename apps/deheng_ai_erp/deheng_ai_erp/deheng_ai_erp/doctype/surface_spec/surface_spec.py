import frappe
from frappe.model.document import Document


class SurfaceSpec(Document):
    def validate(self):
        """H03 实体色板封样强校验：进入'全范围量产封样'必须填写实体色板编号，照片不可替代实物。"""
        if self.approval_scope == "全范围量产封样" and not (self.physical_swatch_no or "").strip():
            frappe.throw(
                "H03 封样门禁：选择【全范围量产封样】时必须填写【实体色板编号】，参考照片不可替代实物封样。",
                title="缺少实体色板编号",
            )
