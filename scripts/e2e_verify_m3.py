#!/usr/bin/env python3
"""
Milestone 3 真库与畸形样本全链路验真脚本：
1. M3-1: 企微 WXBizMsgCrypt URL 验签 + 伪造签名拦截 + 加密 XML 模板卡片事件直驱真库 ERPNext
2. M3-2: 送货单 OCR 别名归一化 + 缺项防幻觉 100% 拦截
3. M3-3: P03 三种畸形对账单（合并单元格 .xlsx / GBK+¥ .csv / HTML 伪装 .xls）解析并直连真库对账
4. M3-4: 每日 08:30 三维管理早报真库实时聚合预览
5. M3-5: 真库验证「德亨外贸形式发票 (Commercial Invoice)」Print Format 已注册
"""

import asyncio
import base64
import datetime
import io
import os
import sys
import uuid
from pathlib import Path
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "ai_gateway"))

env_file = ROOT / ".env"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

from app.briefing import build_daily_briefing_report
from app.erpnext_client import erp_client
from app.main import api_draft_subcontract, api_parse_delivery_note_photo, api_reconcile_vendor
from app.mcp_tools import ReconcileStatementInput, SubcontractDraftInput, commit_approved_subcontract_flow
from app.reconcile_parser import parse_vendor_statement_file
from app.vision_ocr import OCRParseRequest
from app.wecom_crypto import WXBizMsgCrypt, WeComCryptError


