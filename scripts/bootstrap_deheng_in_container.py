import frappe
from frappe.desk.page.setup_wizard.setup_wizard import setup_complete


def run():
    # 1. Complete Setup Wizard in Chinese if not already done
    if not frappe.db.exists("Company", "东莞市德亨五金制品有限公司"):
        setup_complete(
            {
                "language": "zh",
                "country": "China",
                "timezone": "Asia/Shanghai",
                "currency": "CNY",
                "company_name": "东莞市德亨五金制品有限公司",
                "company_abbr": "DH",
                "chart_of_accounts": "Standard",
                "fy_start_date": "2026-01-01",
                "fy_end_date": "2026-12-31",
                "full_name": "詹淞云",
                "email": "admin@deheng.local",
                "password": "admin",
                "domains": ["Manufacturing"],
            }
        )
        frappe.db.commit()

    # Ensure Administrator UI is Simplified Chinese
    frappe.db.set_value("User", "Administrator", "language", "zh")
    frappe.db.commit()

    # 2. Second Legal Entity: 德瑞斯外贸
    if not frappe.db.exists("Company", "德瑞斯外贸"):
        frappe.get_doc(
            {
                "doctype": "Company",
                "company_name": "德瑞斯外贸",
                "abbr": "DRS",
                "default_currency": "USD",
                "country": "China",
            }
        ).insert(ignore_permissions=True)

    # 3. Cost Centers (铜事业部 / 不锈钢事业部)
    parent_cc = "东莞市德亨五金制品有限公司 - DH"
    for cc_name in ["铜事业部", "不锈钢事业部", "总经办后勤公共"]:
        if not frappe.db.exists("Cost Center", f"{cc_name} - DH"):
            frappe.get_doc(
                {
                    "doctype": "Cost Center",
                    "cost_center_name": cc_name,
                    "parent_cost_center": parent_cc,
                    "company": "东莞市德亨五金制品有限公司",
                    "is_group": 0,
                }
            ).insert(ignore_permissions=True)

    # 4. Warehouses (实体仓 + 高频外协虚仓)
    parent_wh = "All Warehouses - DH"
    for wh_name in [
        "原料仓",
        "一楼机加在制仓",
        "三楼打磨在制仓",
        "成品仓",
        "不良隔离仓",
        "委外-万景通电镀加工",
        "委外-金艺CNC加工",
        "委外-创达激光烧焊",
        "委外-钟俊元打磨加工",
    ]:
        if not frappe.db.exists("Warehouse", f"{wh_name} - DH"):
            frappe.get_doc(
                {
                    "doctype": "Warehouse",
                    "warehouse_name": wh_name,
                    "parent_warehouse": parent_wh,
                    "company": "东莞市德亨五金制品有限公司",
                }
            ).insert(ignore_permissions=True)

    # Ensure leaf groups exist
    if not frappe.db.exists("Supplier Group", "外协与原料供应商"):
        frappe.get_doc({"doctype": "Supplier Group", "supplier_group_name": "外协与原料供应商", "parent_supplier_group": "All Supplier Groups", "is_group": 0}).insert(ignore_permissions=True)
    if not frappe.db.exists("Customer Group", "五金外贸客户"):
        frappe.get_doc({"doctype": "Customer Group", "customer_group_name": "五金外贸客户", "parent_customer_group": "All Customer Groups", "is_group": 0}).insert(ignore_permissions=True)
    if not frappe.db.exists("Territory", "全球出口市场"):
        frappe.get_doc({"doctype": "Territory", "territory_name": "全球出口市场", "parent_territory": "All Territories", "is_group": 0}).insert(ignore_permissions=True)
    if not frappe.db.exists("Item Group", "五金配件成品"):
        frappe.get_doc({"doctype": "Item Group", "item_group_name": "五金配件成品", "parent_item_group": "All Item Groups", "is_group": 0}).insert(ignore_permissions=True)

    # 5. Suppliers (2025 真实核心外协与原料大户)
    for s_name in [
        "万景通电镀加工",
        "金艺CNC加工",
        "钟俊元打磨加工",
        "日升抛光加工",
        "创达激光烧焊",
        "明远电镀加工",
        "硕讯磨光加工",
        "博弋原材料",
        "诚晋金属原材料",
        "奇点外购产品",
        "众禾外购产品",
    ]:
        if not frappe.db.exists("Supplier", s_name):
            frappe.get_doc(
                {
                    "doctype": "Supplier",
                    "supplier_name": s_name,
                    "supplier_group": "外协与原料供应商",
                }
            ).insert(ignore_permissions=True)

    # 6. Customers (真实客户代码)
    for c_name in [
        "客户-233(欧洲轻奢品牌)",
        "客户-237(皮具采购代理)",
        "客户-EJ(北美奢侈品配件)",
        "客户-505(无铅铜专线)",
        "客户-502于绘",
        "德亨公模通用库",
    ]:
        if not frappe.db.exists("Customer", c_name):
            frappe.get_doc(
                {
                    "doctype": "Customer",
                    "customer_name": c_name,
                    "customer_group": "五金外贸客户",
                    "territory": "全球出口市场",
                }
            ).insert(ignore_permissions=True)

    # 7. Items (成品 + 原材料)
    items = [
        ("DH00159", "P1-115脚钉 (F9038=F1613粗链振纹)", "五金配件成品", 18.5),
        ("DH00307", "AT143肩带扣 (F1575=F1414振纹古金+发黑)", "五金配件成品", 47.0),
        ("DM070", "15MM单管磁扣 (OKZ把金色)", "五金配件成品", 13.0),
        ("DH00241", "蝴蝶扣 (钢色/真金色电镀)", "五金配件成品", 42.0),
        ("DH00274", "无铅铜介子 (18K金色)", "五金配件成品", 24.0),
        ("RM-CU-C3604", "无铅黄铜棒材", "五金配件成品", 65.0),
        ("RM-SS-304", "304不锈钢板材", "五金配件成品", 48.0),
    ]
    for code, name, grp, rate in items:
        if not frappe.db.exists("Item", code):
            frappe.get_doc(
                {
                    "doctype": "Item",
                    "item_code": code,
                    "item_name": name,
                    "item_group": grp,
                    "stock_uom": "Nos",
                    "is_stock_item": 1,
                    "standard_rate": rate,
                }
            ).insert(ignore_permissions=True)

    # 8. Sample Projects (开发项目)
    for prj_name, cust in [
        ("DM070 15MM单管磁扣打样封样项目", "客户-237(皮具采购代理)"),
        ("DH00307 AT143肩带扣量产项目", "客户-233(欧洲轻奢品牌)"),
        ("DH00241 蝴蝶扣出口升级项目", "客户-EJ(北美奢侈品配件)"),
    ]:
        if not frappe.db.exists("Project", {"project_name": prj_name}):
            frappe.get_doc(
                {
                    "doctype": "Project",
                    "project_name": prj_name,
                    "company": "东莞市德亨五金制品有限公司",
                    "customer": cust,
                    "status": "Open",
                }
            ).insert(ignore_permissions=True)

    # 9. Sample Sales Orders (对齐《生产周计划》)
    if frappe.db.count("Sales Order") == 0:
        for cust, item_code, qty, rate, ddate in [
            ("客户-233(欧洲轻奢品牌)", "DH00159", 1000, 18.5, "2026-08-05"),
            ("客户-EJ(北美奢侈品配件)", "DH00241", 2238, 42.0, "2026-09-07"),
            ("客户-237(皮具采购代理)", "DM070", 6000, 13.0, "2026-08-29"),
        ]:
            so = frappe.get_doc(
                {
                    "doctype": "Sales Order",
                    "company": "东莞市德亨五金制品有限公司",
                    "customer": cust,
                    "transaction_date": "2026-07-15",
                    "delivery_date": ddate,
                    "items": [
                        {
                            "item_code": item_code,
                            "qty": qty,
                            "rate": rate,
                            "delivery_date": ddate,
                            "warehouse": "成品仓 - DH",
                        }
                    ],
                }
            )
            so.insert(ignore_permissions=True)
            so.submit()

    # 10. Sample Purchase Orders (原料与委外采购)
    if frappe.db.count("Purchase Order") == 0:
        po = frappe.get_doc(
            {
                "doctype": "Purchase Order",
                "company": "东莞市德亨五金制品有限公司",
                "supplier": "博弋原材料",
                "transaction_date": "2026-09-01",
                "schedule_date": "2026-09-10",
                "items": [
                    {
                        "item_code": "RM-CU-C3604",
                        "qty": 800,
                        "rate": 65.0,
                        "schedule_date": "2026-09-10",
                        "warehouse": "原料仓 - DH",
                    }
                ],
            }
        )
        po.insert(ignore_permissions=True)
        po.submit()

    frappe.db.commit()
    print("DEHENG_ERPNEXT_BOOTSTRAP_SUCCESS")
