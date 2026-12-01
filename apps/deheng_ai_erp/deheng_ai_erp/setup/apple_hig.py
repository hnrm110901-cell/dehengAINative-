import json
import frappe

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
    "Deheng AI ERP": "德亨 AI 驾驶舱",
    "Quick Subcontract Flow": "极简外协流转单",
    "Rework Strip Record": "不良脱电返电单",
    "Surface Spec": "色板封样台账",
    "Mold Registry": "模具履历台账",
    "AI Task Audit Log": "AI 门禁审计日志",
    "Deheng Weekly Production Plan": "德亨生产周计划看板",
    "Deheng Order True Margin": "单笔PO真实毛利穿透表",
    "Deheng Subcontract WIP Valuation": "外协虚仓在途库存金额表",
}

NUMBER_CARDS = [
    {
        "name": "在制未完结订单",
        "label": "在制未完结订单",
        "document_type": "Sales Order",
        "function": "Count",
        "filters_json": '[["Sales Order","docstatus","=",1],["Sales Order","status","not in",["Completed","Closed","Cancelled"]]]',
        "color": "#0071e3",
    },
    {
        "name": "累计外协流转单",
        "label": "累计外协流转单",
        "document_type": "Quick Subcontract Flow",
        "function": "Count",
        "filters_json": '[["Quick Subcontract Flow","docstatus","=",1]]',
        "color": "#34c759",
    },
    {
        "name": "不良脱电返电单",
        "label": "不良脱电返电单",
        "document_type": "Rework Strip Record",
        "function": "Count",
        "filters_json": '[["Rework Strip Record","docstatus","=",1]]',
        "color": "#ff9500",
    },
    {
        "name": "AI待企微确认单",
        "label": "AI待企微确认单",
        "document_type": "AI Task Audit Log",
        "function": "Count",
        "filters_json": '[["AI Task Audit Log","approval_status","=","待企微确认"]]',
        "color": "#af52de",
    },
]


def apply_apple_hig_defaults():
    """在 bench migrate 后持久化应用德亨中文词库、精简工作区、经营数字卡片与专属驾驶舱。"""
    for ws_name in HIDE_WORKSPACES:
        if frappe.db.exists("Workspace", ws_name):
            frappe.db.set_value("Workspace", ws_name, "is_hidden", 1)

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

    _ensure_number_cards()
    _ensure_po_accounting_dimension()
    _ensure_deheng_workspace()
    _ensure_export_print_format()
    frappe.db.commit()
    frappe.clear_cache()


def _ensure_po_accounting_dimension():
    """启用 ERPNext 原生 Accounting Dimension (Sales Order / PO)，零重写总账实现单笔 PO 成本归集。"""
    if not frappe.db.exists("DocType", "Accounting Dimension"):
        return
    if frappe.db.exists("Accounting Dimension", {"document_type": "Sales Order"}):
        return
    frappe.get_doc(
        {
            "doctype": "Accounting Dimension",
            "document_type": "Sales Order",
            "label": "销售订单PO",
            "disabled": 0,
        }
    ).insert(ignore_permissions=True)


def _ensure_number_cards():
    for cfg in NUMBER_CARDS:
        if not frappe.db.exists("DocType", cfg["document_type"]):
            continue
        if frappe.db.exists("Number Card", cfg["name"]):
            frappe.db.set_value(
                "Number Card",
                cfg["name"],
                {
                    "label": cfg["label"],
                    "filters_json": cfg["filters_json"],
                    "color": cfg["color"],
                },
            )
            continue
        frappe.get_doc(
            {
                "doctype": "Number Card",
                "name": cfg["name"],
                "label": cfg["label"],
                "type": "Document Type",
                "document_type": cfg["document_type"],
                "function": cfg["function"],
                "filters_json": cfg["filters_json"],
                "is_public": 1,
                "show_percentage_stats": 0,
                "color": cfg["color"],
            }
        ).insert(ignore_permissions=True)