def _make_merged_xlsx(so_name: str, item_code: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["万景通电镀加工 2026年12月对账单（含合并单元格与汇总行）"])
    ws.append([])
    ws.append(["订单号", "产品编号", "对账数量", "加工单价", "金额"])
    ws.append([so_name, item_code, "1,200件", "¥2.50", "¥3,000.00"])
    ws.append([None, item_code, "300", "2.50", "750.00"])
    ws.merge_cells("A4:A5")
    ws.append(["合计", "", "1500", "", "3750.00"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_gbk_csv(so_name: str, item_code: str) -> bytes:
    text = (
        "对账单位：德亨五金\r\n"
        "PO号,料号,送货数量,单价,小计\r\n"
        f"{so_name},{item_code},450,￥1.8,￥810.0\r\n"
        "总计,,450,,810.0\r\n"
    )
    return text.encode("gbk")


def _make_html_as_xls(so_name: str, item_code: str) -> bytes:
    html = f"""
    <html><body><table>
      <tr><th colspan="5">外协月结单(HTML伪装XLS)</th></tr>
      <tr><th>销售订单</th><th>品号</th><th>数量</th><th>单价</th><th>金额</th></tr>
      <tr><td>{so_name}</td><td>{item_code}</td><td>600</td><td>2.0</td><td>1200</td></tr>
      <tr><td>合计</td><td></td><td>600</td><td></td><td>1200</td></tr>
    </table></body></html>
    """
    return html.encode("utf-8")


async def run_all() -> None:
    so_list = await erp_client.get_list("Sales Order", fields=["name"], filters=[["Sales Order", "docstatus", "=", 1]], limit=1)
    so_name = so_list[0]["name"]
    item_code = "DH00159"
    supplier = "万景通电镀加工"

    print("==> [1/5] M3-1 企微 WXBizMsgCrypt 验签 + 加密 XML 卡片审批直驱真库")
    aes_key = base64.b64encode(b"1234567890abcdef1234567890abcdef").decode().rstrip("=")
    crypt = WXBizMsgCrypt(token="deheng_token_test", encoding_aes_key=aes_key, receive_id="ww_deheng_corp")
    ts, nonce = "1733060000", "998877"
    enc_echo = crypt.encrypt_raw("echo_deheng_ok")
    sig_echo = crypt.calc_signature(ts, nonce, enc_echo)
    assert crypt.verify_url(sig_echo, ts, nonce, enc_echo) == "echo_deheng_ok"

    tampered = False
    try:
        crypt.verify_url("bad_sig", ts, nonce, enc_echo)
    except WeComCryptError:
        tampered = True
    assert tampered, "伪造签名必须被拦截"

    # 建真库 L2 草稿并通过加密 XML 回调触发入账
    draft = await api_draft_subcontract(
        SubcontractDraftInput(
            idempotency_key=f"m3-wecom-{uuid.uuid4().hex[:8]}",
            wecom_user_id="wecom_liuxy",
            sales_order=so_name,
            parent_item=item_code,
            component_item=item_code,
            supplier=supplier,
            process_type="电镀",
            direction="发出",
            qty=80,
            unit_price=2.0,
        ),
        send_card=False,
    )
    audit_name = draft["audit_log_name"]
    event_xml = (
        f"<xml><FromUserName><![CDATA[wecom_liuxy]]></FromUserName>"
        f"<MsgType><![CDATA[event]]></MsgType>"
        f"<Event><![CDATA[template_card_event]]></Event>"
        f"<EventKey><![CDATA[APPROVE::{audit_name}]]></EventKey></xml>"
    )
    enc_xml = crypt.encrypt_raw(event_xml)
    sig_xml = crypt.calc_signature(ts, nonce, enc_xml)
    envelope = f"<xml><Encrypt><![CDATA[{enc_xml}]]></Encrypt></xml>"
    decrypted = crypt.decrypt_xml_message(envelope, sig_xml, ts, nonce)
    assert decrypted["EventKey"] == f"APPROVE::{audit_name}"
    action, target_audit = decrypted["EventKey"].split("::", 1)
    assert action == "APPROVE"
    res_commit = await commit_approved_subcontract_flow(target_audit, decrypted["FromUserName"])
    assert res_commit["status"] == "committed" and res_commit["quick_subcontract_flow"]
    print(f"    OK: URL验签=PASS | 伪造拦截=PASS | 加密卡片回调入账={res_commit['quick_subcontract_flow']}")

    print("==> [2/5] M3-2 送货单 OCR 离线归一化与缺项防幻觉拦截")
    r_missing = await api_parse_delivery_note_photo(
        OCRParseRequest(
            idempotency_key=f"m3-ocr-miss-{uuid.uuid4().hex[:8]}",
            wecom_user_id="wecom_3f",
            voice_or_text_note="今天发出了一批扣身去打磨",
        )
    )
    assert r_missing["status"] == "needs_clarification" and "qty" in r_missing["missing_fields"]

    r_ok = await api_parse_delivery_note_photo(
        OCRParseRequest(
            idempotency_key=f"m3-ocr-ok-{uuid.uuid4().hex[:8]}",
            wecom_user_id="wecom_3f",
            voice_or_text_note=f"PO {so_name} {item_code} 发出 万景通电镀加工 打磨 120件 单价1.6",
        )
    )
    assert r_ok["status"] == "pending_wecom_approval"
    assert r_ok["proposed"]["process_type"] == "磨光/抛光"
    print(f"    OK: 缺项拦截={r_missing['missing_fields']} | 别名归一化(打磨->磨光/抛光)并建草稿={r_ok['audit_log_name']}")

    print("==> [3/5] M3-3 P03 三种畸形外协对账单解析 + 真库月结核对")
    p_xlsx = parse_vendor_statement_file(_make_merged_xlsx(so_name, item_code), "dec_statement.xlsx")
    assert p_xlsx["detected_format"] == "xlsx" and len(p_xlsx["rows"]) == 2
    assert p_xlsx["rows"][1].sales_order == so_name, "合并单元格应自动向下填充 PO 号"

    p_csv = parse_vendor_statement_file(_make_gbk_csv(so_name, item_code), "dec_gbk.csv")
    assert p_csv["detected_format"] == "csv_or_tsv" and len(p_csv["rows"]) == 1 and p_csv["rows"][0].billed_qty == 450.0

    p_html = parse_vendor_statement_file(_make_html_as_xls(so_name, item_code), "fake_excel.xls")
    assert p_html["detected_format"] == "html_table_as_xls" and len(p_html["rows"]) == 1 and p_html["rows"][0].billed_qty == 600.0

    month_str = datetime.date.today().strftime("%Y-%m")
    rec = await api_reconcile_vendor(
        ReconcileStatementInput(supplier=supplier, billing_month=month_str, vendor_rows=p_xlsx["rows"])
    )
    assert rec["discrepancy_count"] >= 1
    print(
        f"    OK: 合并单元格.xlsx({len(p_xlsx['rows'])}行) + GBK.csv(1行) + HTML伪装.xls(1行) 全部解析成功，真库检出差异={rec['discrepancy_count']}条"
    )

    print("==> [4/5] M3-4 每日 08:30 三维管理早报真库预览")
    brief = await build_daily_briefing_report(stale_days=3)
    assert "德亨五金 08:30" in brief["markdown"] and len(brief["top_defect_suppliers"]) >= 1
    print(
        f"    OK: 超期={brief['overdue_count']} | 滞留外协={brief['stale_subcontract_count']} | 不良Top1={brief['top_defect_suppliers'][0]['name']}({brief['top_defect_suppliers'][0]['custom_defect_rate_30d']}%)"
    )

    print("==> [5/5] M3-5 德亨/德瑞斯外贸形式发票 Print Format 真库校验")
    pfs = await erp_client.get_list(
        "Print Format",
        fields=["name", "doc_type"],
        filters=[["Print Format", "name", "=", "德亨外贸形式发票 (Commercial Invoice)"]],
        limit=1,
    )
    assert len(pfs) == 1 and pfs[0]["doc_type"] == "Sales Order", pfs
    print(f"    OK: Print Format 已注册 -> {pfs[0]['name']} ({pfs[0]['doc_type']})")

    print("\nALL_E2E_M3_CHECKS_PASSED")


if __name__ == "__main__":
    asyncio.run(run_all())
