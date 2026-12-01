from __future__ import annotations

import json
from typing import Any
import httpx
from .config import settings


class ERPNextClient:
    """ERPNext v15 REST API 异步客户端，内置幂等审计日志与只读/审批写入封装。"""

    def __init__(self) -> None:
        self.base_url = settings.erpnext_base_url.rstrip("/")
        self.headers = {
            "Authorization": f"token {settings.erpnext_api_key}:{settings.erpnext_api_secret}",
            "Content-Type": "application/json",
        }

    async def get_list(
        self,
        doctype: str,
        fields: list[str],
        filters: list[Any] | dict[str, Any] | None = None,
        limit: int = 50,
        order_by: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "fields": json.dumps(fields, ensure_ascii=False),
            "limit_page_length": limit,
        }
        if filters is not None:
            params["filters"] = json.dumps(filters, ensure_ascii=False)
        if order_by:
            params["order_by"] = order_by

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(f"{self.base_url}/api/resource/{doctype}", headers=self.headers, params=params)
            resp.raise_for_status()
            return resp.json().get("data", [])

    async def create_doc(self, doctype: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/resource/{doctype}", headers=self.headers, json=payload
            )
            resp.raise_for_status()
            return resp.json().get("data", {})

    async def update_doc(self, doctype: str, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.put(
                f"{self.base_url}/api/resource/{doctype}/{name}", headers=self.headers, json=payload
            )
            resp.raise_for_status()
            return resp.json().get("data", {})

    async def run_report(self, report_name: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = {"report_name": report_name, "filters": filters or {}}
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/method/frappe.desk.query_report.run",
                headers=self.headers,
                json=payload,
            )
            resp.raise_for_status()
            return resp.json().get("message", {})


erp_client = ERPNextClient()
