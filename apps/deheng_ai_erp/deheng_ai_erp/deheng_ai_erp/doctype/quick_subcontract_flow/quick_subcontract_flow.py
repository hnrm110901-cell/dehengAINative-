import frappe
from frappe.model.document import Document
from frappe.utils import flt, formatdate


PROCESS_FALLBACK_WAREHOUSE = {
    "电镀": "委外-万景通电镀加工",
    "电抛": "委外-万景通电镀加工",
    "CNC": "委外-金艺CNC加工",
    "磨光/抛光": "委外-钟俊元打磨加工",
    "烧焊": "委外-创达激光烧焊",
    "激光/蚀刻": "委外-创达激光烧焊",
}


class QuickSubcontractFlow(Document):
    def validate(self):
        # 1. 合批毛胚发外规则：未勾选合批时强制绑定 PO；勾选合批允许跨 PO 共享毛胚子件
        if not getattr(self, "is_batch_pool", 0) and not self.sales_order:
            frappe.throw("非合批毛胚发外单必须绑定【销售订单(PO)】；若为多 PO 通用毛胚合批发外，请勾选【合批毛胚发外】。")

        # 2. 双单位换算防错（覆盖 20串(4200)、1000米 等真实车间场景）
        source_uom = getattr(self, "source_uom", None) or "件"
        source_qty = flt(getattr(self, "source_qty", 0))
        conv = flt(getattr(self, "conversion_factor", 1))
        if source_uom in ("串", "米") and source_qty > 0:
            if conv <= 0 or (conv == 1.0 and flt(self.qty) == source_qty):
                frappe.throw(
                    f"单位防错拦截：原始单位为【{source_uom}】({source_qty:g}{source_uom})，请明确填写【换算系数(转标准件)】或人工核定标准件数，严禁按 1:1 静默入账。",
                    title="双单位换算拦截",
                )
            if flt(self.qty) <= 0:
                self.qty = round(source_qty * conv, 4)

        if flt(self.qty) <= 0:
            frappe.throw("发外/收回标准数量必须大于 0")

        self.amount = round(flt(self.qty) * flt(self.unit_price), 2)

        # 3. 委外收回暂估标记（消除跨月集中入账导致的单月毛利剧烈失真）
        if self.direction == "收回" and self.amount > 0:
            if getattr(self, "accrual_status", None) != "已月结冲回":
                self.accrual_status = "已按收回暂估"
        else:
            self.accrual_status = "无需暂估"

        if self.direction == "收回" and self.sales_order:
            self._warn_if_over_received()

    def on_submit(self):
        self._create_standard_stock_entry()
        if self.sales_order:
            self._refresh_sales_order_progress()

    def on_cancel(self):
        """取消冲红：若关联 Stock Entry 已过账则同步取消，并回刷订单进度。"""
        if self.linked_stock_entry and frappe.db.exists("Stock Entry", self.linked_stock_entry):
            se = frappe.get_doc("Stock Entry", self.linked_stock_entry)
            if se.docstatus == 1:
                se.flags.ignore_permissions = True
                se.cancel()
            elif se.docstatus == 0:
                frappe.delete_doc("Stock Entry", se.name, ignore_permissions=True)
        if self.sales_order:
            self._refresh_sales_order_progress()

    def _warn_if_over_received(self):
        """收回超发提醒：统计同订单同子件同供应商历史发出 vs 收回，防止外协厂虚报数量。"""
        rows = frappe.db.sql(
            """
            SELECT direction, COALESCE(SUM(qty), 0) AS total_qty
            FROM `tabQuick Subcontract Flow`
            WHERE sales_order = %s AND component_item = %s AND supplier = %s
              AND docstatus = 1 AND name != %s
            GROUP BY direction
            """,
            (self.sales_order, self.component_item, self.supplier, self.name or ""),
            as_dict=True,
        )
        totals = {r.direction: flt(r.total_qty) for r in rows}
        issued = totals.get("发出", 0.0)
        received_after = totals.get("收回", 0.0) + flt(self.qty)
        if issued > 0 and received_after > issued:
            frappe.msgprint(
                f"超收提醒：订单 {self.sales_order} 子件 {self.component_item} 累计发往 {self.supplier} {issued:g} 件，"
                f"本次收回后累计收回将达 {received_after:g} 件，请核对实物送货单。",
                title="外协超收预警",
                indicator="orange",
            )

    def _resolve_warehouses(self):
        wip_name = "三楼打磨在制仓" if self.process_type == "磨光/抛光" else "一楼机加在制仓"
        wip_wh = (
            frappe.db.get_value("Warehouse", {"company": self.company, "warehouse_name": wip_name})
            or frappe.db.get_value("Warehouse", {"company": self.company, "warehouse_name": "一楼机加在制仓"})
            or frappe.db.get_value("Warehouse", {"company": self.company, "warehouse_name": "Work In Progress"})
        )

        vendor_candidates = [
            f"委外-{self.supplier}",
            PROCESS_FALLBACK_WAREHOUSE.get(self.process_type or "", ""),
            "委外-通用外协仓",
            "Goods In Transit",
        ]
        vendor_wh = None
        for cand in vendor_candidates:
            if not cand:
                continue
            vendor_wh = frappe.db.get_value("Warehouse", {"company": self.company, "warehouse_name": cand})
            if vendor_wh:
                break
        return wip_wh, vendor_wh

    def _create_standard_stock_entry(self):
        """后台静默生成 ERPNext 标准 Material Transfer，保持车间仓与外协虚仓账实一致。"""
        wip_wh, vendor_wh = self._resolve_warehouses()
        if not (wip_wh and vendor_wh):
            frappe.msgprint(
                f"提示：未找到默认在制仓或外协虚仓，已记录流转流水 {self.name}，请补充仓库配置以启用自动库存调拨。",
                alert=True,
            )
            return

        s_wh, t_wh = (wip_wh, vendor_wh) if self.direction == "发出" else (vendor_wh, wip_wh)
        po_tag = self.sales_order or "合批毛胚池"
        se = frappe.get_doc(
            {
                "doctype": "Stock Entry",
                "stock_entry_type": "Material Transfer",
                "company": self.company,
                "posting_date": self.flow_date,
                "items": [
                    {
                        "item_code": self.component_item,
                        "qty": self.qty,
                        "s_warehouse": s_wh,
                        "t_warehouse": t_wh,
                        "cost_center": getattr(self, "cost_center", None),
                    }
                ],
                "remarks": f"由极简外协流转单 {self.name} 自动生成 | PO:{po_tag} | {self.supplier} {self.process_type} {self.direction}",
            }
        )
        se.insert(ignore_permissions=True)
        try:
            se.submit()
            self.db_set("linked_stock_entry", se.name)
        except Exception as exc:
            frappe.log_error(
                title=f"外协自动调拨暂缓过账: {self.name}",
                message=str(exc),
            )
            frappe.msgprint(
                f"外协流转单 {self.name} 已提交；因仓库期初库存不足，关联调拨单 {se.name} 已保留为草稿待仓管补录库存后过账。",
                alert=True,
            )
            self.db_set("linked_stock_entry", se.name)

    def _refresh_sales_order_progress(self):
        """自动汇总该订单行最近 5 条外协流水，回写到 Sales Order Item.custom_ai_progress_text。"""
        recent_flows = frappe.get_all(
            "Quick Subcontract Flow",
            filters={"sales_order": self.sales_order, "parent_item": self.parent_item, "docstatus": 1},
            fields=["flow_date", "component_item", "supplier", "process_type", "direction", "qty"],
            order_by="flow_date desc, creation desc",
            limit=5,
        )
        snippets = [
            f"{formatdate(f.flow_date, 'M月d日')}{f.component_item}{f.direction}{f.supplier}{f.process_type}{int(f.qty)}"
            for f in recent_flows
        ]
        summary = " / ".join(snippets)
        stage = "在料"
        if recent_flows:
            latest = recent_flows[0]
            stage = "电镀" if latest.process_type == "电镀" else "外协"
        frappe.db.set_value(
            "Sales Order Item",
            {"parent": self.sales_order, "item_code": self.parent_item},
            {
                "custom_ai_progress_text": summary,
                "custom_current_stage": stage,
            },
        )


