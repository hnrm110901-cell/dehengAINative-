app_name = "deheng_ai_erp"
app_title = "Deheng AI ERP"
app_publisher = "Deheng Hardware"
app_description = "Luxury hardware foreign trade & subcontracting ERPNext extension with AI Native governance"
app_email = "it@deheng.local"
app_license = "GPL-3.0"

# 持久化注入 Apple HIG 极简美学样式与二级表单精简联动脚本（随 App 安装自动生效）
app_include_css = "/assets/deheng_ai_erp/css/deheng_apple_hig.css"
app_include_js = "/assets/deheng_ai_erp/js/deheng_apple_hig.js"

fixtures = [
    {
        "dt": "Custom Field",
        "filters": [["module", "=", "Deheng AI ERP"]],
    }
]

after_migrate = ["deheng_ai_erp.setup.apple_hig.apply_apple_hig_defaults"]

doc_events = {
    "Sales Order": {
        "before_submit": [
            "deheng_ai_erp.deheng_ai_erp.doctype.quick_subcontract_flow.quick_subcontract_flow.validate_surface_seal_gate",
            "deheng_ai_erp.deheng_ai_erp.doctype.quick_subcontract_flow.quick_subcontract_flow.validate_legal_entity_isolation",
        ],
    }
}
