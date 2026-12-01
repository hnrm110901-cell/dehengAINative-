"""
离线核心单元测试套件（用于 GitHub Actions CI 与本地零依赖回归）：
覆盖企微 WXBizMsgCrypt 加解密/验签、Vision OCR 别名归一化与防幻觉拦截、
以及 P03 三种畸形对账单（合并单元格 .xlsx / GBK .csv / HTML 伪装 .xls）解析。
"""

import base64
import io
import sys
import unittest
from pathlib import Path
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "ai_gateway"))

from app.reconcile_parser import parse_vendor_statement_file
from app.vision_ocr import _apply_clarification_gate, parse_note_offline
from app.wecom_crypto import WXBizMsgCrypt, WeComCryptError


class TestWeComCrypto(unittest.TestCase):
    def setUp(self):
        aes_key = base64.b64encode(b"1234567890abcdef1234567890abcdef").decode().rstrip("=")
        self.crypt = WXBizMsgCrypt(token="ci_token", encoding_aes_key=aes_key, receive_id="ww_deheng_ci")

    def test_verify_url_and_tamper_rejection(self):
        ts, nonce = "1733060000", "123456"
        enc = self.crypt.encrypt_raw("hello_deheng")
        sig = self.crypt.calc_signature(ts, nonce, enc)
        self.assertEqual(self.crypt.verify_url(sig, ts, nonce, enc), "hello_deheng")
        with self.assertRaises(WeComCryptError):
            self.crypt.verify_url("invalid_sig", ts, nonce, enc)

    def test_xml_template_card_decrypt(self):
        ts, nonce = "1733060001", "654321"
        raw_xml = (
            "<xml><FromUserName><![CDATA[liu_xy]]></FromUserName>"
            "<Event><![CDATA[template_card_event]]></Event>"
            "<EventKey><![CDATA[APPROVE::AIT-2026-00001]]></EventKey></xml>"
        )
        enc = self.crypt.encrypt_raw(raw_xml)
        sig = self.crypt.calc_signature(ts, nonce, enc)
        parsed = self.crypt.decrypt_xml_message(f"<xml><Encrypt><![CDATA[{enc}]]></Encrypt></xml>", sig, ts, nonce)
        self.assertEqual(parsed["EventKey"], "APPROVE::AIT-2026-00001")
        self.assertEqual(parsed["FromUserName"], "liu_xy")


class TestOCRNormalizationAndClarification(unittest.TestCase):
    def test_missing_fields_blocked(self):
        parsed = _apply_clarification_gate(parse_note_offline("发了一批扣身去电镀"))
        self.assertTrue(parsed["needs_clarification"])
        self.assertIn("qty", parsed["missing_fields"])
        self.assertIn("sales_order", parsed["missing_fields"])

    def test_supplier_name_does_not_override_process(self):
        note = "PO SAL-ORD-2026-00001 DH00159 发出 万景通电镀加工 打磨 120件 单价1.6"
        parsed = _apply_clarification_gate(parse_note_offline(note))
        self.assertFalse(parsed["needs_clarification"])
        self.assertEqual(parsed["supplier"], "万景通电镀加工")
        self.assertEqual(parsed["process_type"], "磨光/抛光")
        self.assertEqual(parsed["qty"], 120.0)


class TestMalformedVendorStatementParser(unittest.TestCase):
    def test_merged_xlsx_statement(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["外协对账单抬头"])
        ws.append(["订单号", "产品编号", "对账数量", "加工单价", "金额"])
        ws.append(["PO-001", "DH00159", "1,000件", "¥2.0", "¥2,000"])
        ws.append([None, "DH00159", "200", "2.0", "400"])
        ws.merge_cells("A3:A4")
        ws.append(["合计", "", "1200", "", "2400"])
        buf = io.BytesIO()
        wb.save(buf)

        res = parse_vendor_statement_file(buf.getvalue(), "merged.xlsx")
        self.assertEqual(res["detected_format"], "xlsx")
        self.assertEqual(len(res["rows"]), 2)
        self.assertEqual(res["rows"][1].sales_order, "PO-001")
        self.assertEqual(res["rows"][0].billed_qty, 1000.0)

    def test_gbk_csv_statement(self):
        raw = "抬头\r\nPO号,料号,送货数量,单价,小计\r\nPO-002,DH00241,350,￥1.5,￥525\r\n总计,,350,,525\r\n".encode("gbk")
        res = parse_vendor_statement_file(raw, "gbk.csv")
        self.assertEqual(res["detected_format"], "csv_or_tsv")
        self.assertEqual(len(res["rows"]), 1)
        self.assertEqual(res["rows"][0].billed_qty, 350.0)

    def test_html_disguised_as_xls(self):
        raw = (
            "<html><body><table><tr><th>销售订单</th><th>品号</th><th>数量</th><th>单价</th><th>金额</th></tr>"
            "<tr><td>PO-003</td><td>DH00159</td><td>500</td><td>2.2</td><td>1100</td></tr></table></body></html>"
        ).encode("utf-8")
        res = parse_vendor_statement_file(raw, "fake.xls")
        self.assertEqual(res["detected_format"], "html_table_as_xls")
        self.assertEqual(len(res["rows"]), 1)
        self.assertEqual(res["rows"][0].billed_qty, 500.0)


if __name__ == "__main__":
    unittest.main()