def validate_surface_seal_gate(doc, method=None):
    """H03 两级封样门禁：严禁'仅外观确认'或'磨光胚待确认'色板直接提交量产。"""
    blockers = []
    warnings = []
    for row in doc.items:
        spec_name = getattr(row, "custom_surface_spec", None)
        if not spec_name:
            continue
        spec = frappe.db.get_value(
            "Surface Spec", spec_name, ["approval_scope", "pre_polish_status"], as_dict=True
        )
        if not spec:
            continue
        if spec.approval_scope == "仅外观确认":
            blockers.append(
                f"行 {row.idx} ({row.item_code}) 色板 {spec_name} 状态为【仅外观确认】，触发 H03 封样门禁，禁止直接提交量产。"
            )
        elif spec.pre_polish_status == "磨光胚待确认":
            blockers.append(
                f"行 {row.idx} ({row.item_code}) 色板 {spec_name} 处于【磨光胚待确认】前置门禁，请确认磨光胚后再提交量产。"
            )
        elif spec.approval_scope and spec.approval_scope != "全范围量产封样":
            warnings.append(
                f"行 {row.idx} ({row.item_code}) 色板 {spec_name} 当前状态为【{spec.approval_scope}】，尚未全范围量产封样。"
            )
    if blockers:
        frappe.throw("<br>".join(blockers), title="H03 封样门禁拦截")
    if warnings:
        frappe.msgprint("<br>".join(warnings), title="H03 封样门禁提醒", indicator="orange")


def validate_legal_entity_isolation(doc, method=None):
    """德亨/德瑞斯法定主账隔离校验：禁止将国内非退税/私账标记单据混入德瑞斯外贸法定出口主体。"""
    remarks = (getattr(doc, "po_no", "") or "") + " " + (getattr(doc, "terms", "") or "")
    if doc.company == "德瑞斯外贸":
        for forbidden in ("私账", "体外", "不开票", "现金私收"):
            if forbidden in remarks:
                frappe.throw(
                    f"合规红线拦截：检测到关键词【{forbidden}】，严禁混入【德瑞斯外贸】法定出口退税主账！",
                    title="法定主账隔离拦截",
                )
