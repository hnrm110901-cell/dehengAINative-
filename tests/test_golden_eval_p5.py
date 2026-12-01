"""
Phase 5 Golden Eval 黄金评测集（源自德亨《9月7-11日生产周计划》真实一手硬样本）：
固化 4 类高发真实车间边界，CI 每次 Push 自动评测，防止未来迭代倒退。
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "ai_gateway"))

from app.vision_ocr import _apply_clarification_gate, parse_note_offline


class TestDehengRealSampleGoldenEval(unittest.TestCase):
    def test_sample1_dual_uom_chuan_to_pcs(self):
        """真实样本 DH070：9月3底片公扣发电镀20串(4200)"""
        note = "PO1000608 DH070 发出 万景通电镀加工 电镀 20串(4200)"
        res = _apply_clarification_gate(parse_note_offline(note))
        self.assertFalse(res["needs_clarification"])
        self.assertEqual(res["source_uom"], "串")
        self.assertEqual(res["source_qty"], 20.0)
        self.assertEqual(res["qty"], 4200.0)
        self.assertTrue(any("双单位" in w for w in res["warnings"]))

    def test_sample2_meter_without_conversion_must_block(self):
        """真实样本 301636：9月5发隆盛达1000米（无条数换算，必须阻断静默1:1入账）"""
        note = "LD026-07 301636 发出 隆盛达 1000米"
        res = _apply_clarification_gate(parse_note_offline(note))
        self.assertTrue(res["needs_clarification"])
        self.assertIn("qty", res["missing_fields"])
        self.assertEqual(res["source_uom"], "米")
        self.assertEqual(res["source_qty"], 1000.0)

    def test_sample3_full_batch_defect_triggers_warning(self):
        """真实样本 DH00283：8月31已电镀回325(不良)"""
        note = "PO514 DH00283 万景通电镀加工 已电镀回325(不良)"
        res = _apply_clarification_gate(parse_note_offline(note))
        self.assertFalse(res["needs_clarification"])
        self.assertEqual(res["direction"], "收回")
        self.assertEqual(res["qty"], 325.0)
        self.assertEqual(res["defect_qty"], 325.0)
        self.assertTrue(any("补单" in w for w in res["warnings"]))

    def test_sample4_batch_pool_without_single_po(self):
        """真实样本 DH00307：多PO合批通用毛胚 C扣已回电镀3778（允许不绑单PO）"""
        note = "合批 DH00307 万景通电镀加工 电镀 已回3778件"
        res = _apply_clarification_gate(parse_note_offline(note))
        self.assertTrue(res["is_batch_pool"])
        self.assertFalse(res["needs_clarification"])
        self.assertIsNone(res["sales_order"])
        self.assertEqual(res["qty"], 3778.0)


if __name__ == "__main__":
    unittest.main()
