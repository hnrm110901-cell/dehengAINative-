import frappe

# 1. 需要隐藏的非核心/干扰工作区（保留：首页、会计、销售、采购、库存、生产、质量、项目、CRM、资产）
HIDE_WORKSPACES = [
    "Website",
    "Support",
    "Tools",
    "Integrations",
    "ERPNext Integrations",
    "Build",
    "ERPNext Settings",
    "Welcome Workspace",
    "Users",
]

# 2. 中国制造业本土化精准中文词库（替代原版生硬机翻如“报告 & 大师”、“工程”）
ZH_TRANSLATIONS = {
    "Reports & Masters": "核心主档与报表",
    "Masters & Reports": "核心主档与报表",
    "Your Shortcuts": "高频工作入口",
    "Shortcuts": "高频工作入口",
    "Projects": "项目管理",
    "Project": "开发项目",
    "Buying": "采购与委外",
    "Selling": "销售与外贸",
    "Stock": "库存与仓库",
    "Manufacturing": "生产制造",
    "Quality": "质量检验",
    "Accounting": "财务会计",
    "Assets": "设备与模具资产",
    "CRM": "客户管理 (CRM)",
    "Delivery Note": "出货送货单",
    "Material Request": "备料需求单",
    "Purchase Receipt": "来料收货单",
    "Sales Order": "销售订单 (PO)",
    "Purchase Order": "采购订单",
    "Supplier": "供应商 / 外协厂",
    "Customer": "客户主档",
    "Item": "五金产品 / 物料",
    "Quick Access": "快捷入口",
}


def run():
    # A. 隐藏多余左侧菜单工作区
    hidden_count = 0
    for ws_name in HIDE_WORKSPACES:
        if frappe.db.exists("Workspace", ws_name):
            frappe.db.set_value("Workspace", ws_name, "is_hidden", 1)
            hidden_count += 1

    # B. 写入本土化中文翻译（原生 Translation DocType，升级不丢失）
    trans_count = 0
    for src, target in ZH_TRANSLATIONS.items():
        existing = frappe.db.get_value(
            "Translation",
            {"language": "zh", "source_text": src},
            "name",
        )
        if existing:
            frappe.db.set_value("Translation", existing, "translated_text", target)
        else:
            frappe.get_doc(
                {
                    "doctype": "Translation",
                    "language": "zh",
                    "source_text": src,
                    "translated_text": target,
                }
            ).insert(ignore_permissions=True)
        trans_count += 1

    frappe.db.commit()
    frappe.clear_cache()
    print(f"LEVEL1_OK: hidden_workspaces={hidden_count}, translations={trans_count}")
