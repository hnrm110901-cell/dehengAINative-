const state = {
  tab: "dashboard",
  company: "ALL",
  costCenter: "ALL",
  stage: "ALL",
  search: "",
  suppliers: [],
  currentReconcileSupplier: null,
};

const TAB_TITLES = {
  dashboard: "经营驾驶舱（德亨 + 德瑞斯多主体财务业务一体化）",
  "weekly-plan": "德亨生产周计划看板（1:1 复刻 + H03 封样门禁）",
  "wecom-ai": "企业微信 AI Native 助手（拍照录单 / 隔离门禁 / L2 审批）",
  reconcile: "60+ 外协月结对账与脱电扣款中心（P03 试点）",
  audit: "AI 门禁审计与 ERPNext 标准单据链",
};

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 3200);
}

async function apiGet(url) {
  const res = await fetch(url);
  return res.json();
}

async function apiPost(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function switchTab(tab) {
  state.tab = tab;
  document.getElementById("page-title").textContent = TAB_TITLES[tab] || "";
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  refreshCurrentTab();
}

async function refreshCurrentTab() {
  if (state.tab === "dashboard") await loadDashboard();
  if (state.tab === "weekly-plan") await loadWeeklyPlan();
  if (state.tab === "reconcile") await loadReconcileSuppliers();
  if (state.tab === "audit") await loadAuditLogs();
}

async function loadDashboard() {
  const data = await apiGet(
    `/api/dashboard?company=${encodeURIComponent(state.company)}&cost_center=${encodeURIComponent(state.costCenter)}`
  );
  const k = data.kpis;
  state.suppliers = data.suppliers;

  // Update pending badge
  const badge = document.getElementById("nav-badge-pending");
  if (k.pending_ai_approvals > 0) {
    badge.textContent = k.pending_ai_approvals;
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }

  document.getElementById("kpi-grid").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">2026 H1 营业收入</div>
      <div class="kpi-value">¥${k.h1_revenue_wan}万</div>
      <div class="kpi-sub">在编人数 ${k.headcount} 人 · 人均月产值 ¥2.35万</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">委外加工费及占比</div>
      <div class="kpi-value warn">¥${k.h1_subcontract_wan}万</div>
      <div class="kpi-sub">占营收 ${k.subcontract_ratio_pct}%（第一止血点）</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">净利润（含实时挽回扣款）</div>
      <div class="kpi-value ${k.net_profit_wan < 0 ? "danger" : "success"}">${k.net_profit_wan >= 0 ? "+" : ""}¥${k.net_profit_wan}万</div>
      <div class="kpi-sub">已锁定外协脱电扣款 ¥${k.recovered_deduction_cny.toLocaleString()}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">当前超期未交 PO</div>
      <div class="kpi-value ${k.overdue_po_count > 0 ? "danger" : "success"}">${k.overdue_po_count} 笔</div>
      <div class="kpi-sub">外协厂在手未回余料 ${k.vendor_wip_qty.toLocaleString()} 件</div>
    </div>
  `;

  // Monthly bar chart
  const maxVal = 290;
  document.getElementById("pnl-chart").innerHTML = data.monthly_pnl
    .map((m) => {
      const revH = Math.max(10, Math.round((m.revenue / maxVal) * 145));
      const subH = Math.max(8, Math.round((m.subcontract / maxVal) * 145));
      const lossCls = m.net_profit < 0 ? "loss" : "";
      return `
        <div class="bar-col">
          <div class="bar-val">${m.revenue.toFixed(0)}</div>
          <div class="bar-pair">
            <div class="bar rev ${lossCls}" style="height:${revH}px" title="营收 ¥${m.revenue}万 | 净利 ¥${m.net_profit}万"></div>
            <div class="bar sub" style="height:${subH}px" title="委外加工 ¥${m.subcontract}万"></div>
          </div>
          <div class="bar-label">${m.month.slice(5)}月</div>
        </div>`;
    })
    .join("");

  // Morning briefing
  const overdueHtml = data.morning_briefing.overdue_orders
    .map(
      (o) => `
      <div class="briefing-item">
        <div><strong>${escapeHtml(o.po_no)}</strong> · ${escapeHtml(o.item_code)} ${escapeHtml(o.item_name)}</div>
        <span class="tag tag-danger">交期 ${o.promised_date} · ${escapeHtml(o.stage)}</span>
      </div>`
    )
    .join("");

  const defectHtml = data.morning_briefing.high_defect_vendors
    .map(
      (s) => `
      <div class="briefing-item">
        <div><strong>${escapeHtml(s.supplier_name)}</strong>（${escapeHtml(s.process_type)}）</div>
        <span class="tag tag-warn">30天返电不良率 ${s.defect_rate_30d}%</span>
      </div>`
    )
    .join("");

  document.getElementById("morning-briefing").innerHTML = `
    <div class="briefing-section">
      <div class="briefing-title">🔴 距交期超期未交 PO（自动推送生管/总经理）</div>
      ${overdueHtml || '<div class="kpi-sub">无超期订单</div>'}
    </div>
    <div class="briefing-section">
      <div class="briefing-title">🟠 高返电/不良外协厂预警（建议优先复核扣款）</div>
      ${defectHtml || '<div class="kpi-sub">无高不良外协厂</div>'}
    </div>
  `;

  // Supplier table
  document.getElementById("supplier-table-body").innerHTML = data.suppliers
    .map(
      (s) => `
      <tr>
        <td><strong>${escapeHtml(s.supplier_name)}</strong></td>
        <td><span class="tag tag-info">${escapeHtml(s.process_type)}</span></td>
        <td class="num">${Number(s.wip_in_hand_qty).toLocaleString()}</td>
        <td class="num">${Number(s.received_qty_30d).toLocaleString()}</td>
        <td class="num">${Number(s.defect_qty_30d).toLocaleString()}</td>
        <td class="num"><span class="tag ${s.defect_rate_30d >= 4 ? "tag-danger" : "tag-success"}">${s.defect_rate_30d}%</span></td>
        <td class="num">¥${Number(s.monthly_billed_amount).toLocaleString()}</td>
        <td><button class="btn btn-ghost btn-sm" onclick="jumpToReconcile('${escapeHtml(s.supplier_name)}')">月结对账</button></td>
      </tr>`
    )
    .join("");
}

window.jumpToReconcile = async function (supplierName) {
  state.currentReconcileSupplier = supplierName;
  switchTab("reconcile");
  setTimeout(() => {
    const sel = document.getElementById("reconcile-supplier");
    if (sel) sel.value = supplierName;
    runReconcile();
  }, 80);
};

async function loadWeeklyPlan() {
  const data = await apiGet(
    `/api/weekly-plan?stage=${encodeURIComponent(state.stage)}&q=${encodeURIComponent(state.search)}`
  );
  document.getElementById("weekly-plan-body").innerHTML = data.rows
    .map((r) => {
      const sealBadge =
        r.approval_scope === "全范围量产封样"
          ? `<span class="tag tag-success">✓ 量产封样</span>`
          : `<span class="tag tag-warn">⚠ ${escapeHtml(r.approval_scope || "仅外观确认")}</span>`;
      const marginCls = r.margin_pct < 0 ? "tag-danger" : r.margin_pct < 10 ? "tag-warn" : "tag-success";
      return `
        <tr>
          <td>
            <div><strong>${escapeHtml(r.customer_code)}</strong></div>
            <div class="kpi-sub">${escapeHtml(r.company === "德瑞斯外贸" ? "德瑞斯" : "德亨")} · ${escapeHtml(r.cost_center)}</div>
          </td>
          <td><strong>${escapeHtml(r.po_no)}</strong><div class="kpi-sub">${r.order_date}</div></td>
          <td><strong>${escapeHtml(r.item_code)}</strong><div>${escapeHtml(r.item_name)}</div></td>
          <td><div>${escapeHtml(r.finish_desc || r.surface_spec_code)}</div><div style="margin-top:4px;">${sealBadge}</div></td>
          <td class="num"><strong>${r.order_qty}</strong><div class="kpi-sub">未出 ${r.open_qty}</div></td>
          <td>
            <span class="${r.is_overdue ? "tag tag-danger" : ""}">${r.promised_date}</span>
            ${r.is_overdue ? '<div class="kpi-sub" style="color:#dc2626">已超期</div>' : ""}
          </td>
          <td><span class="tag tag-info">${escapeHtml(r.stage)}</span></td>
          <td class="progress-cell">${escapeHtml(r.progress_text)}</td>
          <td class="num"><span class="tag ${marginCls}">${r.margin_pct}%</span></td>
          <td>
            <button class="btn btn-ghost btn-sm" onclick="openManualForOrder('${escapeHtml(r.po_no)}','${escapeHtml(r.item_code)}','${escapeHtml(r.item_name)}')">录外协/脱电</button>
          </td>
        </tr>`;
    })
    .join("");
}

window.openManualForOrder = async function (po, itemCode, itemName) {
  if (!state.suppliers.length) {
    const res = await apiGet("/api/suppliers");
    state.suppliers = res.suppliers;
  }
  const sel = document.getElementById("m-supplier");
  sel.innerHTML = state.suppliers
    .map((s) => `<option value="${escapeHtml(s.supplier_name)}">${escapeHtml(s.supplier_name)} (${escapeHtml(s.process_type)})</option>`)
    .join("");
  document.getElementById("m-po").value = po || "P09055";
  document.getElementById("m-item").value = itemCode || "DH00159";
  document.getElementById("m-comp").value = itemName || "P1-115脚钉";
  document.getElementById("manual-dialog").showModal();
};

function appendChatBubble(role, meta, text) {
  const wrap = document.getElementById("chat-messages");
  const div = document.createElement("div");
  div.className = `chat-bubble ${role}`;
  div.innerHTML = `<div class="bubble-meta">${escapeHtml(meta)}</div>${escapeHtml(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")}`;
  wrap.appendChild(div);
  wrap.scrollTop = wrap.scrollHeight;
}

function renderApprovalCard(auditId, proposed) {
  const container = document.getElementById("approval-card-container");
  const warnHtml =
    proposed.warnings && proposed.warnings.length
      ? `<div class="tag tag-warn" style="display:block;margin-bottom:10px;white-space:normal;">⚠ ${escapeHtml(proposed.warnings.join("；"))}</div>`
      : "";

  container.innerHTML = `
    <div class="wecom-card" id="card-${auditId}">
      <div class="wecom-card-title">外协${escapeHtml(proposed.direction)}确认：${escapeHtml(proposed.supplier)}</div>
      <div class="wecom-card-sub">审计单号：${escapeHtml(auditId)} · L2 人工审批门禁</div>
      ${warnHtml}
      <div class="kv-row"><span>销售订单 (PO)</span><span>${escapeHtml(proposed.po_no)}</span></div>
      <div class="kv-row"><span>成品 / 子件</span><span>${escapeHtml(proposed.item_code)} / ${escapeHtml(proposed.component_item)}</span></div>
      <div class="kv-row"><span>外协工序</span><span>${escapeHtml(proposed.process_type)}</span></div>
      <div class="kv-row"><span>合格${escapeHtml(proposed.direction)}数量</span><span>${proposed.qty} 件（单价 ¥${proposed.unit_price}）</span></div>
      <div class="kv-row"><span>不良/脱电数量</span><span style="color:${proposed.defect_qty > 0 ? "#dc2626" : "inherit"}">${proposed.defect_qty} 件（${escapeHtml(proposed.defect_disposition)}）</span></div>
      <div class="wecom-card-actions">
        <button class="btn btn-success" onclick="handleApprove('${auditId}', 'APPROVE')">✓ 确认入账 (写回 ERPNext)</button>
        <button class="btn btn-danger" onclick="handleApprove('${auditId}', 'REJECT')">✕ 作废草稿</button>
      </div>
    </div>
  `;
}

window.handleApprove = async function (auditId, action) {
  const approver = document.getElementById("wecom-persona").value;
  const res = await apiPost("/api/ai/approve", { audit_id: auditId, action, approver });
  const container = document.getElementById("approval-card-container");
  if (action === "APPROVE" && res.status === "committed") {
    container.innerHTML = `
      <div class="wecom-card" style="border-color:#6ee7b7;background:#ecfdf5;">
        <div class="wecom-card-title" style="color:#065f46;">✓ 已幂等写回 ERPNext</div>
        <div class="wecom-card-sub">审批人：${escapeHtml(approver)}</div>
        <div class="kv-row"><span>极简外协流转单</span><span>${escapeHtml(res.flow_id)}</span></div>
        <div class="kv-row"><span>后台自动生成调拨单</span><span>${escapeHtml(res.linked_stock_entry)}</span></div>
        ${res.rework_id ? `<div class="kv-row"><span>不良脱电扣款单</span><span>${escapeHtml(res.rework_id)}（扣款 ¥${res.deduction_amount}）</span></div>` : ""}
      </div>`;
    appendChatBubble(
      "ai",
      "ERPNext 写回回执",
      `已入账！流转单 ${res.flow_id} 与标准库存调拨单 ${res.linked_stock_entry} 已生成，《生产周计划》进度、外协厂 30 天不良率及扣款台账已同步刷新。`
    );
    showToast("已成功写回 ERPNext 并刷新周计划与外协不良率！");
    loadDashboard();
  } else {
    container.innerHTML = `<div class="empty-state">审批单 ${escapeHtml(auditId)} 已作废，未写入 ERPNext。</div>`;
    showToast("草稿已作废");
  }
};

async function sendWecomMessage(text, overrideUser = null) {
  const userSelect = document.getElementById("wecom-persona");
  if (overrideUser) userSelect.value = overrideUser;
  const user = userSelect.value;
  appendChatBubble("user", user, text);
  const res = await apiPost("/api/ai/wecom-chat", { message: text, wecom_user: user });
  appendChatBubble("ai", `德亨 AI 助手 (${res.audit_id || "L0"})`, res.reply);
  if (res.mode === "approval_card") {
    renderApprovalCard(res.audit_id, res.proposed);
  }
}

async function loadReconcileSuppliers() {
  const res = await apiGet("/api/suppliers");
  state.suppliers = res.suppliers;
  const sel = document.getElementById("reconcile-supplier");
  const prev = state.currentReconcileSupplier || sel.value || "万景通电镀加工";
  sel.innerHTML = state.suppliers
    .map((s) => `<option value="${escapeHtml(s.supplier_name)}">${escapeHtml(s.supplier_name)}（${escapeHtml(s.process_type)} · 返电率 ${s.defect_rate_30d}%）</option>`)
    .join("");
  sel.value = prev;
}

async function runReconcile(createDraft = false) {
  const supplier = document.getElementById("reconcile-supplier").value;
  const res = await apiPost("/api/reconcile", { supplier, create_invoice_draft: createDraft });
  if (createDraft && res.status === "draft_created") {
    showToast(`已生成 ERPNext 应付发票草稿 ${res.purchase_invoice_draft}（净应付 ¥${res.net_payable}，核减 ¥${res.saved}）`);
    return;
  }

  document.getElementById("btn-create-pinv").classList.remove("hidden");
  const rowsHtml = res.rows
    .map(
      (r) => `
      <tr>
        <td><strong>${escapeHtml(r.po_no)}</strong></td>
        <td>${escapeHtml(r.component_item)}</td>
        <td class="num">${r.vendor_qty}</td>
        <td class="num">${r.erp_qty}</td>
        <td class="num">${r.qty_diff !== 0 ? `<span class="tag tag-danger">+${r.qty_diff} (多报)</span>` : `<span class="tag tag-success">一致</span>`}</td>
        <td class="num">¥${r.vendor_amount}</td>
        <td class="num">¥${r.erp_amount}</td>
      </tr>`
    )
    .join("");

  const reworkHtml = res.reworks
    .map(
      (rw) => `
      <div class="briefing-item">
        <div><strong>${escapeHtml(rw.rework_id)}</strong> · ${escapeHtml(rw.po_no)} ${escapeHtml(rw.component_item)} · ${escapeHtml(rw.disposition)}（${rw.defect_qty} 件）</div>
        <span class="tag tag-danger">应扣款 -¥${rw.deduction_amount}</span>
      </div>`
    )
    .join("");

  document.getElementById("reconcile-result").innerHTML = `
    <div class="reconcile-summary">
      <div class="kpi-card"><div class="kpi-label">外协厂申报金额</div><div class="kpi-value">¥${res.total_vendor_claim}</div></div>
      <div class="kpi-card"><div class="kpi-label">ERP 收回核定金额</div><div class="kpi-value">¥${res.total_erp_payable}</div></div>
      <div class="kpi-card"><div class="kpi-label">脱电/返电应扣款</div><div class="kpi-value danger">-¥${res.total_deduction}</div></div>
      <div class="kpi-card"><div class="kpi-label">本次 AI 核减挽回</div><div class="kpi-value success">¥${res.total_saved}</div></div>
    </div>
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr><th>PO 号</th><th>子件</th><th class="num">外协报数</th><th class="num">ERP 收回</th><th class="num">数量差异</th><th class="num">外协申报</th><th class="num">ERP 核定</th></tr>
        </thead>
        <tbody>${rowsHtml || '<tr><td colspan="7" class="empty-state">该外协厂本月暂无收回记录，可先在「企业微信 AI 助手」或「生产周计划」录入一条收回单。</td></tr>'}</tbody>
      </table>
    </div>
    <div style="margin-top:14px;">
      <div class="briefing-title">自动带出的不良脱电/返电扣款明细（外协厂责任）</div>
      ${reworkHtml || '<div class="kpi-sub">无待扣不良记录</div>'}
    </div>
  `;
}

async function loadAuditLogs() {
  const data = await apiGet("/api/audit-logs");
  document.getElementById("audit-table-body").innerHTML = data.audit_logs
    .map((l) => {
      const statusCls =
        l.approval_status === "已批准执行"
          ? "tag-success"
          : l.approval_status === "异常熔断"
          ? "tag-danger"
          : "tag-warn";
      return `
        <tr>
          <td><strong>${escapeHtml(l.audit_id)}</strong></td>
          <td style="white-space:nowrap;">${escapeHtml(l.created_at)}</td>
          <td><span class="tag tag-info">${escapeHtml(l.agent_id)} · ${escapeHtml(l.auth_level)}</span></td>
          <td>${escapeHtml(l.wecom_user)}</td>
          <td class="progress-cell">${escapeHtml(l.raw_input)}</td>
          <td><span class="tag ${statusCls}">${escapeHtml(l.approval_status)}</span></td>
          <td>${escapeHtml(l.approver || "-")}</td>
          <td><strong>${escapeHtml(l.target_docname || "-")}</strong><div class="kpi-sub">${escapeHtml(l.target_doctype || "")}</div></td>
        </tr>`;
    })
    .join("");

  document.getElementById("flows-table-body").innerHTML = data.flows
    .map(
      (f) => `
      <tr>
        <td><strong>${escapeHtml(f.flow_id)}</strong></td>
        <td>${escapeHtml(f.po_no)} · ${escapeHtml(f.component_item)}</td>
        <td>${escapeHtml(f.supplier)} <span class="tag tag-info">${escapeHtml(f.direction)}</span></td>
        <td class="num">${f.qty}</td>
        <td><code>${escapeHtml(f.linked_stock_entry)}</code></td>
      </tr>`
    )
    .join("");

  document.getElementById("reworks-table-body").innerHTML = data.reworks
    .map(
      (r) => `
      <tr>
        <td><strong>${escapeHtml(r.rework_id)}</strong></td>
        <td>${escapeHtml(r.po_no)} · ${escapeHtml(r.supplier)}</td>
        <td class="num">${r.defect_qty}</td>
        <td><span class="tag tag-warn">${escapeHtml(r.disposition)}</span></td>
        <td class="num" style="color:#dc2626;font-weight:700;">-¥${r.deduction_amount}</td>
      </tr>`
    )
    .join("");
}

// Event Wiring
document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

document.getElementById("filter-company").addEventListener("change", (e) => {
  state.company = e.target.value;
  if (state.tab === "dashboard") loadDashboard();
});

document.getElementById("filter-cc").addEventListener("change", (e) => {
  state.costCenter = e.target.value;
  if (state.tab === "dashboard") loadDashboard();
});

document.querySelectorAll("#stage-filters .pill").forEach((pill) => {
  pill.addEventListener("click", () => {
    document.querySelectorAll("#stage-filters .pill").forEach((p) => p.classList.remove("active"));
    pill.classList.add("active");
    state.stage = pill.dataset.stage;
    loadWeeklyPlan();
  });
});

document.getElementById("plan-search").addEventListener("input", (e) => {
  state.search = e.target.value;
  loadWeeklyPlan();
});

document.getElementById("btn-open-manual").addEventListener("click", () => openManualForOrder("P09055", "DH00159", "P1-115脚钉"));
document.getElementById("btn-close-modal").addEventListener("click", () => document.getElementById("manual-dialog").close());
document.getElementById("btn-cancel-modal").addEventListener("click", () => document.getElementById("manual-dialog").close());

document.getElementById("manual-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd.entries());
  const res = await apiPost("/api/subcontract/manual", payload);
  document.getElementById("manual-dialog").close();
  showToast(`已入账 ${res.flow_id}，自动生成标准调拨单 ${res.linked_stock_entry}`);
  loadWeeklyPlan();
});

document.querySelectorAll(".preset-btn").forEach((btn) => {
  btn.addEventListener("click", () => sendWecomMessage(btn.dataset.msg, btn.dataset.user));
});

document.getElementById("chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = document.getElementById("chat-input");
  const msg = input.value.trim();
  if (!msg) return;
  input.value = "";
  sendWecomMessage(msg);
});

document.getElementById("btn-run-reconcile").addEventListener("click", () => runReconcile(false));
document.getElementById("btn-create-pinv").addEventListener("click", () => runReconcile(true));

document.getElementById("btn-reset-demo").addEventListener("click", async () => {
  await apiPost("/api/reset");
  showToast("演示数据已重置为初始状态");
  refreshCurrentTab();
});

// Initial load
loadDashboard();
