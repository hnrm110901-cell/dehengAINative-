# 德亨五金 AI Native 操作系统（ERPNext v15 + AI）

面向 **东莞市德亨五金制品有限公司（生产制造主体）** 与 **德瑞斯外贸（出口退税主体）** 的开源 AI Native 财务业务一体化操作系统。

- **开源核心底座**：官方 **ERPNext v15** (`frappe/erpnext:v15`，GPLv3 开源免费商用)
- **行业定制应用**：`apps/deheng_ai_erp`（子件外协流转、不良脱电返电扣款、色板封样 H03 门禁、模具履历、生产周计划 1:1 看板、持久化 Apple HIG 极简主题）
- **AI 网关与 MCP Server**：`services/ai_gateway`（FastAPI + 多模态送货单 OCR + 企业微信 L2 审批卡片 + C-13 客户保密隔离 + P03 月结对账）
- **详细开发计划**：请查阅 [`docs/DEVELOPMENT_PLAN.md`](docs/DEVELOPMENT_PLAN.md)

---

## 目录结构

```text
├── apps/
│   └── deheng_ai_erp/              # Frappe/ERPNext v15 定制应用（可标准安装与迁移）
│       ├── deheng_ai_erp/
│       │   ├── doctype/            # 5 个核心 DocType（外协流转/脱电返电/色板/模具/AI审计）
│       │   ├── report/             # 1:1《德亨生产周计划》Script Report
│       │   ├── fixtures/           # 11 个标准 Custom Field
│       │   ├── public/css/         # 持久化 Apple HIG 极简美学皮肤
│       │   ├── setup/              # 本土化中文词库与精简工作区安装器
│       │   └── hooks.py            # 挂接 CSS、H03 封样门禁、after_migrate
│       └── pyproject.toml
├── services/
│   └── ai_gateway/                 # AI 网关 + MCP Tools + 企微回调 + Vision OCR
├── scripts/                        # 容器初始化、Custom App 安装脚本、端到端验真脚本
├── docs/                           # 详细开发计划与运维文档
├── demo/                           # 轻量 SQLite 本地 13 模块交互演示版
├── docker-compose.erpnext.yml      # 官方 ERPNext v15 本机 11 容器栈（端口 18080）
└── docker-compose.yml              # 含 AI Gateway 的一体化编排模板
```

---

## 快速启动（本机开发与验证）

### 1. 启动官方 ERPNext v15
```bash
docker compose -p deheng-erpnext -f docker-compose.erpnext.yml up -d
```
访问 `http://localhost:18080`（默认账号 `Administrator` / 密码 `admin`）。

### 2. 初始化德亨 + 德瑞斯真实主数据
```bash
docker cp scripts/bootstrap_deheng_in_container.py deheng-erpnext-backend-1:/tmp/
docker exec deheng-erpnext-backend-1 bench --site frontend execute /tmp/bootstrap_deheng_in_container.py
```

### 3. 安装 `deheng_ai_erp` 定制应用（含 5 个 DocType + Apple HIG 持久化皮肤）
```bash
bash scripts/install_app_in_container.sh
```

### 4. 运行端到端联调验真（AI Gateway ↔ ERPNext v15 真库）
```bash
python3 scripts/e2e_verify_m1.py
```

---

## AI 治理与合规红线
- **C-13 客户保密隔离**：独占客户图稿与历史报价严禁跨客户检索。
- **H03 封样门禁**：“仅外观确认”严禁自动升级为“全范围量产封样”。
- **L2 审批写回**：所有 AI 写回单据必须先写 `AI Task Audit Log`（带 `idempotency_key`），经企微人工确认后提交。
- **L3 人工禁区**：AI 严禁自动质量放行（H08）、自动付款、过账法定总账、自动扣薪/人事处分、自动报关或退税申报。
