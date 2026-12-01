#!/usr/bin/env python3
"""
德亨五金 + 德瑞斯 ERPNext 初始基础数据导入脚本（幂等、支持 --dry-run）

导入范围（基于德亨 2025 财务分析表与《其它客户生产周计划》真实数据）：
1. 双主体 Company：东莞市德亨五金制品有限公司（生产）、德瑞斯（外贸）
2. 成本中心 Cost Center：铜事业部、不锈钢事业部、总经办后勤公共
3. 核心仓库与高频外协虚仓 Warehouse
4. 重点外协厂 Supplier（2025年加工费大户：电镀/打磨/CNC/烧焊/蚀刻）
5. 样本客户 Customer（带独占保密隔离标记）与色板 Surface Spec

用法：
  python3 scripts/seed_deheng_master_data.py --dry-run
  python3 scripts/seed_deheng_master_data.py
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ERP_URL = os.getenv("ERPNEXT_BASE_URL", "http://localhost:8080").rstrip("/")
API_KEY = os.getenv("ERPNEXT_API_KEY", "")
API_SECRET = os.getenv("ERPNEXT_API_SECRET", "")

COMPANIES = [
    {"company_name": "东莞市德亨五金制品有限公司", "abbr": "DH", "default_currency": "CNY", "country": "China"},
    {"company_name": "德瑞斯外贸", "abbr": "DRS", "default_currency": "USD", "country": "China"},
]

COST_CENTERS = [
    {"cost_center_name": "铜事业部", "company": "东莞市德亨五金制品有限公司", "is_group": 0},
    {"cost_center_name": "不锈钢事业部", "company": "东莞市德亨五金制品有限公司", "is_group": 0},
    {"cost_center_name": "总经办后勤公共", "company": "东莞市德亨五金制品有限公司", "is_group": 0},
]

WAREHOUSES = [
    "原料仓",
    "一楼机加在制仓",
    "三楼打磨在制仓",
    "成品仓",
    "不良隔离仓",
    "废品仓",
    "委外-万景通电镀加工",
    "委外-金艺CNC加工",
    "委外-钟俊元打磨加工",
    "委外-日升抛光加工",
    "委外-创达激光烧焊",
    "委外-通用外协仓",
]

TOP_SUPPLIERS = [
    # 电镀类
    ("万景通电镀加工", "电镀"),
    ("明远电镀加工", "电镀"),
    ("世博电镀加工", "电镀"),
    ("德利达电镀加工", "电镀"),
    ("薪意电镀加工", "电镀"),
    ("赢心电镀加工", "电镀"),
    ("长合电镀加工", "电镀"),
    ("卓运电镀", "电镀"),
    # 磨光/抛光/打磨类
    ("钟俊元打磨加工", "磨光/抛光"),
    ("日升抛光加工", "磨光/抛光"),
    ("硕讯磨光加工", "磨光/抛光"),
    ("隆盛源磨光加工", "磨光/抛光"),
    ("融达磨光加工", "磨光/抛光"),
    ("弘盛磨光加工", "磨光/抛光"),
    ("鑫亮电抛加工", "电抛"),
    # CNC/线割/烧焊/蚀刻类
    ("金艺CNC加工", "CNC"),
    ("晋科激光蚀刻", "激光/蚀刻"),
    ("科胜线割热处理", "其他"),
    ("利濠腐蚀加工", "激光/蚀刻"),
    ("金利达电火花", "其他"),
    ("创达激光烧焊", "烧焊"),
    ("劲龙光纤切割", "激光/蚀刻"),
]

CUSTOMERS = [
    ("233", "客户-233", "独占不可复用"),
    ("237", "客户-237", "独占不可复用"),
    ("241", "客户-241", "独占不可复用"),
    ("502于绘", "客户-502于绘", "独占不可复用"),
    ("EJ", "客户-EJ", "独占不可复用"),
    ("505", "客户-505", "独占不可复用"),
    ("瑞丰源", "客户-瑞丰源", "独占不可复用"),
    ("PUBLIC", "德亨公模通用客户", "公模可复用"),
]

SURFACE_SPECS = [
    ("F1575=F1414", "振纹古金+发黑", "待确认"),
    ("F1576=F1415", "振纹古银色+发黑", "待确认"),
    ("F1642", "黑金（振纹黑金+螺丝杆抹黑油）", "待确认"),
    ("F9038=F1613", "粗链振纹（电镀厂电镀）", "待确认"),
    ("F1577", "磨光胚", "待确认"),
    ("PVD-BLK", "PVD黑色", "待确认"),
    ("18K-LF", "18K金色/无铅铜", "待确认"),
]


def ensure_doc(headers: dict, doctype: str, name_field: str, payload: dict, dry_run: bool) -> None:
    target = payload[name_field]
    if dry_run:
        print(f"[DRY-RUN] Ensure {doctype}: {target}")
        return

    quoted_dt = urllib.parse.quote(doctype)
    quoted_target = urllib.parse.quote(target)
    get_req = urllib.request.Request(f"{ERP_URL}/api/resource/{quoted_dt}/{quoted_target}", headers=headers, method="GET")
    try:
        with urllib.request.urlopen(get_req, timeout=20) as resp:
            if resp.status == 200:
                print(f"[SKIP] {doctype} 已存在: {target}")
                return
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f"[WARN] 查询 {doctype} ({target}) 异常: {e.code}")

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    post_req = urllib.request.Request(
        f"{ERP_URL}/api/resource/{quoted_dt}", data=data, headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(post_req, timeout=20) as resp:
            print(f"[CREATED] {doctype}: {target} (HTTP {resp.status})")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")[:200]
        print(f"[WARN] {doctype} ({target}) 创建失败: {e.code} {body}")


def main() -> None:
    parser = argparse.ArgumentParser(description="导入德亨/德瑞斯初始基础数据到 ERPNext")
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不写入 ERPNext")
    args = parser.parse_args()

    if not args.dry_run and (not API_KEY or not API_SECRET):
        print("错误：非 dry-run 模式必须设置 ERPNEXT_API_KEY 与 ERPNEXT_API_SECRET 环境变量。", file=sys.stderr)
        sys.exit(1)

    headers = {
        "Authorization": f"token {API_KEY}:{API_SECRET}",
        "Content-Type": "application/json",
    }

    for c in COMPANIES:
        ensure_doc(headers, "Company", "company_name", c, args.dry_run)

    for cc in COST_CENTERS:
        ensure_doc(
            headers,
            "Cost Center",
            "cost_center_name",
            {**cc, "parent_cost_center": "东莞市德亨五金制品有限公司 - DH"},
            args.dry_run,
        )

    for wh in WAREHOUSES:
        ensure_doc(
            headers,
            "Warehouse",
            "warehouse_name",
            {"warehouse_name": wh, "company": "东莞市德亨五金制品有限公司"},
            args.dry_run,
        )

    for s_name, proc in TOP_SUPPLIERS:
        ensure_doc(
            headers,
            "Supplier",
            "supplier_name",
            {
                "supplier_name": s_name,
                "supplier_group": "All Supplier Groups",
                "custom_vendor_process": proc,
            },
            args.dry_run,
        )

    for code, cname, ip_level in CUSTOMERS:
        ensure_doc(
            headers,
            "Customer",
            "customer_name",
            {
                "customer_name": cname,
                "customer_group": "All Customer Groups",
                "territory": "All Territories",
                "custom_customer_code": code,
                "custom_ip_isolation": ip_level,
            },
            args.dry_run,
        )

    for color_code, desc, scope in SURFACE_SPECS:
        ensure_doc(
            headers,
            "Surface Spec",
            "color_code",
            {
                "color_code": color_code,
                "finish_desc": desc,
                "approval_scope": scope,
            },
            args.dry_run,
        )

    print("基础数据导入流程完成。")


if __name__ == "__main__":
    main()
