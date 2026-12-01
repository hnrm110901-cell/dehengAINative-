#!/usr/bin/env python3
"""
德亨五金｜ERPNext + AI Native 财务业务一体化操作系统（真实本地 SQLite 全栈软件）
运行：python3 demo/server.py
访问：http://localhost:8095
"""

import csv
import io
import json
import os
from datetime import datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from db import init_db, read_state, save_state

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
PORT = int(os.getenv("DEMO_PORT", "8095"))


class ERPHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def _send_json(self, data: dict, status: int = 200) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            self._send_json({"state": read_state(), "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
            return

        if parsed.path.startswith("/api/export/"):
            module = parsed.path.split("/api/export/")[-1]
            state = read_state()
            rows = state.get(module)
            if not isinstance(rows, list) or not rows:
                self._send_json({"error": "No exportable data"}, 404)
                return
            buf = io.StringIO()
            keys = list(rows[0].keys())
            writer = csv.DictWriter(buf, fieldnames=keys)
            writer.writeheader()
            for r in rows:
                writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in r.items()})
            raw = ("\ufeff" + buf.getvalue()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="deheng_{module}.csv"')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        super().do_GET()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        body = self._read_json()

        if parsed.path == "/api/state":
            if "state" not in body:
                self._send_json({"error": "Missing state"}, 400)
                return
            save_state(body["state"])
            self._send_json({"status": "saved"})
            return

        if parsed.path == "/api/reset":
            init_db(force_reset=True)
            self._send_json({"status": "reset_ok", "state": read_state()})
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), ERPHandler)
    print(f"Deheng Real Local ERP Server running at http://localhost:{PORT}", flush=True)
    server.serve_forever()
