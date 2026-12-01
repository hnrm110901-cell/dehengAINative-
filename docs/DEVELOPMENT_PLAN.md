# 德亨五金 AI Native 操作系统开发计划明细（ERPNext v15 + AI）

> **代码仓库**：`https://github.com/hnrm110901-cell/dehengAINative-.git`  
> **技术底座**：官方开源 **ERPNext v15** (`frappe/erpnext:v15`, GPLv3) + 定制 Frappe App (`deheng_ai_erp`) + **AI Gateway / MCP Server** (`FastAPI`) + **企业微信**一线入口 + **Apple HIG 极简美学**主题。  
> **适用主体**：东莞市德亨五金制品有限公司（生产制造主体，CNY）+ 德瑞斯外贸（出口退税主体，USD），覆盖铜事业部与不锈钢事业部。

---

## 一、总体架构与设计原则

```text
[一线车间 / 业务员 / 管理层]
   ├── 企业微信（拍照/语音录单 + L2 审批卡片 + 每日超期早报）
   └── 浏览器 ERPNext v15（Apple HIG 极简中文工作台，桌面/平板）
              │
              ▼
   [AI Gateway & MCP Server]  (services/ai_gateway, FastAPI)
     ├── Vision OCR：送货单/外协单据解析 + 缺项防幻觉拦截
     ├── MCP Tools：WIP 查询 / C-13 客户隔离报价 / 外协草稿 / P03 月结对账
     └── Governance：L0 只读 / L1 建议 / L2 企微确认幂等写回 / L3 人工禁区
              │  (ERPNext REST API Token)
              ▼
   [ERPNext v15 + deheng_ai_erp]  (apps/deheng_ai_erp, Frappe/MariaDB/Redis)
     ├── 标准多主体核算：总账、采购、销售、库存、生产、多币种外贸
     ├── 5 个定制 DocType：Surface Spec / Mold Registry / Quick Subcontract Flow / Rework Strip Record / AI Task Audit Log
     ├── 1:1 看板报表：Deheng Weekly Production Plan（生产周计划）
     └── 持久化 Apple HIG CSS 皮肤 + 德亨中文本土化词库 + 精简工作区
```

### 四条不可突破的合规与 AI 治理红线
1. **C-13 客户保密隔离**：独占客户图稿与历史报价严禁跨客户检索；仅允许检索本客户与显式标记为“公模可复用”的历史单据。
2. **H03 封样门禁**：`Surface Spec` 状态为“仅外观确认”时，系统强制拦截 `Sales Order` 正式提交量产，必须升级为“全范围量产封样”。
3. **L2 审批写回与幂等防重**：AI 写回任何业务单据前，必须先写 `AI Task Audit Log`（带 `idempotency_key`），经企微人工点击“确认”后方可提交，拒绝静默入账。
4. **L3 人工禁区**：AI 严禁自动质量放行（H08）、自动付款、过账法定总账、自动扣薪/人事处分、自动报关或申报出口退税（严格隔离德亨/德瑞斯法定主账）。

---

## 二、分阶段开发计划明细（6 周 / 4 个里程碑）

### Milestone 1（Week 1）：基座工程化、Custom App 真实入库与 AI 联调闭环（🚀 本轮启动）