def _ensure_deheng_workspace():
    ws_name = "德亨AI驾驶舱"
    content = [
        {"id": "dh_hdr_0", "type": "header", "data": {"text": "<span class='h4'><b>德亨五金实时经营脉搏</b></span>", "col": 12}},
        {"id": "dh_nc_1", "type": "number_card", "data": {"number_card_name": "在制未完结订单", "col": 3}},
        {"id": "dh_nc_2", "type": "number_card", "data": {"number_card_name": "累计外协流转单", "col": 3}},
        {"id": "dh_nc_3", "type": "number_card", "data": {"number_card_name": "不良脱电返电单", "col": 3}},
        {"id": "dh_nc_4", "type": "number_card", "data": {"number_card_name": "AI待企微确认单", "col": 3}},
        {"id": "dh_hdr_1", "type": "header", "data": {"text": "<span class='h4'><b>德亨五金 AI Native 核心工作台</b></span>", "col": 12}},
        {"id": "dh_sc_1", "type": "shortcut", "data": {"shortcut_name": "德亨生产周计划看板", "col": 4}},
        {"id": "dh_sc_7", "type": "shortcut", "data": {"shortcut_name": "单笔PO真实毛利穿透表", "col": 4}},
        {"id": "dh_sc_8", "type": "shortcut", "data": {"shortcut_name": "外协虚仓在途库存金额表", "col": 4}},
        {"id": "dh_sc_2", "type": "shortcut", "data": {"shortcut_name": "极简外协流转单", "col": 4}},
        {"id": "dh_sc_3", "type": "shortcut", "data": {"shortcut_name": "不良脱电返电单", "col": 4}},
        {"id": "dh_sc_4", "type": "shortcut", "data": {"shortcut_name": "色板封样台账", "col": 4}},
        {"id": "dh_sc_5", "type": "shortcut", "data": {"shortcut_name": "模具履历台账", "col": 4}},
        {"id": "dh_sc_6", "type": "shortcut", "data": {"shortcut_name": "AI 门禁审计日志", "col": 4}},
    ]
    shortcuts = [
        {"label": "德亨生产周计划看板", "type": "Report", "link_to": "Deheng Weekly Production Plan", "color": "Blue"},
        {"label": "单笔PO真实毛利穿透表", "type": "Report", "link_to": "Deheng Order True Margin", "color": "Red"},
        {"label": "外协虚仓在途库存金额表", "type": "Report", "link_to": "Deheng Subcontract WIP Valuation", "color": "Orange"},
        {"label": "极简外协流转单", "type": "DocType", "link_to": "Quick Subcontract Flow", "color": "Green"},
        {"label": "不良脱电返电单", "type": "DocType", "link_to": "Rework Strip Record", "color": "Orange"},
        {"label": "色板封样台账", "type": "DocType", "link_to": "Surface Spec", "color": "Grey"},
        {"label": "模具履历台账", "type": "DocType", "link_to": "Mold Registry", "color": "Grey"},
        {"label": "AI 门禁审计日志", "type": "DocType", "link_to": "AI Task Audit Log", "color": "Purple"},
    ]
    number_cards = [
        {"label": cfg["label"], "number_card_name": cfg["name"]}
        for cfg in NUMBER_CARDS
        if frappe.db.exists("Number Card", cfg["name"])
    ]

    if frappe.db.exists("Workspace", ws_name):
        ws = frappe.get_doc("Workspace", ws_name)
        ws.content = json.dumps(content, ensure_ascii=False)
        ws.set("number_cards", number_cards)
        ws.set("shortcuts", shortcuts)
        ws.save(ignore_permissions=True)
        return

    ws = frappe.get_doc(
        {
            "doctype": "Workspace",
            "name": ws_name,
            "title": ws_name,
            "label": ws_name,
            "module": "Deheng AI ERP",
            "icon": "grid",
            "public": 1,
            "is_hidden": 0,
            "sequence_id": 1.0,
            "content": json.dumps(content, ensure_ascii=False),
            "number_cards": number_cards,
            "shortcuts": shortcuts,
        }
    )
    ws.insert(ignore_permissions=True)


def _ensure_export_print_format():
    """注册德亨/德瑞斯中英文外贸形式发票与装箱单打印模板（挂载于 Sales Order）。"""
    pf_name = "德亨外贸形式发票 (Commercial Invoice)"
    html = """
<div style="font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;color:#1d1d1f;padding:12px;">
  <div style="display:flex;justify-content:space-between;border-bottom:2px solid #1d1d1f;padding-bottom:10px;margin-bottom:16px;">
    <div>
      <h2 style="margin:0;font-size:20px;">{{ doc.company }}</h2>
      <div style="font-size:12px;color:#6e6e73;">COMMERCIAL INVOICE / PROFORMA INVOICE · 奢侈品五金配件出口单据</div>
    </div>
    <div style="text-align:right;font-size:12px;">
      <div><b>PO / Order No:</b> {{ doc.name }}</div>
      <div><b>Date:</b> {{ doc.transaction_date }}</div>
      <div><b>Currency:</b> {{ doc.currency }}</div>
    </div>
  </div>
  <div style="margin-bottom:14px;font-size:13px;">
    <b>Customer / Buyer:</b> {{ doc.customer_name or doc.customer }}
  </div>
  <table style="width:100%;border-collapse:collapse;font-size:12px;">
    <thead>
      <tr style="background:#f5f5f7;border-bottom:1px solid #d2d2d7;">
        <th style="padding:8px;text-align:left;">Item Code</th>
        <th style="padding:8px;text-align:left;">Description</th>
        <th style="padding:8px;text-align:left;">Surface / Swatch</th>
        <th style="padding:8px;text-align:right;">Qty</th>
        <th style="padding:8px;text-align:right;">Unit Price ({{ doc.currency }})</th>
        <th style="padding:8px;text-align:right;">Amount ({{ doc.currency }})</th>
      </tr>
    </thead>
    <tbody>
      {% for row in doc.items %}
      <tr style="border-bottom:1px solid #e5e5ea;">
        <td style="padding:7px;">{{ row.item_code }}</td>
        <td style="padding:7px;">{{ row.item_name }}</td>
        <td style="padding:7px;">{{ row.custom_surface_spec or '-' }}</td>
        <td style="padding:7px;text-align:right;">{{ row.qty }}</td>
        <td style="padding:7px;text-align:right;">{{ "%.2f"|format(row.rate or 0) }}</td>
        <td style="padding:7px;text-align:right;">{{ "%.2f"|format(row.amount or 0) }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
  <div style="margin-top:16px;text-align:right;font-size:14px;">
    <b>Grand Total: {{ doc.currency }} {{ "%.2f"|format(doc.grand_total or 0) }}</b>
  </div>
  <div style="margin-top:28px;display:flex;justify-content:space-between;font-size:12px;color:#6e6e73;">
    <div>Authorized Signature (Seller): _____________________</div>
    <div>Buyer Confirmation: _____________________</div>
  </div>
</div>
""".strip()

    if frappe.db.exists("Print Format", pf_name):
        frappe.db.set_value("Print Format", pf_name, "html", html)
        return

    frappe.get_doc(
        {
            "doctype": "Print Format",
            "name": pf_name,
            "doc_type": "Sales Order",
            "module": "Deheng AI ERP",
            "standard": "No",
            "custom_format": 1,
            "print_format_type": "Jinja",
            "html": html,
        }
    ).insert(ignore_permissions=True)

