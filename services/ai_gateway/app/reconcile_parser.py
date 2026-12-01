from __future__ import annotations

import csv
import io
import re
from html.parser import HTMLParser
from typing import Any
from openpyxl import load_workbook
from .mcp_tools import VendorStatementRow

# 兼容中小外协厂常见表头别名
HEADER_ALIASES: dict[str, list[str]] = {
    "sales_order": ["po", "po号", "订单号", "销售订单", "制令单号", "客户订单", "sales_order", "单号"],
    "component_item": ["品号", "产品编号", "料号", "子件", "子件编号", "产品编码", "型号", "item", "component_item"],
    "billed_qty": ["数量", "对账数量", "送货数量", "实送数", "交货数", "qty", "billed_qty"],
    "billed_unit_price": ["单价", "加工单价", "含税单价", "unit_price", "billed_unit_price"],
    "billed_amount": ["金额", "小计", "总价", "加工费", "amount", "billed_amount"],
}

SUMMARY_KEYWORDS = ("合计", "总计", "小计", "制表", "审核", "备注", "应收", "大写")


class _HTMLTableParser(HTMLParser):
    """解析伪装为 .xls 后缀的 HTML 表格对账单（国内中小 ERP/财务软件高频畸形导出格式）。"""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._current_row = []
        elif t in ("td", "th") and self._current_row is not None:
            self._current_cell = []

    def handle_data(self, data: str) -> None:
        if self._current_cell is not None:
            self._current_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._current_cell is not None and self._current_row is not None:
            self._current_row.append("".join(self._current_cell).strip())
            self._current_cell = None
        elif t == "tr" and self._current_row is not None:
            if any(c for c in self._current_row):
                self.rows.append(self._current_row)
            self._current_row = None


def _clean_number(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip()
    if not text:
        return None
    text = re.sub(r"[¥￥$,，\s]|CNY|RMB|元|件|PCS|pcs", "", text)
    try:
        return float(text)
    except ValueError:
        return None


def _decode_text_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _extract_grid_from_xlsx(raw: bytes) -> list[list[str]]:
    wb = load_workbook(io.BytesIO(raw), data_only=True)
    ws = wb.active
    # 展开合并单元格，防止订单号/料号向下合并导致后续行缺值
    merged_values: dict[tuple[int, int], Any] = {}
    for rng in ws.merged_cells.ranges:
        top_val = ws.cell(rng.min_row, rng.min_col).value
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                merged_values[(r, c)] = top_val

    grid: list[list[str]] = []
    for r_idx in range(1, ws.max_row + 1):
        row_vals: list[str] = []
        for c_idx in range(1, ws.max_column + 1):
            v = merged_values.get((r_idx, c_idx), ws.cell(r_idx, c_idx).value)
            row_vals.append("" if v is None else str(v).strip())
        if any(row_vals):
            grid.append(row_vals)
    return grid


def _extract_grid_from_csv(raw: bytes) -> list[list[str]]:
    text = _decode_text_bytes(raw).replace("\r\n", "\n").replace("\r", "\n")
    sample = "\n".join(text.splitlines()[:10])
    delimiter = "\t" if "\t" in sample else (";" if sample.count(";") > sample.count(",") else ",")
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    return [[cell.strip() for cell in row] for row in reader if any(cell.strip() for cell in row)]


def _extract_grid_from_html(raw: bytes) -> list[list[str]]:
    parser = _HTMLTableParser()
    parser.feed(_decode_text_bytes(raw))
    return parser.rows


def _match_header_column(cell: str) -> str | None:
    norm = re.sub(r"[\s()（）:：_-]", "", cell.lower())
    if not norm:
        return None
    for canonical, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            a_norm = re.sub(r"[\s()（）:：_-]", "", alias.lower())
            if norm == a_norm or a_norm in norm:
                return canonical
    return None


def parse_vendor_statement_file(raw: bytes, filename: str = "") -> dict[str, Any]:
    """解析外协厂月结对账单（自动识别真实格式：.xlsx / HTML伪装.xls / CSV-GBK-BOM）。"""
    if raw[:4] == b"PK\x03\x04":
        detected_format = "xlsx"
        grid = _extract_grid_from_xlsx(raw)
    else:
        head_lower = raw[:2048].lower()
        if b"<table" in head_lower or b"<tr" in head_lower:
            detected_format = "html_table_as_xls"
            grid = _extract_grid_from_html(raw)
        else:
            detected_format = "csv_or_tsv"
            grid = _extract_grid_from_csv(raw)

    if not grid:
        return {
            "detected_format": detected_format,
            "filename": filename,
            "rows": [],
            "skipped_rows": [],
            "warnings": ["文件内容为空，未解析到任何数据行。"],
        }

    # 扫描前 20 行定位表头
    header_idx = -1
    col_map: dict[str, int] = {}
    for idx, row in enumerate(grid[:20]):
        candidate: dict[str, int] = {}
        for c_idx, cell in enumerate(row):
            matched = _match_header_column(cell)
            if matched and matched not in candidate:
                candidate[matched] = c_idx
        if "sales_order" in candidate and "component_item" in candidate and "billed_qty" in candidate:
            header_idx = idx
            col_map = candidate
            break

    if header_idx < 0:
        return {
            "detected_format": detected_format,
            "filename": filename,
            "rows": [],
            "skipped_rows": [],
            "warnings": ["未在前 20 行识别到包含【订单号/品号/数量】的标准表头，请人工核对文件模板。"],
        }

    parsed_rows: list[VendorStatementRow] = []
    skipped_rows: list[dict[str, Any]] = []
    for r_offset, row in enumerate(grid[header_idx + 1 :], start=header_idx + 2):
        joined = "".join(row)
        if any(kw in joined for kw in SUMMARY_KEYWORDS):
            skipped_rows.append({"line": r_offset, "reason": "汇总/备注行已自动跳过", "raw": row})
            continue

        def _get(field: str) -> str:
            ci = col_map.get(field)
            return row[ci].strip() if ci is not None and ci < len(row) else ""

        so = _get("sales_order")
        item = _get("component_item")
        qty = _clean_number(_get("billed_qty"))
        unit_price = _clean_number(_get("billed_unit_price")) or 0.0
        amount = _clean_number(_get("billed_amount"))

        if not (so and item) or qty is None or qty <= 0:
            skipped_rows.append({"line": r_offset, "reason": "缺少订单号/品号或数量非法", "raw": row})
            continue

        if amount is None:
            amount = round(qty * unit_price, 2)

        parsed_rows.append(
            VendorStatementRow(
                sales_order=so,
                component_item=item,
                billed_qty=qty,
                billed_unit_price=unit_price,
                billed_amount=amount,
            )
        )

    return {
        "detected_format": detected_format,
        "filename": filename,
        "header_row_index": header_idx + 1,
        "column_mapping": col_map,
        "rows": parsed_rows,
        "skipped_rows": skipped_rows,
        "warnings": [],
    }