| 编号 | 模块 | 具体任务明细 | 交付产物 | 验收标准 |
| :--- | :--- | :--- | :--- | :--- |
| M1-1 | 仓库与基线 | 初始化 Git 仓库对齐 `origin/main`，补齐 `.gitignore`、开发计划文档、CI 基础语法校验 | `docs/DEVELOPMENT_PLAN.md`, `.gitignore`, `README.md` | 代码干净推送至 GitHub，无 `.env`/本地 DB 泄露 |
| M1-2 | Custom App 完善 | 补齐 `modules.txt`、全部 DocType Controller、Script Report `.json`、`Custom Field` 标准 fixture | `apps/deheng_ai_erp/` | `bench install-app deheng_ai_erp` 零报错完成 |
| M1-3 | Apple HIG 持久化 | 将 `deheng_apple_hig.css` 移入 `deheng_ai_erp/public/css/` 并通过 `hooks.py` 的 `app_include_css` 挂接；内置 `after_migrate` 本土化词库与多余工作区隐藏 | `public/css/deheng_apple_hig.css`, `setup/apple_hig.py` | 容器重启或新建站点后皮肤与中文翻译自动生效，不丢失 |
| M1-4 | 本机真实部署 | 将 `deheng_ai_erp` 正式安装到本机 `deheng-erpnext` 容器并执行 `bench migrate`，自动同步 5 个定制 DocType、11 个自定义字段与周计划报表 | 本机 `http://localhost:18080` | 5 个定制 DocType 与 `Deheng Weekly Production Plan` 报表在真库可查可用 |
| M1-5 | AI Gateway 联调 | 为 `Administrator` 生成 ERPNext API Token，启动 `services/ai_gateway` 并在本机真库跑通 **L0 周计划查询 + C-13 保密隔离 + L2 建草稿/审批写回/驳回 + P03 月结对账** 端到端链路 | `scripts/e2e_verify_m1.py`, `services/ai_gateway/` | 端到端脚本全项 PASS，真库生成 `AI Task Audit Log` → `Quick Subcontract Flow` → `Rework Strip Record` |

---

### Milestone 2（Week 2–3）：核心业务闭环（P01 订单/外协追踪 & P02 不良脱电返电 & 模具/色板）

| 编号 | 模块 | 具体任务明细 | 交付产物 | 验收标准 |
| :--- | :--- | :--- | :--- | :--- |
| M2-1 | P01 订单与外协 | 完善 `Quick Subcontract Flow` 虚仓映射（60+ 外协厂按工序归类虚仓）、`on_submit` 静默生成标准 `Stock Entry`（Material Transfer）及取消冲红逻辑 | `quick_subcontract_flow.py` | 发出/收回自动扣减/增加 1F/3F/电镀虚仓库存，取消单据同步回滚 |
| M2-2 | P02 脱电返电 | 完善 `Rework Strip Record` 自动按单价/约定扣款公式核算外协扣款，实时重算供应商 `custom_defect_rate_30d` 并在超阈值（如 >5%）时写入预警 | `rework_strip_record.py` | 不良退电镀厂脱电后自动计入月结待扣款台账 |
| M2-3 | 封样与模具履历 | 完善 `Surface Spec`（色板号、盐雾/耐磨测试报告附件、H03 状态机）与 `Mold Registry`（模具寿命令牌、修模记录、关联客户独占隔离） | `surface_spec.py`, `mold_registry.py` | “仅外观确认”色板拦截量产 SO 提交；模具寿命超限预警 |
| M2-4 | 周计划 1:1 看板 | 强化 `Deheng Weekly Production Plan` 报表：支持按客户、事业部（铜/不锈钢）、工序阶段、超期状态筛选，支持一键导出 Excel | `deheng_weekly_production_plan.py` & `.js` | 与德亨现有《9月生产周计划》列字段 1:1 对齐，数据实时联动 |
| M2-5 | Apple HIG 二级改造 | 为 `Sales Order`、`Quick Subcontract Flow`、`Rework Strip Record` 编写专属 Client Script 与精简表单布局，隐藏中国制造企业不用的 70% 冗余字段；搭建「德亨 AI 驾驶舱」专属 Workspace | `deheng_ai_erp/workspace/`, `public/js/` | 业务员录单字段数减少 >=60%，打开首页直达经营核心指标 |

---

### Milestone 3（Week 4–5）：企业微信接入、多模态送货单 OCR 与 P03 财务月结对账

