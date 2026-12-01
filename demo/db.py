import json
import os
import sqlite3
import uuid
from datetime import datetime
from typing import Any

DB_PATH = os.path.join(os.path.dirname(__file__), "deheng_real_erp.db")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def default_state() -> dict[str, Any]:
    return {
        "customers": [
            {"code": "233", "name": "客户-233（欧洲轻奢箱包品牌）", "role": "品牌方", "currency": "EUR", "terms": "月结30天", "ip": "独占不可复用", "total_rev": 2480000},
            {"code": "237", "name": "客户-237（高端皮具采购代理）", "role": "采购代理", "currency": "USD", "terms": "30%定金+出货前付清", "ip": "独占不可复用", "total_rev": 1860000},
            {"code": "EJ", "name": "客户-EJ（北美奢侈品配件）", "role": "品牌方", "currency": "USD", "terms": "月结45天", "ip": "独占不可复用", "total_rev": 3120000},
            {"code": "505", "name": "客户-505（无铅铜五金专线）", "role": "箱包厂", "currency": "USD", "terms": "月结30天", "ip": "独占不可复用", "total_rev": 940000},
            {"code": "502于绘", "name": "客户-502于绘（国内高端定制）", "role": "品牌方", "currency": "CNY", "terms": "月结30天", "ip": "独占不可复用", "total_rev": 680000},
            {"code": "PUBLIC", "name": "德亨公模通用客户库", "role": "公模复用", "currency": "USD", "terms": "现结", "ip": "公模可复用", "total_rev": 1120000},
        ],
        "quotes": [
            {"id": "SAL-QTN-2026-081", "customer_code": "233", "company": "德瑞斯外贸", "item_code": "DH00350", "item_name": "复古马衔扣", "surface": "F1575=F1414 振纹古金", "qty": 3000, "unit_price": 26.5, "est_margin": 22.4, "status": "已审批待转单"},
            {"id": "SAL-QTN-2026-082", "customer_code": "505", "company": "德瑞斯外贸", "item_code": "DH00290", "item_name": "无铅铜D扣", "surface": "18K 金色 / 无铅铜", "qty": 2000, "unit_price": 18.0, "est_margin": 16.8, "status": "草稿(待财务联审)"},
        ],
        "samples": [
            {"id": "SMP-2026-041", "customer": "237", "product": "DM070 15MM单管磁扣", "tracking": "DHL-88291042", "rev": "V2.1", "feedback": "客户认可外观颜色，但磁力与耐盐雾未测（不可当量产批准）"},
            {"id": "SMP-2026-042", "customer": "EJ", "product": "DH00241 蝴蝶扣", "tracking": "SF-102938471", "rev": "V1.2", "feedback": "客户已签字全范围量产封样（含 REACH 无镍报告）"},
        ],
        "projects": [
            {"id": "PRJ-2026-019", "customer_code": "237", "product": "DM070 15MM单管磁扣", "rev": "V2.1", "surface": "OKZ把金色", "rounds": "第2轮打样", "seal": "仅外观确认", "stage": "待客户全范围封样", "dev_cost": 28500},
            {"id": "PRJ-2026-022", "customer_code": "233", "product": "DH00307 AT143肩带扣", "rev": "V3.0", "surface": "F1575=F1414", "rounds": "第3轮通过", "seal": "全范围量产封样", "stage": "已转量产", "dev_cost": 41200},
            {"id": "PRJ-2026-025", "customer_code": "EJ", "product": "DH00241 蝴蝶扣(升级版)", "rev": "V1.2", "surface": "钢色 / 真金色电镀", "rounds": "第1轮试模", "seal": "待确认", "stage": "开模/试模中", "dev_cost": 36800},
        ],
        "molds": [
            {"mold_no": "MLD-DH00307-A", "product": "DH00307 AT143肩带扣", "customer": "233", "ownership": "客户所有(独占)", "fee_status": "已收全款", "status": "量产在用", "cost": 32000},
            {"mold_no": "MLD-DM070-B", "product": "DM070 单管磁扣", "customer": "237", "ownership": "德亨所有(公模)", "fee_status": "随量产单摊销", "status": "修模中", "cost": 18500},
            {"mold_no": "MLD-DH00241-C", "product": "DH00241 蝴蝶扣", "customer": "EJ", "ownership": "客户所有(独占)", "fee_status": "未收(待催收)", "status": "试模中", "cost": 26400},
        ],
        "ecos": [
            {
                "eco_id": "ECO-2026-018", "product": "DM070 15MM单管磁扣 (PO1000608)", "rev_change": "V2.0 → V2.1",
                "owner": "夏金涛(钢工程主管)", "reason": "磁力增强 + 改无镍电镀（旧版壳体禁止再发外电镀）",
                "acks": [
                    {"role": "三楼打磨(刘学勇)", "acked": True},
                    {"role": "外协/创达烧焊", "acked": True},
                    {"role": "外协/万景通电镀", "acked": False},
                    {"role": "品检(韦连切)", "acked": False},
                ],
            },
            {
                "eco_id": "ECO-2026-014", "product": "DH00307 AT143肩带扣 (P0489)", "rev_change": "V2.0 → V3.0",
                "owner": "龙志军(铜工程主管)", "reason": "扣身壁厚+0.3mm，色板锁定 F1575=F1414",
                "acks": [
                    {"role": "一楼机加(李永秀)", "acked": True},
                    {"role": "三楼打磨(刘学勇)", "acked": True},
                    {"role": "品检(陈巧玲)", "acked": True},
                ],
            },
        ],
        "purchasing": [
            {"po_id": "PUR-ORD-2026-112", "vendor": "博弋原材料 (铜材)", "sku": "RM-CU-C3604", "item_name": "无铅黄铜棒材 (kg)", "qty": 800, "amount": 52000, "due_date": "2026-09-10", "status": "已下单待到货"},
            {"po_id": "PUR-ORD-2026-115", "vendor": "诚晋金属原材料 (不锈钢)", "sku": "RM-SS-304", "item_name": "304 不锈钢板材 (kg)", "qty": 600, "amount": 28800, "due_date": "2026-09-09", "status": "已下单待到货"},
            {"po_id": "PUR-ORD-2026-118", "vendor": "奇点外购产品 (毛胚)", "sku": "COMP-DH00241-B", "item_name": "蝴蝶扣底片毛胚 (件)", "qty": 3000, "amount": 19500, "due_date": "2026-09-06", "status": "已收货待IQC"},
        ],
        "quality": [
            {"qc_id": "QC-2026-0901", "type": "外协电镀回收检", "ref": "P09055 / DH00159 脚钉", "party": "万景通电镀加工", "rsl": "REACH 镍释放 Entry 27", "qty": 500, "status": "待品检判定", "po_no": "P09055", "item_code": "DH00159"},
            {"qc_id": "QC-2026-0902", "type": "来料检验 (IQC)", "ref": "PUR-ORD-2026-118 / 蝴蝶扣底片毛胚", "party": "奇点外购产品 (毛胚)", "rsl": "304 材质光谱核验", "qty": 3000, "status": "待品检判定", "po_no": "PO125301", "item_code": "COMP-DH00241-B"},
            {"qc_id": "QC-2026-0903", "type": "成品出货放行 (H08)", "ref": "PO125301 / DH00241 蝴蝶扣", "party": "不锈钢事业部", "rsl": "AFIRM RSL V2026", "qty": 2238, "status": "待品检判定", "po_no": "PO125301", "item_code": "DH00241"},
        ],
        "suppliers": [
            {"supplier_name": "万景通电镀加工", "process_type": "电镀", "received_qty_30d": 8200, "defect_qty_30d": 540, "defect_rate_30d": 6.18, "wip_in_hand_qty": 1950, "monthly_billed_amount": 128400},
            {"supplier_name": "金艺CNC加工", "process_type": "CNC", "received_qty_30d": 6400, "defect_qty_30d": 110, "defect_rate_30d": 1.69, "wip_in_hand_qty": 860, "monthly_billed_amount": 190580},
            {"supplier_name": "钟俊元打磨加工", "process_type": "磨光/抛光", "received_qty_30d": 5100, "defect_qty_30d": 215, "defect_rate_30d": 4.05, "wip_in_hand_qty": 1120, "monthly_billed_amount": 96400},
            {"supplier_name": "日升抛光加工", "process_type": "磨光/抛光", "received_qty_30d": 7300, "defect_qty_30d": 180, "defect_rate_30d": 2.41, "wip_in_hand_qty": 940, "monthly_billed_amount": 82409},
            {"supplier_name": "创达激光烧焊", "process_type": "烧焊", "received_qty_30d": 4200, "defect_qty_30d": 195, "defect_rate_30d": 4.44, "wip_in_hand_qty": 1539, "monthly_billed_amount": 54200},
            {"supplier_name": "明远电镀加工", "process_type": "电镀", "received_qty_30d": 3800, "defect_qty_30d": 310, "defect_rate_30d": 7.54, "wip_in_hand_qty": 1407, "monthly_billed_amount": 68900},
        ],
        "orders": [
            {"company": "德瑞斯外贸", "cost_center": "不锈钢事业部", "customer_code": "233", "order_date": "2026-07-10", "po_no": "P09055", "item_code": "DH00159", "item_name": "P1-115脚钉", "finish_desc": "F9038=F1613 粗链振纹", "approval_scope": "全范围量产封样", "order_qty": 1000, "delivered_qty": 931, "promised_date": "2026-08-05", "stage": "电镀", "progress_text": "9月5日 脚钉发出万景通电镀加工 69", "quoted_revenue_cny": 18500, "actual_cost_cny": 15200, "paid_cny": 12000, "h08_released": True},
            {"company": "德瑞斯外贸", "cost_center": "铜事业部", "customer_code": "233", "order_date": "2026-06-22", "po_no": "P0489", "item_code": "DH00307", "item_name": "AT143肩带扣", "finish_desc": "F1575=F1414 振纹古金+发黑", "approval_scope": "全范围量产封样", "order_qty": 910, "delivered_qty": 50, "promised_date": "2026-09-08", "stage": "三楼", "progress_text": "转动件在三楼3400 / 9月4日 C扣已回电抛3778", "quoted_revenue_cny": 42800, "actual_cost_cny": 39600, "paid_cny": 12840, "h08_released": True},
            {"company": "德瑞斯外贸", "cost_center": "铜事业部", "customer_code": "233", "order_date": "2026-06-30", "po_no": "P0514", "item_code": "DH00283", "item_name": "AT144肩带扣", "finish_desc": "F1575=F1414 振纹古金+发黑", "approval_scope": "全范围量产封样", "order_qty": 500, "delivered_qty": 0, "promised_date": "2026-08-31", "stage": "一楼", "progress_text": "8月31日 已电镀回325(不良) / 9月3日 C扣550 / 螺丝下单—楼550", "quoted_revenue_cny": 26000, "actual_cost_cny": 27400, "paid_cny": 0, "h08_released": False},
            {"company": "德瑞斯外贸", "cost_center": "不锈钢事业部", "customer_code": "237", "order_date": "2026-07-15", "po_no": "PO1000608", "item_code": "DM070", "item_name": "15MM单管磁扣", "finish_desc": "OKZ 把金色（磨光胚待确认）", "approval_scope": "仅外观确认", "order_qty": 6000, "delivered_qty": 0, "promised_date": "2026-08-29", "stage": "电镀", "progress_text": "9月2日 壳发电镀7700 / 创达烧焊3200", "quoted_revenue_cny": 78000, "actual_cost_cny": 69500, "paid_cny": 23400, "h08_released": False},
            {"company": "德瑞斯外贸", "cost_center": "不锈钢事业部", "customer_code": "EJ", "order_date": "2026-07-11", "po_no": "PO125301", "item_code": "DH00241", "item_name": "蝴蝶扣", "finish_desc": "钢色 / 真金色电镀", "approval_scope": "全范围量产封样", "order_qty": 2238, "delivered_qty": 0, "promised_date": "2026-09-07", "stage": "三楼", "progress_text": "9月2日 底片发电镀1126 / 9月5日 面板+底座发创达烧焊525", "quoted_revenue_cny": 94000, "actual_cost_cny": 81200, "paid_cny": 28200, "h08_released": False},
            {"company": "东莞市德亨五金制品有限公司", "cost_center": "铜事业部", "customer_code": "505", "order_date": "2026-07-30", "po_no": "20260730001", "item_code": "DH00274", "item_name": "介子", "finish_desc": "18K 金色 / 无铅铜", "approval_scope": "全范围量产封样", "order_qty": 1316, "delivered_qty": 0, "promised_date": "2026-08-25", "stage": "外协", "progress_text": "9月3日 退明远电镀返电1407 / 电镀成品100", "quoted_revenue_cny": 31500, "actual_cost_cny": 34200, "paid_cny": 0, "h08_released": False},
        ],
        "inventory": [
            {"sku": "RM-CU-C3604", "name": "无铅黄铜棒材 (kg)", "type": "原材料", "warehouse": "原料仓", "rev": "标准料", "qty": 1420, "safety": 1000, "status": "正常"},
            {"sku": "RM-SS-304", "name": "304 不锈钢板材 (kg)", "type": "原材料", "warehouse": "原料仓", "rev": "标准料", "qty": 680, "safety": 800, "status": "低于安全库存"},
            {"sku": "COMP-DH00241-B", "name": "蝴蝶扣底片毛胚 (件)", "type": "子件在制", "warehouse": "一楼机加在制仓", "rev": "V1.2", "qty": 2450, "safety": 500, "status": "正常"},
            {"sku": "DH00159", "name": "P1-115脚钉成品 (件)", "type": "成品", "warehouse": "成品仓", "rev": "V2.0", "qty": 420, "safety": 100, "status": "正常"},
            {"sku": "DH00241", "name": "蝴蝶扣成品 (件)", "type": "成品", "warehouse": "成品仓", "rev": "V1.2", "qty": 1650, "safety": 300, "status": "正常"},
            {"sku": "DH00283-OLD", "name": "AT144肩带扣旧版毛胚 (件)", "type": "呆滞/旧版", "warehouse": "不良隔离仓", "rev": "V1.0(作废)", "qty": 325, "safety": 0, "status": "旧版隔离"},
        ],
        "flows": [
            {"flow_id": "QSF-2026-00101", "po_no": "P09055", "item_code": "DH00159", "component_item": "P1-115脚钉", "supplier": "万景通电镀加工", "process_type": "电镀", "direction": "收回", "qty": 880, "unit_price": 1.8, "linked_stock_entry": "MAT-STE-2026-00412"},
            {"flow_id": "QSF-2026-00102", "po_no": "PO1000608", "item_code": "DM070", "component_item": "磁扣壳体", "supplier": "万景通电镀加工", "process_type": "电镀", "direction": "收回", "qty": 3200, "unit_price": 1.2, "linked_stock_entry": "MAT-STE-2026-00418"},
            {"flow_id": "QSF-2026-00104", "po_no": "20260730001", "item_code": "DH00274", "component_item": "无铅铜介子", "supplier": "明远电镀加工", "process_type": "电镀", "direction": "收回", "qty": 100, "unit_price": 2.2, "linked_stock_entry": "MAT-STE-2026-00409"},
        ],
        "reworks": [
            {"rework_id": "RSR-2026-00031", "po_no": "P0514", "component_item": "AT144肩带扣", "supplier": "万景通电镀加工", "defect_qty": 325, "disposition": "退电镀厂脱电", "deduction_amount": 1625},
            {"rework_id": "RSR-2026-00032", "po_no": "20260730001", "component_item": "无铅铜介子", "supplier": "明远电镀加工", "defect_qty": 1407, "disposition": "退外协返电", "deduction_amount": 4221},
        ],
        "hr_skills": [
            {"name": "何晓君", "dept": "铜事业部", "role": "1F CNC 师傅", "skills": "CNC 编程/调机（实操认证有效）", "status": "可排产"},
            {"name": "梁日旺", "dept": "铜事业部", "role": "冲床组长", "skills": "高速冲床换模/安全操作（实操有效）", "status": "可排产"},
            {"name": "郑铁生", "dept": "铜事业部", "role": "烧焊师傅", "skills": "精密激光/氩弧烧焊（实操有效）", "status": "可排产"},
            {"name": "郭腾飞", "dept": "不锈钢事业部", "role": "磨光组长", "skills": "镜面抛光/3F 打磨带教（实操有效）", "status": "可排产"},
            {"name": "黎春志", "dept": "不锈钢事业部", "role": "3F 普工(新入职)", "skills": "仅通过安全笔试（未获抛光实操认证）", "status": "限辅助工位"},
        ],
        "hr_anomalies": [
            {"id": "PAY-ANOM-01", "emp": "周东明 (3F打磨)", "issue": "9月4日 下班漏打卡，但当日计件报工 420 件（不可直接按旷工扣薪）", "status": "待主管复核/员工申诉"},
            {"id": "PAY-ANOM-02", "emp": "满兴刚 (3F打磨)", "issue": "PO125301 返工打磨 120 件与良品计件重复录入，差异 ¥216", "status": "待主管复核/员工申诉"},
        ],
        "hr_offboards": [
            {"id": "OFF-2026-03", "emp": "前跟单员(匿名-E042)", "dept": "业务部", "assets": "ERPNext 账号 + 企微外部客户群 + 客户 233/EJ 图纸只读目录", "status": "待回收权限"},
        ],
        "audits": [
            {"audit_id": "AIT-2026-00088", "created_at": "2026-09-04 16:42", "agent_id": "AG-MFG", "auth_level": "L2", "wecom_user": "石红兵(外协)", "raw_input": "拍照送货单：万景通电镀回 P09055 脚钉 880 个", "approval_status": "已批准执行", "target_doctype": "Quick Subcontract Flow", "target_docname": "QSF-2026-00101"},
            {"audit_id": "AIT-2026-00089", "created_at": "2026-09-05 10:15", "agent_id": "AG-FIN", "auth_level": "L0", "wecom_user": "黄俏珍(财务)", "raw_input": "核对明远电镀 9 月账单与返电扣款", "approval_status": "已批准执行", "target_doctype": "Reconciliation Report", "target_docname": "REC-2026-09-MY"},
        ],
    }


def init_db(force_reset: bool = False) -> None:
    conn = get_conn()
    conn.execute("CREATE TABLE IF NOT EXISTS erp_store (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)")
    row = conn.execute("SELECT value FROM erp_store WHERE key = 'state'").fetchone()
    if force_reset or not row:
        state_json = json.dumps(default_state(), ensure_ascii=False)
        conn.execute(
            "INSERT OR REPLACE INTO erp_store (key, value, updated_at) VALUES ('state', ?, ?)",
            (state_json, datetime.now().isoformat()),
        )
    conn.commit()
    conn.close()


def read_state() -> dict[str, Any]:
    conn = get_conn()
    row = conn.execute("SELECT value FROM erp_store WHERE key = 'state'").fetchone()
    conn.close()
    if not row:
        init_db(True)
        return default_state()
    return json.loads(row["value"])


def save_state(state: dict[str, Any]) -> None:
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO erp_store (key, value, updated_at) VALUES ('state', ?, ?)",
        (json.dumps(state, ensure_ascii=False), datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def new_id(prefix: str) -> str:
    return f"{prefix}-2026-{uuid.uuid4().hex[:5].upper()}"
