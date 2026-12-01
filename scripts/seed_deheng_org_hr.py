#!/usr/bin/env python3
"""
德亨五金 81 人双事业部（铜 / 不锈钢）组织架构与核心骨干档案初始化脚本（幂等可重复执行）。
直接复用 ERPNext 原生 Department / Designation / Employee，兼容后续无缝启用 Frappe HR。
"""

import frappe
from frappe.utils import today

COMPANY = "东莞市德亨五金制品有限公司"

DEPARTMENTS = [
    "铜事业部",
    "不锈钢事业部",
    "品质检验部",
    "外贸业务部",
    "内贸业务部",
    "财务部",
    "总经办",
]

DESIGNATIONS = [
    "事业部经理",
    "工程主管",
    "磨光组长",
    "品检主管",
    "外贸业务员",
    "内贸业务员",
    "财务会计",
]

CORE_EMPLOYEES = [
    {"employee_name": "龙志军", "department": "铜事业部", "designation": "工程主管", "gender": "Male"},
    {"employee_name": "刘学勇", "department": "不锈钢事业部", "designation": "事业部经理", "gender": "Male"},
    {"employee_name": "夏金涛", "department": "不锈钢事业部", "designation": "工程主管", "gender": "Male"},
    {"employee_name": "郭腾飞", "department": "不锈钢事业部", "designation": "磨光组长", "gender": "Male"},
    {"employee_name": "韦连切", "department": "品质检验部", "designation": "品检主管", "gender": "Female"},
    {"employee_name": "李霞", "department": "外贸业务部", "designation": "外贸业务员", "gender": "Female"},
    {"employee_name": "宋丽", "department": "外贸业务部", "designation": "外贸业务员", "gender": "Female"},
    {"employee_name": "包诗卉", "department": "外贸业务部", "designation": "外贸业务员", "gender": "Female"},
    {"employee_name": "黄俏珍", "department": "财务部", "designation": "财务会计", "gender": "Female"},
    {"employee_name": "章洪妹", "department": "财务部", "designation": "财务会计", "gender": "Female"},
    {"employee_name": "赵江英", "department": "财务部", "designation": "财务会计", "gender": "Female"},
]


def run():
    if not frappe.db.exists("Company", COMPANY):
        frappe.throw(f"请先初始化公司主数据：{COMPANY}")

    # 1. 创建部门（幂等）
    dept_map = {}
    root_dept = frappe.db.get_value("Department", {"company": COMPANY, "is_group": 1}, "name")
    for d_name in DEPARTMENTS:
        existing = frappe.db.get_value("Department", {"department_name": d_name, "company": COMPANY}, "name")
        if existing:
            dept_map[d_name] = existing
            continue
        doc = frappe.get_doc(
            {
                "doctype": "Department",
                "department_name": d_name,
                "company": COMPANY,
                "parent_department": root_dept,
                "is_group": 0,
            }
        ).insert(ignore_permissions=True)
        dept_map[d_name] = doc.name

    # 2. 创建岗位（幂等）
    for des in DESIGNATIONS:
        if not frappe.db.exists("Designation", des):
            frappe.get_doc({"doctype": "Designation", "designation_name": des}).insert(ignore_permissions=True)

    # 3. 确保性别主数据存在
    for g in ("Male", "Female"):
        if not frappe.db.exists("Gender", g):
            frappe.get_doc({"doctype": "Gender", "gender": g}).insert(ignore_permissions=True)

    # 4. 导入核心管理/业务/班组骨干档案（幂等）
    created_emp = 0
    for emp in CORE_EMPLOYEES:
        if frappe.db.exists("Employee", {"employee_name": emp["employee_name"], "company": COMPANY}):
            continue
        frappe.get_doc(
            {
                "doctype": "Employee",
                "first_name": emp["employee_name"],
                "employee_name": emp["employee_name"],
                "company": COMPANY,
                "department": dept_map[emp["department"]],
                "designation": emp["designation"],
                "gender": emp["gender"],
                "date_of_birth": "1990-01-01",
                "date_of_joining": today(),
                "status": "Active",
            }
        ).insert(ignore_permissions=True)
        created_emp += 1

    frappe.db.commit()
    total_emp = frappe.db.count("Employee", {"company": COMPANY, "status": "Active"})
    print(f"ORG_HR_SEED_OK: departments={len(dept_map)}, new_employees={created_emp}, total_active_employees={total_emp}")