| 编号 | 模块 | 具体任务明细 | 交付产物 | 验收标准 |
| :--- | :--- | :--- | :--- | :--- |
| M3-1 | 企微双向回调 | 接入企业微信加解密验证（`WXBizMsgCrypt`），实现企微消息接收、交互式模板卡片下发与按钮回调验签 | `services/ai_gateway/app/wecom_handler.py` | 企微群/应用发消息触发 AI，点“确认/驳回”实时驱动 ERPNext |
| M3-2 | 送货单 Vision OCR | 对接多模态大模型（如 Qwen-VL-Max），针对德亨真实手写/打印外协送货单做 Prompt 调优、模糊字段强制澄清与图片归档 | `services/ai_gateway/app/vision_ocr.py` | 真实送货单样本关键字段（供应商/款号/数量/不良）识别准确率 >=95%，缺项 100% 拦截 |
| M3-3 | P03 供应商月结对账 | 支持上传外协厂 Excel/CSV 对账单（兼容 `.xls`/`.xlsx`/合并单元格/表头别名），自动比对 ERP 收回流水与脱电扣款，输出差异核对底稿 | `services/ai_gateway/app/reconcile_parser.py` | 30 秒完成单家外协厂月结核对，自动标红数量差异与待扣款项（不自动付款） |
| M3-4 | 每日超期早报 | 配置定时任务（每日 08:30）推送超期订单、滞留外协 >3 天子件及电镀不良率 Top3 供应商至管理层企微群 | `services/ai_gateway/app/scheduler.py` | 管理层每天早上 8:30 在企微收到精准异常清单 |
| M3-5 | 多主体与外贸退税 | 完善德亨（CNY）与德瑞斯（USD）内部购销关联单据模板、出口发票/装箱单打印格式（Print Format）与法定主账隔离校验 | `print_format/`, `scripts/bootstrap_deheng_in_container.py` | 德亨/德瑞斯双主体独立出表，支持集团合并视图 |

---

### Milestone 4（Week 6）：Frappe HR 计件集成、生产上云与全员试运行

| 编号 | 模块 | 具体任务明细 | 交付产物 | 验收标准 |
| :--- | :--- | :--- | :--- | :--- |
| M4-1 | Frappe HR 部署 | 按需集成开源 Frappe HR，导入德亨 81 人组织架构（铜/不锈钢双事业部）、技能矩阵与计件异常校验 | `docker-compose.prod.yml` | 81 人基础档案与部门归属完整上线 |
| M4-2 | 定制生产镜像 | 编写 `Dockerfile.erpnext`，将 `frappe/erpnext:v15` + `deheng_ai_erp` 打包为单一可复现镜像 + GitHub Actions 自动构建 | `Dockerfile.erpnext`, `.github/workflows/ci.yml` | 一条命令 `docker compose up -d` 即可在云服务器拉起全套系统 |
| M4-3 | 云服务器部署与备份 | 部署至国内云服务器（HTTPS + 域名 + 每日 MariaDB 异地加密备份 + 回滚演练） | `docs/DEPLOY_RUNBOOK.md` | 备份恢复演练 <10 分钟，外网 HTTPS 正常访问 |
| M4-4 | 并行试运行与培训 | 选取 P01/P02/P03 核心班组（1F/3F 仓管、外贸 3 人、财务 2 人）进行 1 周双轨试运行与现场纠偏 | 试运行验收报告 | 替代手工 Excel《生产周计划》，外协漏扣款归零 |

---

## 三、开发进度看板

- [x] **前期调研与架构规格书**（已基于德亨 2025/2026 经营数据与调研工作簿完成批准）
- [x] **本机官方 ERPNext v15 部署与基础主数据初始化**（德亨 + 德瑞斯双主体、9 仓库、11 供应商、6 客户、7 款产品）
- [x] **Milestone 1：基座工程化、Custom App 正式安装与 AI Gateway 真库联调**（✅ 已交付并全项通过真库 E2E 验真）
- [x] **Milestone 2：P01/P02 完整业务闭环 + Apple HIG 二级工作台改造**（✅ 已交付并全项通过真库 E2E 验真）
- [x] **Milestone 3：企微回调 + 送货单 Vision OCR + P03 月结对账解析**（✅ 已交付并全项通过真库与畸形样本验真）
- [x] **Milestone 4：Frappe HR 组织基线 + 定制镜像上云 + CI 与备份回滚体系**（✅ 全部 4 个里程碑已圆满交付，可随时部署云服务器进入双轨试运行）
