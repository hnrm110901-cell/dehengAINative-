import frappe
from frappe.model.document import Document


class SurfaceSpec(Document):
    def validate(self):
        """H03 两级封样强校验：进入'全范围量产封样'必须填写实体色板编号且不可处于磨光胚待确认。"""
        if self.approval_scope == "全范围量产封样":
            if not (self.physical_swatch_no or "").strip():
                frappe.throw(
                    "H03 封样门禁：选择【全范围量产封样】时必须填写【实体色板编号】，参考照片不可替代实物封样。",
                    title="缺少实体色板编号",
                )
            if getattr(self, "pre_polish_status", None) == "磨光胚待确认":
                frappe.throw(
                    "H03 前置门禁：磨光胚仍处于【磨光胚待确认】，不可直接升级为【全范围量产封样】。",
                    title="磨光胚未确认拦截",
                )
