from __future__ import annotations

import datetime
from typing import Any
from .erpnext_client import erp_client
from .mcp_tools import query_order_wip_status


async def build_daily_briefing_report(stale_days: int = 3) -> dict[str, Any]:
    """聚合德亨 08:30 管理层早报：1) 超期订单 2) 滞留外协 >N 天未回 3) 近 30 天不良率 Top3 外协厂。"""
    overdue_wip = await query_order_wip_status(only_overdue=True)
    overdue_rows = overdue_wip.get("rows", [])

    cutoff = (datetime.date.today() - datetime.timedelta(days=stale_days)).isoformat()
    issued_flows = await erp_client.get_list(
        "Quick Subcontract Flow",
        fields=["name", "sales_order", "component_item", "supplier", "process_type", "qty", "flow_date"],
        filters=[
            ["Quick Subcontract Flow", "direction", "=", "发出"],
            ["Quick Subcontract Flow", "docstatus", "=", 1],
            ["Quick Subcontract Flow", "flow_date", "<=", cutoff],
        ],
        limit=100,
        order_by="flow_date asc",
    )

    top_defect_suppliers = await erp_client.get_list(
        "Supplier",
        fields=["name", "custom_vendor_process", "custom_defect_rate_30d"],
        filters=[["Supplier", "custom_defect_rate_30d", ">", 0]],
        limit=3,
        order_by="custom_defect_rate_30d desc",
    )

    lines = [f"**【德亨五金 08:30 AI 经营与外协异常早报】**（{datetime.date.today().isoformat()}）"]
    if overdue_rows:
        lines.append(f"\n**1. 超期未交订单（{len(overdue_rows)} 条）**")
        for r in overdue_rows[:10]:
            lines.append(
                f"- PO `{r.get('po_no')}` | {r.get('item_code')} | 未出 {int(r.get('open_qty', 0))} | 交期 {r.get('promised_date')} | 阶段：{r.get('stage')}"
            )
    else:
        lines.append("\n**1. 超期未交订单**：今日无超期订单 ✅")

    if issued_flows:
        lines.append(f"\n**2. 滞留外协超 {stale_days} 天发出记录（{len(issued_flows)} 条）**")
        for f in issued_flows[:10]:
            lines.append(
                f"- `{f.get('name')}` | {f.get('supplier')} ({f.get('process_type')}) | {f.get('component_item')} × {int(f.get('qty', 0))} | 发出日 {f.get('flow_date')}"
            )
    else:
        lines.append(f"\n**2. 滞留外协超 {stale_days} 天**：暂无滞留异常 ✅")

    if top_defect_suppliers:
        lines.append("\n**3. 近 30 天外协不良/返电率 Top 3**")
        for s in top_defect_suppliers:
            lines.append(
                f"- {s.get('name')}（{s.get('custom_vendor_process') or '外协'}）：不良率 **{float(s.get('custom_defect_rate_30d') or 0):.2f}%**"
            )
    else:
        lines.append("\n**3. 近 30 天外协不良率**：暂无不良记录 ✅")

    markdown = "\n".join(lines)
    return {
        "date": datetime.date.today().isoformat(),
        "overdue_count": len(overdue_rows),
        "stale_subcontract_count": len(issued_flows),
        "top_defect_suppliers": top_defect_suppliers,
        "markdown": markdown,
    }
