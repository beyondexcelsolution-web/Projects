const state = {
  page: "dashboard",
  settings: {
    smart_decider_enabled: true,
    smart_decider_strategy: "max_parties",
    privacy_mask_enabled: true,
    company_name: "SmartOrder Pro",
  },
  departments: [],
  today: "",
  selectedIds: new Set(),
  ordersSubTab: "lines",
  openingSubTab: "entry", // 'entry' | 'logs'
  dispatchSubTab: "queue", // 'queue' | 'history'
  reportType: "party_completion",
  filters: {
    search: "",
    dept: "",
    party_id: "",
    status: "",
    stock_filter: "",
    strategy: "max_parties",
    dashPartyId: "",
    onlyStockAvail: false,
  },
  cache: {
    dashboard: null,
    orders: [],
    partySummary: [],
    opening: null,
    inventory: [],
    smart: null,
    dispatches: [],
    readyQueue: [],
    parties: [],
    depts: [],
    reportRows: [],
  },
};

// -------------------- API & Utilities --------------------

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: opts.body instanceof FormData ? {} : { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch (_) {}
    throw new Error(msg);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res;
}

function toast(msg, isError = false) {
  const el = document.createElement("div");
  el.className = "toast" + (isError ? " error" : "");
  el.textContent = msg;
  document.getElementById("toastContainer").appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtNum(n) {
  return Number(n || 0).toLocaleString("en-IN");
}

function statusBadge(st) {
  const s = (st || "").toLowerCase();
  if (s.includes("completed") || s === "dispatched" || s === "delivered" || s === "sufficient" || s.includes("finish & dispatch")) {
    return `<span class="badge badge-emerald">${esc(st)}</span>`;
  }
  if (s.includes("ready") || s.includes("surplus")) {
    return `<span class="badge badge-cyan">${esc(st)}</span>`;
  }
  if (s.includes("partial") || s.includes("progress") || s.includes("almost") || s.includes("conflict") || s === "shortage") {
    return `<span class="badge badge-amber">${esc(st)}</span>`;
  }
  if (s.includes("out of stock") || s.includes("urgent")) {
    return `<span class="badge badge-rose">${esc(st)}</span>`;
  }
  return `<span class="badge badge-slate">${esc(st)}</span>`;
}

function openModal(title, bodyHtml, footerHtml = "", large = false) {
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalBody").innerHTML = bodyHtml;
  document.getElementById("modalFooter").innerHTML = footerHtml;
  document.getElementById("modalBox").className = large ? "modal modal-lg" : "modal";
  document.getElementById("modalBackdrop").classList.add("open");
}

function closeModal() {
  document.getElementById("modalBackdrop").classList.remove("open");
}

function clearSelection() {
  state.selectedIds.clear();
  updateSelectionUI();
}

function toggleRowSelect(id, checked) {
  if (checked) state.selectedIds.add(Number(id));
  else state.selectedIds.delete(Number(id));
  updateSelectionUI();
}

function toggleSelectAll(masterChk, allIds) {
  if (masterChk.checked) allIds.forEach((id) => state.selectedIds.add(Number(id)));
  else state.selectedIds.clear();
  document.querySelectorAll(".row-chk").forEach((c) => (c.checked = masterChk.checked));
  updateSelectionUI();
}

function updateSelectionUI() {
  const count = state.selectedIds.size;
  const badge = document.getElementById("selectedCountLabel");
  if (badge) badge.textContent = `${count} selected`;
  const delBtn = document.getElementById("bulkDeleteBtn");
  if (delBtn) delBtn.disabled = count === 0;
}

function exportEntity(entity, fmt) {
  const params = new URLSearchParams();
  if (state.selectedIds.size > 0) params.set("ids", Array.from(state.selectedIds).join(","));
  if (state.filters.dept) params.set("dept", state.filters.dept);
  if (state.filters.party_id) params.set("party_id", state.filters.party_id);
  if (state.filters.status) params.set("status", state.filters.status);
  if (state.filters.stock_filter) params.set("stock_filter", state.filters.stock_filter);
  if (state.filters.search) params.set("search", state.filters.search);
  if (state.filters.strategy) params.set("strategy", state.filters.strategy);
  window.open(`/api/export/${entity}/${fmt}?${params.toString()}`, "_blank");
}

// -------------------- Searchable Dropdown Component --------------------

const _comboRegistry = {};

function renderComboHtml(id, placeholder = "Search & select...", valueLabel = "") {
  return `
    <div class="combo-wrap" id="wrap_${id}">
      <input type="text" class="combo-input" id="inp_${id}" value="${esc(valueLabel)}" placeholder="${esc(placeholder)}"
        onfocus="openCombo('${id}')" oninput="filterCombo('${id}', this.value)" autocomplete="off" />
      <span class="combo-caret">&#9662;</span>
      <div class="combo-menu" id="menu_${id}"></div>
      <input type="hidden" id="${id}" />
    </div>
  `;
}

function initCombo(id, options, selectedValue, onSelect) {
  _comboRegistry[id] = { options, onSelect };
  const hidden = document.getElementById(id);
  const inp = document.getElementById(`inp_${id}`);
  if (!hidden || !inp) return;
  const match = options.find((o) => String(o.value) === String(selectedValue ?? ""));
  hidden.value = match ? String(match.value) : "";
  inp.value = match ? match.label : "";
  renderComboMenu(id, "");
}

function openCombo(id) {
  document.querySelectorAll(".combo-menu.open").forEach((m) => {
    if (m.id !== `menu_${id}`) m.classList.remove("open");
  });
  renderComboMenu(id, "");
  const menu = document.getElementById(`menu_${id}`);
  if (menu) menu.classList.add("open");
}

function filterCombo(id, query) {
  renderComboMenu(id, query);
  const menu = document.getElementById(`menu_${id}`);
  if (menu) menu.classList.add("open");
}

function renderComboMenu(id, query) {
  const reg = _comboRegistry[id];
  const menu = document.getElementById(`menu_${id}`);
  const hidden = document.getElementById(id);
  if (!reg || !menu || !hidden) return;
  const q = (query || "").trim().toLowerCase();
  const filtered = reg.options.filter((o) => !q || o.label.toLowerCase().includes(q));
  menu.innerHTML = filtered.length
    ? filtered
        .slice(0, 80)
        .map(
          (o) =>
            `<div class="combo-opt ${String(o.value) === hidden.value ? "selected" : ""}" onmousedown="pickCombo('${id}', '${esc(String(o.value))}', '${esc(o.label)}')">${esc(o.label)}</div>`
        )
        .join("")
    : `<div class="combo-opt" style="color:#94a3b8;">No matches</div>`;
}

function pickCombo(id, val, label) {
  const hidden = document.getElementById(id);
  const inp = document.getElementById(`inp_${id}`);
  const menu = document.getElementById(`menu_${id}`);
  if (hidden) hidden.value = val;
  if (inp) inp.value = label;
  if (menu) menu.classList.remove("open");
  const reg = _comboRegistry[id];
  if (reg && reg.onSelect) reg.onSelect(val, label);
}

document.addEventListener("click", (e) => {
  if (!e.target.closest(".combo-wrap")) {
    document.querySelectorAll(".combo-menu.open").forEach((m) => m.classList.remove("open"));
  }
});

let _searchTimer = null;
function debouncedSearch(val, fn) {
  state.filters.search = val;
  clearTimeout(_searchTimer);
  _searchTimer = setTimeout(() => fn(), 220);
}

// -------------------- Bootstrap & Navigation --------------------

async function checkTrialBanner() {
  const tr = await api("/api/trial/status");
  const badge = document.getElementById("demoTrialBadge");
  if (badge) {
    badge.innerHTML = tr.is_activated ? "&#9989; Commercial License" : `&#9203; ${esc(tr.badge_text)}`;
    badge.className = tr.is_activated ? "pill-tag pill-mint" : tr.is_valid ? "pill-tag pill-amber" : "pill-tag pill-blue";
  }
  if (!tr.is_valid) {
    document.getElementById("navBar").style.display = "none";
    document.querySelector(".header-actions").style.display = "none";
    document.getElementById("appContent").innerHTML = `
      <div class="card" style="max-width:560px;margin:48px auto;text-align:center;padding:32px 26px;border-color:#fca5a5;">
        <div style="font-size:40px;">&#128274;</div>
        <h2 style="color:#991b1b;margin-top:8px;">15-Day Demo Trial Expired</h2>
        <p class="card-sub" style="margin:10px 0 18px;font-size:13.5px;line-height:1.5;">
          ${esc(tr.error || "Your 15-day evaluation period has ended. Enter a valid license key to unlock SmartOrder Pro.")}
        </p>
        <div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap;">
          <input class="input" id="trialLicKey" placeholder="Enter License Key (e.g. SMRT-...)" style="min-width:250px;" />
          <button class="btn btn-primary" onclick="submitTrialKey()">Activate License</button>
        </div>
      </div>
    `;
    return false;
  }
  return true;
}

async function submitTrialKey() {
  const key = (document.getElementById("trialLicKey").value || "").trim();
  try {
    const res = await api("/api/trial/activate", { method: "POST", body: JSON.stringify({ license_key: key }) });
    toast(res.message);
    window.location.reload();
  } catch (e) {
    toast(e.message, true);
  }
}

async function runSessionUpdateCheck() {
  const badge = document.getElementById("navUpdateBadge");
  try {
    const cached = sessionStorage.getItem("smartorder_upd_avail");
    if (cached !== null) {
      if (badge) badge.style.display = cached === "1" ? "inline-flex" : "none";
      return;
    }
    const upd = await api("/api/updates/check");
    const hasNew = !!upd.update_available;
    sessionStorage.setItem("smartorder_upd_avail", hasNew ? "1" : "0");
    if (badge) badge.style.display = hasNew ? "inline-flex" : "none";
  } catch (_) {}
}

async function bootstrap() {
  const ok = await checkTrialBanner();
  if (!ok) return false;
  const data = await api("/api/bootstrap");
  state.settings = data.settings;
  state.departments = data.departments || [];
  state.today = data.today;
  state.filters.strategy = state.settings.smart_decider_strategy || "max_parties";
  syncSettingsUI();
  runSessionUpdateCheck();
  return true;
}

function syncSettingsUI() {
  document.getElementById("toggleSmartDecider").checked = !!state.settings.smart_decider_enabled;
  document.getElementById("togglePrivacyMask").checked = !!state.settings.privacy_mask_enabled;
  document.getElementById("navSmartBadge").textContent = state.settings.smart_decider_enabled ? "ON" : "OFF";
}

async function toggleSetting(key, value) {
  try {
    const res = await api("/api/settings", {
      method: "POST",
      body: JSON.stringify({ [key]: value }),
    });
    state.settings = res.settings;
    syncSettingsUI();
    toast(`${key === "smart_decider_enabled" ? "Smart Decider" : "Privacy Lock"} ${value ? "enabled" : "disabled"}.`);
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function navigate(page) {
  state.page = page;
  state.selectedIds.clear();
  state.filters.search = "";
  state.filters.dept = "";
  state.filters.status = "";
  state.filters.stock_filter = "";
  state.filters.onlyStockAvail = false;
  document.querySelectorAll(".nav-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.page === page);
  });
  renderPage();
}

async function renderPage() {
  try {
    if (state.page === "dashboard") await renderDashboard();
    else if (state.page === "orders") await renderOrders();
    else if (state.page === "opening") await renderOpeningBalance();
    else if (state.page === "parties") await renderParties();
    else if (state.page === "inventory") await renderInventory();
    else if (state.page === "dispatch") await renderDispatch();
    else if (state.page === "smart") await renderSmartDecider();
    else if (state.page === "dept") await renderDeptMaster();
    else if (state.page === "reports") await renderReports();
    else if (state.page === "updates") await renderUpdates();
    updateNavBadges();
  } catch (e) {
    toast(e.message, true);
  }
}

async function updateNavBadges() {
  try {
    const [d, depts] = await Promise.all([api("/api/dashboard"), api("/api/departments")]);
    state.cache.dashboard = d;
    state.departments = depts.departments.map((x) => x.dept_code);
    document.getElementById("navOrdersCount").textContent = d.kpis.order_lines_count;
    document.getElementById("navSkuCount").textContent = d.kpis.sku_count;
    document.getElementById("navDispatchCount").textContent = d.kpis.dispatch_count;
    document.getElementById("navPartiesCount").textContent = d.kpis.party_count;
    document.getElementById("navDeptCount").textContent = depts.departments.length;
  } catch (_) {}
}

// -------------------- SVG Visual Helpers --------------------

function buildDonutSvg(segments, centerTop, centerBottom) {
  const total = segments.reduce((a, s) => a + s.value, 0) || 1;
  const r = 52;
  const c = 2 * Math.PI * r;
  let offset = 0;
  const arcs = segments
    .map((s) => {
      const len = (s.value / total) * c;
      const el = `<circle cx="72" cy="72" r="${r}" fill="none" stroke="${s.color}" stroke-width="17"
        stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-offset}" transform="rotate(-90 72 72)">
        <title>${esc(s.label)}: ${fmtNum(s.value)} (${Math.round((s.value / total) * 100)}%)</title>
      </circle>`;
      offset += len;
      return el;
    })
    .join("");

  return `
    <div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap;">
      <svg width="144" height="144" viewBox="0 0 144 144" style="flex-shrink:0;">
        <circle cx="72" cy="72" r="${r}" fill="none" stroke="#e2e8f0" stroke-width="17" />
        ${arcs}
        <text x="72" y="69" text-anchor="middle" font-size="18" font-weight="800" fill="#152238">${esc(centerTop)}</text>
        <text x="72" y="86" text-anchor="middle" font-size="10.5" font-weight="600" fill="#5a6c87">${esc(centerBottom)}</text>
      </svg>
      <div style="display:flex;flex-direction:column;gap:8px;flex:1;min-width:170px;">
        ${segments
          .map((s) => {
            const pct = Math.round((s.value / total) * 100);
            return `
            <div class="inner-box" style="padding:8px 11px;">
              <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;">
                <span class="legend-item"><span class="dot" style="background:${s.color}"></span><b>${esc(s.label)}</b></span>
                <span><b>${fmtNum(s.value)}</b> <small style="color:#64748b;">(${pct}%)</small></span>
              </div>
              <div class="prog-wrap" style="margin-top:5px;height:5px;">
                <div style="height:100%;width:${pct}%;background:${s.color};border-radius:999px;"></div>
              </div>
            </div>`;
          })
          .join("")}
      </div>
    </div>
  `;
}

function buildDeptBarSvg(depts) {
  if (!depts.length) return `<p class="card-sub">No department data.</p>`;
  const maxVal = Math.max(...depts.map((d) => Math.max(d.ordered, d.stock_on_hand)), 1);
  return `
    <div style="display:flex;flex-direction:column;gap:12px;">
      ${depts
        .map((d) => {
          const wDisp = (d.dispatched / maxVal) * 100;
          const wAsgn = (d.assigned / maxVal) * 100;
          const wPend = (d.pending / maxVal) * 100;
          return `
          <div class="inner-box">
            <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:6px;">
              <strong>${esc(d.dept)} <span style="font-weight:500;color:#64748b;">(${d.sku_count} SKUs)</span></strong>
              <span>Ord: <b>${fmtNum(d.ordered)}</b> &bull; Stock Free: <b style="color:#059669">${fmtNum(d.available)}</b></span>
            </div>
            <div style="height:14px;background:#dde6f3;border-radius:8px;overflow:hidden;display:flex;">
              <div style="width:${wDisp}%;background:#059669;" title="Dispatched: ${d.dispatched}"></div>
              <div style="width:${wAsgn}%;background:#2546c7;" title="Assigned: ${d.assigned}"></div>
              <div style="width:${wPend}%;background:#f59e0b;" title="Pending: ${d.pending}"></div>
            </div>
          </div>`;
        })
        .join("")}
      <div style="display:flex;gap:14px;flex-wrap:wrap;">
        <span class="legend-item"><span class="dot" style="background:#059669"></span>Dispatched</span>
        <span class="legend-item"><span class="dot" style="background:#2546c7"></span>Assigned (Locked)</span>
        <span class="legend-item"><span class="dot" style="background:#f59e0b"></span>Pending</span>
      </div>
    </div>
  `;
}

// -------------------- 1. DASHBOARD --------------------

async function renderDashboard() {
  const [data, pRes] = await Promise.all([api("/api/dashboard"), api("/api/parties")]);
  state.cache.dashboard = data;
  state.cache.parties = pRes.parties;
  const k = data.kpis;
  const sd = data.smart_decider;

  const selectedParty = data.top_parties.find((p) => String(p.party_id) === String(state.filters.dashPartyId))
    || pRes.parties.find((p) => String(p.party_id) === String(state.filters.dashPartyId));

  const heroPartyStats = selectedParty
    ? `<div class="hero-stat-pill"><span>Ordered</span><strong>${fmtNum(selectedParty.total_ordered)}</strong></div>
       <div class="hero-stat-pill"><span>Pending</span><strong>${fmtNum(selectedParty.total_pending)}</strong></div>`
    : `<div class="hero-stat-pill"><span>Total Ordered</span><strong>${fmtNum(k.total_ordered)}</strong></div>
       <div class="hero-stat-pill"><span>Stock Free</span><strong>${fmtNum(k.total_available)}</strong></div>`;

  let smartHeadline = "";
  let smartChipsHtml = "";
  if (sd) {
    if (sd.summary.finish_today_count > 0) {
      smartHeadline = `&#9889; Smart Order Decider: ${sd.summary.finish_today_count} party(ies) 100% ready to finish &amp; dispatch today (${fmtNum(sd.summary.finish_today_boxes)} boxes)!`;
      smartChipsHtml = sd.recommended_today
        .slice(0, 6)
        .map((p) => `<span class="chip">&#9989; ${esc(p.party_code)} (${fmtNum(p.total_pending)} box)</span>`)
        .join("");
    } else if (sd.quick_unlock && sd.quick_unlock.length > 0) {
      smartHeadline = `&#9889; Smart Order Decider: ${sd.summary.near_ready_count} party(ies) Almost Ready! (${fmtNum(sd.summary.total_coverable_boxes)} pending boxes covered by current stock)`;
      smartChipsHtml = sd.quick_unlock
        .slice(0, 5)
        .map((p) => `<span class="chip" style="border-color:#f59e0b;color:#92400e;">&#9889; ${esc(p.party_code)}: ${p.readiness_pct}% (${p.coverable_now}/${p.total_pending}, short ${p.shortfall_qty})</span>`)
        .join("");
    } else if (sd.summary.total_available_boxes > 0) {
      smartHeadline = `&#9889; Smart Order Decider: ${fmtNum(sd.summary.total_coverable_boxes)} pending boxes across parties can be assigned from current stock!`;
      smartChipsHtml = `<span class="chip">Free Inventory: ${fmtNum(sd.summary.total_available_boxes)} boxes</span>`;
    } else {
      smartHeadline = `&#9889; Smart Order Decider: Free inventory is currently 0`;
      smartChipsHtml = `<span class="chip">Add Daily Opening Balance to see recommendations</span>`;
    }
  }

  const smartBanner =
    state.settings.smart_decider_enabled && sd
      ? `
      <div class="smart-banner">
        <div>
          <strong style="font-size:13.5px;color:#1b2a78;">${smartHeadline}</strong>
          <div class="smart-chips">${smartChipsHtml}</div>
        </div>
        <div style="display:flex;gap:7px;">
          <button class="btn btn-primary btn-xs" onclick="navigate('smart')">Open Smart Decider</button>
          <button class="btn btn-soft btn-xs" onclick="toggleSetting('smart_decider_enabled', false)">Hide</button>
        </div>
      </div>`
      : "";

  document.getElementById("appContent").innerHTML = `
    <div class="hero-bar">
      <div class="hero-left">
        <div class="hero-icon">&#9881;</div>
        <div>
          <div class="hero-label">Select Party Code To Inspect Or Filter Live</div>
          ${renderComboHtml("dashPartyCombo", "Search Party Code (e.g. JTK, KRSHN.KAT)...")}
        </div>
      </div>
      <div class="hero-right">
        ${heroPartyStats}
        ${selectedParty ? `<button class="btn btn-hero-soft" onclick="jumpToPartyOrders(${selectedParty.party_id})">Inspect Orders</button>` : ""}
        <button class="btn btn-emerald" onclick="openDailyOpeningModal()">+ Opening Balance</button>
        <button class="btn btn-excel" onclick="exportEntity('party_summary', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('party_summary', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="kpi-strip">
      <div class="kpi-box accent-blue">
        <div class="kpi-head"><span class="kpi-title">Total Ordered</span><span class="kpi-badge-sm">${k.order_lines_count} lines</span></div>
        <div class="kpi-val">${fmtNum(k.total_ordered)}</div>
        <div class="kpi-sub">${k.party_count} active party codes</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">Available Stock</span><span class="kpi-badge-sm">Free</span></div>
        <div class="kpi-val" style="color:#0284c7;">${fmtNum(k.total_available)}</div>
        <div class="kpi-sub">On Hand: ${fmtNum(k.total_on_hand)} &bull; Locked: ${fmtNum(k.total_assigned)}</div>
      </div>
      <div class="kpi-box accent-green">
        <div class="kpi-head"><span class="kpi-title">Dispatched</span><span class="kpi-badge-sm">${k.dispatched_pct}%</span></div>
        <div class="kpi-val">${fmtNum(k.total_dispatched)}</div>
        <div class="kpi-sub">${k.dispatch_count} dispatch record(s)</div>
      </div>
      <div class="kpi-box accent-amber">
        <div class="kpi-head"><span class="kpi-title">Pending Balance</span><span class="kpi-badge-sm">${k.fulfillment_pct}% done</span></div>
        <div class="kpi-val" style="color:#d97706;">${fmtNum(k.total_pending)}</div>
        <div class="kpi-sub">Remaining boxes to fulfill</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">Parties Done / Ready</span><span class="kpi-badge-sm">${k.sku_count} SKUs</span></div>
        <div class="kpi-val">${k.ready_parties + k.completed_parties} / ${k.party_count}</div>
        <div class="kpi-sub">${k.ready_parties} ready &bull; ${k.completed_parties} dispatched</div>
      </div>
    </div>

    ${smartBanner}

    <div class="grid-1-2">
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Order Fulfillment Breakdown</div>
            <div class="card-sub">Dispatched vs Locked (Assigned) vs Pending</div>
          </div>
          <span class="badge badge-emerald">${k.fulfillment_pct}% Fulfilled</span>
        </div>
        ${buildDonutSvg(
          [
            { label: "Dispatched", value: k.total_dispatched, color: "#059669" },
            { label: "Assigned (Locked)", value: k.total_assigned, color: "#2546c7" },
            { label: "Pending", value: k.total_pending, color: "#f59e0b" },
          ],
          `${k.fulfillment_pct}%`,
          "Complete"
        )}
      </div>

      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Department Demand &amp; Stock Overview</div>
            <div class="card-sub">Live breakdown across Dept Master</div>
          </div>
          <button class="btn btn-soft btn-xs" onclick="navigate('dept')">Dept Master</button>
        </div>
        ${buildDeptBarSvg(data.dept_breakdown)}
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group">
        <strong>Party Completion Summary</strong>
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeletePartiesFromDash()">Delete Selected</button>
      </div>
      <div class="toolbar-group">
        <button class="btn btn-excel" onclick="exportEntity('party_summary', 'xlsx')">Excel Export</button>
        <button class="btn btn-pdf" onclick="exportEntity('party_summary', 'pdf')">PDF Export</button>
      </div>
    </div>

    <div class="table-wrap">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${data.top_parties.map((p) => p.party_id).join(",")}])" /></th>
              <th>Party Code</th>
              <th>Identity</th>
              <th class="num">Items</th>
              <th class="num">Ordered</th>
              <th class="num">Assigned</th>
              <th class="num">Dispatched</th>
              <th class="num">Pending</th>
              <th>Avail For Party</th>
              <th>Progress</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${data.top_parties
              .map((p) => {
                const rowCls =
                  p.total_pending > 0 && p.coverable_now >= p.total_pending
                    ? "row-stock-full"
                    : p.coverable_now > 0
                    ? "row-stock-partial"
                    : "";
                const availCell =
                  p.total_pending === 0
                    ? `<span class="badge badge-slate">Fulfilled</span>`
                    : p.coverable_now >= p.total_pending
                    ? `<span class="badge badge-emerald">&#10003; ${fmtNum(p.coverable_now)} / ${fmtNum(p.total_pending)} (Full)</span>`
                    : p.coverable_now > 0
                    ? `<span class="badge badge-amber">${fmtNum(p.coverable_now)} / ${fmtNum(p.total_pending)} Avail</span>`
                    : `<span class="badge badge-rose">0 Avail</span>`;
                return `
              <tr class="${rowCls}">
                <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${p.party_id}, this.checked)" /></td>
                <td><b>${esc(p.party_code)}</b></td>
                <td>${esc(p.actual_name_display)}</td>
                <td class="num">${p.line_count}</td>
                <td class="num"><b>${fmtNum(p.total_ordered)}</b></td>
                <td class="num" style="color:#2546c7;font-weight:700;">${fmtNum(p.total_assigned)}</td>
                <td class="num" style="color:#059669;font-weight:700;">${fmtNum(p.total_dispatched)}</td>
                <td class="num" style="color:#d97706;font-weight:700;">${fmtNum(p.total_pending)}</td>
                <td>${availCell}</td>
                <td><div class="prog-wrap"><div class="prog-fill" style="width:${p.completion_pct}%"></div></div> <small>${p.completion_pct}%</small></td>
                <td>${statusBadge(p.status)}</td>
                <td style="white-space:nowrap;">
                  <button class="btn btn-soft btn-xs" onclick="openPartyModal(${p.party_id})">Edit</button>
                  <button class="btn btn-primary btn-xs" onclick="jumpToPartyOrders(${p.party_id})">Orders</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteParty(${p.party_id})">Del</button>
                </td>
              </tr>`;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  initCombo(
    "dashPartyCombo",
    [{ value: "", label: "All Parties (Overview)" }].concat(
      pRes.parties.map((p) => ({
        value: String(p.party_id),
        label: `${p.party_code} (${p.total_ordered} ordered, ${p.total_pending} pend)`,
      }))
    ),
    state.filters.dashPartyId,
    (val) => {
      state.filters.dashPartyId = val;
      renderDashboard();
    }
  );
}

function jumpToPartyOrders(partyId) {
  state.page = "orders";
  state.ordersSubTab = "lines";
  state.filters.party_id = String(partyId);
  document.querySelectorAll(".nav-pill").forEach((b) => b.classList.toggle("active", b.dataset.page === "orders"));
  renderPage();
}

async function bulkDeletePartiesFromDash() {
  if (!confirm(`Delete ${state.selectedIds.size} selected party(ies) and their un-dispatched orders?`)) return;
  try {
    await api("/api/parties/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) });
    toast("Selected parties deleted.");
    clearSelection();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 2. ORDERS & PARTY COMPLETION --------------------

async function renderOrders() {
  const qs = new URLSearchParams();
  if (state.filters.dept) qs.set("dept", state.filters.dept);
  if (state.filters.party_id) qs.set("party_id", state.filters.party_id);
  if (state.filters.status) qs.set("status", state.filters.status);
  if (state.filters.search) qs.set("search", state.filters.search);

  const [data, pData] = await Promise.all([api(`/api/orders?${qs.toString()}`), api("/api/parties")]);
  state.cache.orders = data.orders;
  state.cache.partySummary = data.party_summary;
  state.cache.parties = pData.parties;

  const isLines = state.ordersSubTab === "lines";
  const displayedOrders = state.filters.onlyStockAvail
    ? data.orders.filter((o) => o.can_assign_now > 0)
    : data.orders;
  const displayedParties = state.filters.onlyStockAvail
    ? data.party_summary.filter((p) => p.coverable_now > 0)
    : data.party_summary;
  const allIds = (isLines ? displayedOrders : displayedParties).map((r) => (isLines ? r.id : r.party_id));

  const availLinesCount = data.orders.filter((o) => o.can_assign_now > 0).length;
  const availPartiesCount = data.party_summary.filter((p) => p.coverable_now > 0).length;

  const tableHtml = isLines
    ? `
    <table>
      <thead>
        <tr>
          <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
          <th>Party Code</th>
          <th>Item Name</th>
          <th>Dept</th>
          <th class="num">Pack</th>
          <th class="num">Ordered</th>
          <th class="num">Assigned</th>
          <th class="num">Dispatched</th>
          <th class="num">Pending</th>
          <th>Avail For Order</th>
          <th>Status</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${
          displayedOrders.length
            ? displayedOrders
                .map((o) => {
                  const rowCls =
                    o.pending_qty > 0 && o.available_stock >= o.pending_qty
                      ? "row-stock-full"
                      : o.can_assign_now > 0
                      ? "row-stock-partial"
                      : "";
                  const availBadge =
                    o.pending_qty === 0
                      ? `<span class="badge badge-slate">Done</span>`
                      : o.available_stock >= o.pending_qty
                      ? `<span class="badge badge-emerald">&#10003; ${fmtNum(o.can_assign_now)} / ${fmtNum(o.pending_qty)} (Full)</span>`
                      : o.can_assign_now > 0
                      ? `<span class="badge badge-amber">${fmtNum(o.can_assign_now)} / ${fmtNum(o.pending_qty)} Avail</span>`
                      : `<span class="badge badge-rose">0 Avail</span>`;
                  return `
          <tr class="${rowCls}">
            <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${o.id}, this.checked)" ${state.selectedIds.has(o.id) ? "checked" : ""} /></td>
            <td><b>${esc(o.party_code)}</b></td>
            <td><b>${esc(o.item_name)}</b><br><small style="color:#64748b">${esc(o.order_no)} &bull; ${esc(o.order_date)}</small></td>
            <td><span class="badge badge-indigo">${esc(o.dept)}</span></td>
            <td class="num">${o.packing}</td>
            <td class="num"><b>${fmtNum(o.ordered_qty)}</b></td>
            <td class="num" style="color:#2546c7;font-weight:700;">${fmtNum(o.assigned_qty)}</td>
            <td class="num" style="color:#059669;font-weight:700;">${fmtNum(o.dispatched_qty)}</td>
            <td class="num" style="color:#d97706;font-weight:700;">${fmtNum(o.pending_qty)}</td>
            <td>${availBadge}<br><small style="color:#64748b;">Free Stock: ${fmtNum(o.available_stock)}</small></td>
            <td>${statusBadge(o.status)}</td>
            <td style="white-space:nowrap;">
              ${o.pending_qty > 0 ? `<button class="btn btn-primary btn-xs" onclick="openAssignModal(${o.id})">Assign</button>` : ""}
              ${o.assigned_qty > 0 ? `<button class="btn btn-emerald btn-xs" onclick="quickDispatchOrder(${o.id})">Dispatch</button>` : ""}
              <button class="btn btn-soft btn-xs" onclick="openEditOrderModal(${o.id})">Edit</button>
              <button class="btn btn-danger btn-xs" onclick="deleteOrder(${o.id})">Del</button>
            </td>
          </tr>`;
                })
                .join("")
            : `<tr><td colspan="12" style="text-align:center;padding:22px;color:#64748b;">No orders match your filters.</td></tr>`
        }
      </tbody>
    </table>`
    : `
    <table>
      <thead>
        <tr>
          <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
          <th>Party Code</th>
          <th>Identity</th>
          <th class="num">Lines</th>
          <th class="num">Ordered</th>
          <th class="num">Assigned</th>
          <th class="num">Dispatched</th>
          <th class="num">Pending</th>
          <th>Avail For Party</th>
          <th>Completion</th>
          <th>Status</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${
          displayedParties.length
            ? displayedParties
                .map((p) => {
                  const rowCls =
                    p.total_pending > 0 && p.coverable_now >= p.total_pending
                      ? "row-stock-full"
                      : p.coverable_now > 0
                      ? "row-stock-partial"
                      : "";
                  const availBadge =
                    p.total_pending === 0
                      ? `<span class="badge badge-slate">Fulfilled</span>`
                      : p.coverable_now >= p.total_pending
                      ? `<span class="badge badge-emerald">&#10003; ${fmtNum(p.coverable_now)} / ${fmtNum(p.total_pending)} (100% Ready)</span>`
                      : p.coverable_now > 0
                      ? `<span class="badge badge-amber">${fmtNum(p.coverable_now)} / ${fmtNum(p.total_pending)} Avail (${p.ready_lines} line)</span>`
                      : `<span class="badge badge-rose">0 Avail</span>`;
                  return `
          <tr class="${rowCls}">
            <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${p.party_id}, this.checked)" ${state.selectedIds.has(p.party_id) ? "checked" : ""} /></td>
            <td><b>${esc(p.party_code)}</b></td>
            <td>${esc(p.actual_name_display)}</td>
            <td class="num">${p.line_count}</td>
            <td class="num"><b>${fmtNum(p.total_ordered)}</b></td>
            <td class="num" style="color:#2546c7;font-weight:700;">${fmtNum(p.total_assigned)}</td>
            <td class="num" style="color:#059669;font-weight:700;">${fmtNum(p.total_dispatched)}</td>
            <td class="num" style="color:#d97706;font-weight:700;">${fmtNum(p.total_pending)}</td>
            <td>${availBadge}</td>
            <td><div class="prog-wrap"><div class="prog-fill" style="width:${p.completion_pct}%"></div></div> <small>${p.completion_pct}%</small></td>
            <td>${statusBadge(p.status)}</td>
            <td style="white-space:nowrap;">
              <button class="btn btn-primary btn-xs" onclick="jumpToPartyOrders(${p.party_id})">Inspect</button>
              ${p.total_assigned > 0 ? `<button class="btn btn-emerald btn-xs" onclick="openCreateDispatchModal(${p.party_id})">Dispatch</button>` : ""}
              <button class="btn btn-soft btn-xs" onclick="openPartyModal(${p.party_id})">Edit</button>
              <button class="btn btn-danger btn-xs" onclick="deleteParty(${p.party_id})">Del</button>
            </td>
          </tr>`;
                })
                .join("")
            : `<tr><td colspan="12" style="text-align:center;padding:22px;color:#64748b;">No parties match your filters.</td></tr>`
        }
      </tbody>
    </table>`;

  document.getElementById("appContent").innerHTML = `
    <div class="toolbar" style="padding:8px 14px;background:#f4f8ff;">
      <div class="toolbar-group" style="font-size:12px;">
        <strong>Stock Highlight Guide:</strong>
        <span class="badge badge-emerald">&#9632; Green Row = 100% Pending Stock Available</span>
        <span class="badge badge-amber">&#9632; Amber Row = Partial Stock Available</span>
        <span class="badge badge-rose">0 Avail = Need Opening Stock</span>
      </div>
      <div class="toolbar-group">
        <button class="btn ${state.filters.onlyStockAvail ? "btn-emerald" : "btn-soft"} btn-xs" onclick="state.filters.onlyStockAvail=!state.filters.onlyStockAvail;renderOrders()">
          ${state.filters.onlyStockAvail ? "&#10003; Showing Stock Available Only" : `Filter Stock Available (${isLines ? availLinesCount : availPartiesCount})`}
        </button>
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group">
        <div class="subtabs">
          <button class="subtab ${isLines ? "active" : ""}" onclick="state.ordersSubTab='lines';clearSelection();renderOrders()">Order Lines (${displayedOrders.length})</button>
          <button class="subtab ${!isLines ? "active" : ""}" onclick="state.ordersSubTab='parties';clearSelection();renderOrders()">Party Completion (${displayedParties.length})</button>
        </div>
        <input class="input" id="ordSearchInp" placeholder="Type to search item, party..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderOrders)" />
        ${
          isLines
            ? `
          ${renderComboHtml("ordDeptCombo", "All Depts...")}
          ${renderComboHtml("ordPartyCombo", "Search Party Code...")}
          <select class="select" onchange="state.filters.status=this.value;renderOrders()">
            <option value="">All Status</option>
            ${["Pending", "Partial", "Ready to Dispatch", "Dispatched"].map((s) => `<option value="${s}" ${state.filters.status === s ? "selected" : ""}>${s}</option>`).join("")}
          </select>`
            : ""
        }
        <button class="btn btn-soft btn-xs" onclick="state.filters.search='';state.filters.dept='';state.filters.party_id='';state.filters.status='';state.filters.onlyStockAvail=false;renderOrders()">Reset</button>
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="${isLines ? "bulkDeleteOrders()" : "bulkDeletePartiesFromDash()"}">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('${isLines ? "orders" : "party_summary"}', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('${isLines ? "orders" : "party_summary"}', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap"><div class="table-scroll">${tableHtml}</div></div>
  `;

  if (isLines) {
    initCombo(
      "ordDeptCombo",
      [{ value: "", label: "All Depts" }].concat(state.departments.map((d) => ({ value: d, label: d }))),
      state.filters.dept,
      (v) => {
        state.filters.dept = v;
        renderOrders();
      }
    );
    initCombo(
      "ordPartyCombo",
      [{ value: "", label: "All Parties" }].concat(pData.parties.map((p) => ({ value: String(p.party_id), label: p.party_code }))),
      state.filters.party_id,
      (v) => {
        state.filters.party_id = v;
        renderOrders();
      }
    );
  }
}

async function openAssignModal(orderId) {
  const o = state.cache.orders.find((x) => x.id === orderId);
  if (!o) return;
  const maxAllowed = Math.min(o.pending_qty, o.available_stock);
  openModal(
    `Assign Stock — ${o.party_code}`,
    `
      <div class="inner-box" style="font-size:13px;">
        <div><b>Item:</b> ${esc(o.item_name)} (${esc(o.dept)}, Pack ${o.packing})</div>
        <div style="margin-top:4px;">Ordered: <b>${o.ordered_qty}</b> &bull; Assigned: <b>${o.assigned_qty}</b> &bull; Pending: <b>${o.pending_qty}</b></div>
        <div style="margin-top:4px;">Available Free Stock: <b style="color:${o.available_stock > 0 ? "#059669" : "#dc2626"}">${o.available_stock} box(es)</b></div>
      </div>
      <div class="form-grid">
        <div class="field">
          <label>Boxes to Assign (Strictly Stock Locked)</label>
          <input type="number" class="input" id="assignQtyInput" min="1" max="${Math.max(1, o.pending_qty)}" value="${Math.max(1, maxAllowed || o.pending_qty)}" />
        </div>
        <div class="field">
          <label>Action</label>
          <select class="select" id="assignDispatchMode">
            <option value="assign_only">Assign &amp; Lock Stock</option>
            <option value="assign_and_dispatch">Assign &amp; Dispatch Now</option>
          </select>
        </div>
      </div>
    `,
    `
      ${o.assigned_qty > 0 ? `<button class="btn btn-soft" onclick="unassignOrder(${o.id}, ${o.assigned_qty})">Release (${o.assigned_qty})</button>` : ""}
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitAssign(${o.id}, ${o.party_id})">Confirm</button>
    `
  );
}

async function submitAssign(orderId, partyId) {
  const qty = Number(document.getElementById("assignQtyInput").value || 0);
  const mode = document.getElementById("assignDispatchMode").value;
  try {
    if (mode === "assign_and_dispatch") {
      const res = await api("/api/dispatches", {
        method: "POST",
        body: JSON.stringify({
          party_id: partyId,
          dispatch_date: state.today,
          status: "Dispatched",
          remarks: "Direct dispatch",
          items: [{ order_id: orderId, qty }],
        }),
      });
      toast(`Dispatched ${qty} box(es)! Ref ${res.challan_no}.`);
    } else {
      await api("/api/orders/assign", { method: "POST", body: JSON.stringify({ order_id: orderId, qty }) });
      toast(`Assigned ${qty} box(es) & locked inventory.`);
    }
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function unassignOrder(orderId, qty) {
  try {
    await api("/api/orders/unassign", { method: "POST", body: JSON.stringify({ order_id: orderId, qty }) });
    toast(`Released ${qty} box(es) back to free stock.`);
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function quickDispatchOrder(orderId) {
  const o = state.cache.orders.find((x) => x.id === orderId);
  if (o) openCreateDispatchModal(o.party_id);
}

async function openNewOrderModal() {
  const [pRes, iRes] = await Promise.all([api("/api/parties"), api("/api/inventory")]);
  const parties = pRes.parties;
  const skus = iRes.items;
  openModal(
    "Create New Order Line",
    `
      <div class="form-grid">
        <div class="field">
          <label>Party Code (Searchable)</label>
          ${renderComboHtml("newOrdPartyCombo", "Type Party Code...")}
        </div>
        <div class="field">
          <label>Order Date</label>
          <input type="date" class="input" id="newOrdDate" value="${state.today}" />
        </div>
        <div class="field full">
          <label>Item / SKU (Searchable)</label>
          ${renderComboHtml("newOrdSkuCombo", "Type item name, dept, or packing...")}
        </div>
        <div class="field">
          <label>Ordered Qty (Boxes)</label>
          <input type="number" class="input" id="newOrdQty" min="1" value="20" />
        </div>
        <div class="field">
          <label>Assign Immediately (Optional)</label>
          <input type="number" class="input" id="newOrdAssign" min="0" value="0" />
        </div>
        <div class="field">
          <label>Priority</label>
          <select class="select" id="newOrdPriority">
            <option value="Normal">Normal</option>
            <option value="High">High</option>
            <option value="Urgent">Urgent</option>
          </select>
        </div>
        <div class="field">
          <label>Notes</label>
          <input class="input" id="newOrdNotes" placeholder="Optional remarks" />
        </div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitNewOrder()">Save Order</button>
    `
  );

  initCombo(
    "newOrdPartyCombo",
    parties.map((p) => ({ value: String(p.party_id), label: p.party_code })),
    parties[0] ? String(parties[0].party_id) : ""
  );
  initCombo(
    "newOrdSkuCombo",
    skus.map((s) => ({
      value: String(s.id),
      label: `${s.item_name} | ${s.dept} | Pack ${s.packing} (Avail: ${s.available_stock})`,
    })),
    skus[0] ? String(skus[0].id) : ""
  );
}

async function submitNewOrder() {
  try {
    await api("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        party_id: Number(document.getElementById("newOrdPartyCombo").value),
        order_date: document.getElementById("newOrdDate").value,
        sku_id: Number(document.getElementById("newOrdSkuCombo").value),
        ordered_qty: Number(document.getElementById("newOrdQty").value),
        assigned_qty: Number(document.getElementById("newOrdAssign").value || 0),
        priority: document.getElementById("newOrdPriority").value,
        notes: document.getElementById("newOrdNotes").value,
      }),
    });
    toast("New order created.");
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function openEditOrderModal(orderId) {
  const o = state.cache.orders.find((x) => x.id === orderId);
  if (!o) return;
  openModal(
    `Edit Order — ${o.party_code}`,
    `
      <div class="form-grid">
        <div class="field"><label>Order No</label><input class="input" id="edOrdNo" value="${esc(o.order_no)}" /></div>
        <div class="field"><label>Order Date</label><input type="date" class="input" id="edOrdDate" value="${esc(o.order_date)}" /></div>
        <div class="field"><label>Ordered Qty</label><input type="number" class="input" id="edOrdQty" min="${Math.max(1, o.dispatched_qty)}" value="${o.ordered_qty}" /></div>
        <div class="field"><label>Assigned Qty (Avail Free: ${o.available_stock})</label><input type="number" class="input" id="edOrdAssign" min="0" value="${o.assigned_qty}" /></div>
        <div class="field"><label>Priority</label>
          <select class="select" id="edOrdPrio">
            ${["Normal", "High", "Urgent"].map((p) => `<option value="${p}" ${o.priority === p ? "selected" : ""}>${p}</option>`).join("")}
          </select>
        </div>
        <div class="field"><label>Notes</label><input class="input" id="edOrdNotes" value="${esc(o.notes)}" /></div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitEditOrder(${o.id})">Update Order</button>
    `
  );
}

async function submitEditOrder(orderId) {
  try {
    await api(`/api/orders/${orderId}`, {
      method: "PUT",
      body: JSON.stringify({
        order_no: document.getElementById("edOrdNo").value,
        order_date: document.getElementById("edOrdDate").value,
        ordered_qty: Number(document.getElementById("edOrdQty").value),
        assigned_qty: Number(document.getElementById("edOrdAssign").value),
        priority: document.getElementById("edOrdPrio").value,
        notes: document.getElementById("edOrdNotes").value,
      }),
    });
    toast("Order updated.");
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteOrder(orderId) {
  if (!confirm("Delete this order line?")) return;
  try {
    await api(`/api/orders/${orderId}`, { method: "DELETE" });
    toast("Order deleted.");
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function bulkDeleteOrders() {
  if (!confirm(`Delete ${state.selectedIds.size} selected order line(s)?`)) return;
  try {
    await api("/api/orders/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) });
    toast("Selected orders deleted.");
    clearSelection();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 3. DAILY OPENING BALANCE (SEPARATE, NO DEMAND, WITH VISUALS) --------------------

async function renderOpeningBalance() {
  const qs = new URLSearchParams();
  if (state.filters.dept) qs.set("dept", state.filters.dept);
  if (state.filters.search) qs.set("search", state.filters.search);

  const data = await api(`/api/opening-balance/summary?${qs.toString()}`);
  state.cache.opening = data;
  state.cache.inventory = data.items;
  const k = data.kpis;
  const isEntry = state.openingSubTab === "entry";
  const allIds = isEntry ? data.items.map((x) => x.id) : data.logs.map((l) => l.id);

  const deptColors = ["#2546c7", "#059669", "#d97706", "#0284c7", "#7c3aed"];
  const deptSegs = data.dept_stock.map((d, i) => ({
    label: `${d.dept} (${d.skus_with_stock}/${d.total_skus} SKUs)`,
    value: d.on_hand,
    color: deptColors[i % deptColors.length],
  }));

  const maxStock = Math.max(...data.top_stocked.map((x) => x.stock_on_hand), 1);

  const tableHtml = isEntry
    ? `
    <table>
      <thead>
        <tr>
          <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
          <th>Item Name</th>
          <th>Dept</th>
          <th class="num">Packing</th>
          <th class="num">Last Opening</th>
          <th>Opening Date</th>
          <th class="num">On Hand</th>
          <th class="num">Locked (Assigned)</th>
          <th class="num">Available Free</th>
          <th>Quick Add / Set</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${data.items
          .map(
            (s) => `
          <tr>
            <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${s.id}, this.checked)" /></td>
            <td><b>${esc(s.item_name)}</b></td>
            <td><span class="badge badge-indigo">${esc(s.dept)}</span></td>
            <td class="num">${s.packing}</td>
            <td class="num">${fmtNum(s.last_opening_balance)}</td>
            <td>${esc(s.last_opening_date || "-")}</td>
            <td class="num"><b>${fmtNum(s.stock_on_hand)}</b></td>
            <td class="num" style="color:#2546c7;font-weight:700;">${fmtNum(s.total_assigned)}</td>
            <td class="num" style="color:#059669;font-weight:800;">${fmtNum(s.available_stock)}</td>
            <td style="white-space:nowrap;">
              <button class="btn btn-emerald btn-xs" onclick="openSingleOpeningModal(${s.id})">+ Add / Set Stock</button>
            </td>
            <td style="white-space:nowrap;">
              <button class="btn btn-soft btn-xs" onclick="openSkuModal(${s.id})">Edit</button>
              <button class="btn btn-danger btn-xs" onclick="deleteSku(${s.id})">Del</button>
            </td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`
    : `
    <table>
      <thead>
        <tr>
          <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
          <th>Date</th>
          <th>Item Name</th>
          <th>Dept</th>
          <th class="num">Pack</th>
          <th>Entry Type</th>
          <th class="num">Qty Change</th>
          <th class="num">Prev</th>
          <th class="num">New Stock</th>
          <th>Note</th>
        </tr>
      </thead>
      <tbody>
        ${data.logs
          .map(
            (l) => `
          <tr>
            <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${l.id}, this.checked)" /></td>
            <td>${esc(l.log_date)}</td>
            <td><b>${esc(l.item_name)}</b></td>
            <td>${esc(l.dept)}</td>
            <td class="num">${l.packing}</td>
            <td>${statusBadge(l.entry_type)}</td>
            <td class="num" style="color:${l.qty_change >= 0 ? "#059669" : "#dc2626"};font-weight:700;">${l.qty_change >= 0 ? "+" : ""}${fmtNum(l.qty_change)}</td>
            <td class="num">${fmtNum(l.previous_stock)}</td>
            <td class="num"><b>${fmtNum(l.resulting_stock)}</b></td>
            <td>${esc(l.note)}</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;

  document.getElementById("appContent").innerHTML = `
    <div class="kpi-strip">
      <div class="kpi-box accent-blue">
        <div class="kpi-head"><span class="kpi-title">Total On-Hand</span><span class="kpi-badge-sm">${k.stocked_skus}/${k.total_skus} SKUs</span></div>
        <div class="kpi-val">${fmtNum(k.total_on_hand)}</div>
        <div class="kpi-sub">Physical stock in warehouse</div>
      </div>
      <div class="kpi-box accent-green">
        <div class="kpi-head"><span class="kpi-title">Available Free</span><span class="kpi-badge-sm">Ready</span></div>
        <div class="kpi-val">${fmtNum(k.total_available)}</div>
        <div class="kpi-sub">Unassigned stock ready to use</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">Locked (Assigned)</span><span class="kpi-badge-sm">Reserved</span></div>
        <div class="kpi-val" style="color:#2546c7;">${fmtNum(k.total_assigned)}</div>
        <div class="kpi-sub">Blocked for pending orders</div>
      </div>
      <div class="kpi-box accent-amber">
        <div class="kpi-head"><span class="kpi-title">Added Today</span><span class="kpi-badge-sm">${esc(data.today)}</span></div>
        <div class="kpi-val" style="color:#d97706;">+${fmtNum(k.today_added)}</div>
        <div class="kpi-sub">${k.today_skus_updated} SKU(s) updated today</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">Bulk Sheet Entry</span><span class="kpi-badge-sm">Fast</span></div>
        <div style="margin-top:6px;"><button class="btn btn-emerald" style="width:100%;" onclick="openDailyOpeningModal()">+ Open Bulk Entry</button></div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Opening Stock by Department</div>
            <div class="card-sub">Warehouse physical balance split across departments</div>
          </div>
        </div>
        ${
          k.total_on_hand > 0
            ? buildDonutSvg(deptSegs, fmtNum(k.total_on_hand), "On-Hand")
            : `<div class="inner-box" style="text-align:center;padding:24px;color:#64748b;">Warehouse stock is currently 0. Click <b>"+ Open Bulk Entry"</b> above to add today's Opening Balance.</div>`
        }
      </div>

      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Top Stocked Items (Free vs Locked)</div>
            <div class="card-sub">At-a-glance view of available vs reserved inventory per item</div>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;max-height:220px;overflow-y:auto;">
          ${
            data.top_stocked.length
              ? data.top_stocked
                  .map((s) => {
                    const wFree = (s.available_stock / maxStock) * 100;
                    const wLock = (s.total_assigned / maxStock) * 100;
                    return `
                  <div class="inner-box" style="padding:8px 10px;">
                    <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;">
                      <b>${esc(s.item_name)} <small style="color:#64748b;">(P:${s.packing})</small></b>
                      <span>Free: <b style="color:#059669">${s.available_stock}</b> &bull; Locked: <b style="color:#2546c7">${s.total_assigned}</b></span>
                    </div>
                    <div style="height:10px;background:#dde6f3;border-radius:999px;overflow:hidden;display:flex;">
                      <div style="width:${wFree}%;background:#10b981;"></div>
                      <div style="width:${wLock}%;background:#2546c7;"></div>
                    </div>
                  </div>`;
                  })
                  .join("")
              : `<div class="inner-box" style="text-align:center;padding:24px;color:#64748b;">No stocked items yet.</div>`
          }
        </div>
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group">
        <div class="subtabs">
          <button class="subtab ${isEntry ? "active" : ""}" onclick="state.openingSubTab='entry';clearSelection();renderOpeningBalance()">Daily Opening Sheet (${data.items.length})</button>
          <button class="subtab ${!isEntry ? "active" : ""}" onclick="state.openingSubTab='logs';clearSelection();renderOpeningBalance()">Opening &amp; Stock Log (${data.logs.length})</button>
        </div>
        ${
          isEntry
            ? `
          <input class="input" placeholder="Search item, dept, pack..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderOpeningBalance)" />
          ${renderComboHtml("openDeptCombo", "All Depts...")}`
            : ""
        }
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="${isEntry ? "bulkDeleteSkus()" : "toast('Logs are audit history', false)"}">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('${isEntry ? "opening_balance" : "inventory_logs"}', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('${isEntry ? "opening_balance" : "inventory_logs"}', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap"><div class="table-scroll">${tableHtml}</div></div>
  `;

  if (isEntry) {
    initCombo(
      "openDeptCombo",
      [{ value: "", label: "All Depts" }].concat(state.departments.map((d) => ({ value: d, label: d }))),
      state.filters.dept,
      (v) => {
        state.filters.dept = v;
        renderOpeningBalance();
      }
    );
  }
}

// Daily Opening Bulk Modal (NO DEMAND COLUMN as requested!)
async function openDailyOpeningModal() {
  const res = await api("/api/inventory");
  const skus = res.items;
  openModal(
    "Daily Opening Balance — Quick Entry",
    `
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;" class="inner-box">
        <div class="field" style="flex:1;min-width:140px;">
          <label>Opening Date</label>
          <input type="date" class="input" id="bulkOpenDate" value="${state.today}" />
        </div>
        <div class="field" style="flex:1.2;min-width:170px;">
          <label>Entry Mode</label>
          <select class="select" id="bulkOpenMode">
            <option value="add">Add Today's Stock (+)</option>
            <option value="set">Set Total Physical Opening (=)</option>
          </select>
        </div>
        <div class="field" style="flex:1.2;min-width:160px;">
          <label>Search Item / Dept</label>
          <input class="input" placeholder="Type to filter..." oninput="filterOpeningRows(this.value)" />
        </div>
      </div>
      <div class="table-scroll" style="max-height:46vh;border:1px solid var(--border);border-radius:10px;">
        <table>
          <thead>
            <tr><th>Item (Dept / Pack)</th><th class="num">On-Hand</th><th class="num">Locked</th><th class="num">Avail Free</th><th style="width:120px;">Opening Qty</th></tr>
          </thead>
          <tbody id="bulkOpeningTbody">
            ${skus
              .map(
                (s) => `
              <tr data-search="${esc((s.item_name + " " + s.dept + " " + s.packing).toLowerCase())}">
                <td><b>${esc(s.item_name)}</b> <small>(${esc(s.dept)} &bull; P:${s.packing})</small></td>
                <td class="num">${s.stock_on_hand}</td>
                <td class="num" style="color:#2546c7">${s.total_assigned}</td>
                <td class="num" style="color:#059669;font-weight:700;">${s.available_stock}</td>
                <td><input type="number" class="input opening-qty-input" data-sku="${s.id}" min="0" placeholder="0" style="width:100px;" /></td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-emerald" onclick="submitDailyOpeningBulk()">Save Opening Balance</button>
    `,
    true
  );
}

function filterOpeningRows(q) {
  const needle = q.trim().toLowerCase();
  document.querySelectorAll("#bulkOpeningTbody tr").forEach((tr) => {
    tr.style.display = tr.dataset.search.includes(needle) ? "" : "none";
  });
}

async function submitDailyOpeningBulk() {
  const logDate = document.getElementById("bulkOpenDate").value;
  const mode = document.getElementById("bulkOpenMode").value;
  const entries = [];
  document.querySelectorAll(".opening-qty-input").forEach((inp) => {
    const val = inp.value.trim();
    if (val !== "" && Number(val) >= 0) {
      if (mode === "add" && Number(val) === 0) return;
      entries.push({ sku_id: Number(inp.dataset.sku), mode, qty: Number(val), note: "Daily Opening Entry" });
    }
  });
  if (!entries.length) {
    toast("Enter quantity for at least one item.", true);
    return;
  }
  try {
    const res = await api("/api/inventory/opening-balance", {
      method: "POST",
      body: JSON.stringify({ log_date: logDate, entries }),
    });
    toast(`Updated opening balance for ${res.updated} item(s).`);
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function openSingleOpeningModal(skuId) {
  const s = state.cache.inventory.find((x) => x.id === skuId);
  if (!s) return;
  openModal(
    `Opening Stock — ${s.item_name}`,
    `
      <div class="inner-box" style="font-size:13px;">
        On Hand: <b>${s.stock_on_hand}</b> &bull; Locked: <b>${s.total_assigned}</b> &bull; Available Free: <b style="color:#059669">${s.available_stock}</b>
      </div>
      <div class="form-grid">
        <div class="field"><label>Mode</label>
          <select class="select" id="sinOpenMode">
            <option value="add">Add Stock (+)</option>
            <option value="set">Set Total On-Hand (=)</option>
          </select>
        </div>
        <div class="field"><label>Quantity (Boxes)</label><input type="number" class="input" id="sinOpenQty" min="0" value="0" /></div>
        <div class="field"><label>Date</label><input type="date" class="input" id="sinOpenDate" value="${state.today}" /></div>
        <div class="field"><label>Note</label><input class="input" id="sinOpenNote" placeholder="e.g. Morning batch" /></div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-emerald" onclick="submitSingleOpening(${s.id})">Update Stock</button>
    `
  );
}

async function submitSingleOpening(skuId) {
  try {
    await api("/api/inventory/opening-balance", {
      method: "POST",
      body: JSON.stringify({
        log_date: document.getElementById("sinOpenDate").value,
        entries: [
          {
            sku_id: skuId,
            mode: document.getElementById("sinOpenMode").value,
            qty: Number(document.getElementById("sinOpenQty").value || 0),
            note: document.getElementById("sinOpenNote").value,
          },
        ],
      }),
    });
    toast("Opening stock updated.");
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 4. PARTY CODES VAULT (RIGHT BELOW OPENING BALANCE) --------------------

async function renderParties() {
  const qs = state.filters.search ? `?search=${encodeURIComponent(state.filters.search)}` : "";
  const data = await api(`/api/parties${qs}`);
  state.cache.parties = data.parties;
  const allIds = data.parties.map((p) => p.party_id);

  document.getElementById("appContent").innerHTML = `
    <div class="toolbar">
      <div class="toolbar-group">
        <input class="input" placeholder="Search party code or city..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderParties)" />
        <button class="btn btn-primary btn-xs" onclick="openPartyModal(null)">+ Add Party Code</button>
        <span class="badge ${data.privacy_mask_enabled ? "badge-indigo" : "badge-amber"}">
          ${data.privacy_mask_enabled ? "&#128274; Privacy ON (Employees only see Code)" : "&#128275; Privacy OFF (Owner View)"}
        </span>
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeletePartiesFromDash()">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('parties', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('parties', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
              <th>Party Code (Alias)</th>
              <th>Confidential Real Name</th>
              <th>City</th>
              <th class="num">Ordered</th>
              <th class="num">Dispatched</th>
              <th class="num">Pending</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${data.parties
              .map(
                (p) => `
              <tr>
                <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${p.party_id}, this.checked)" /></td>
                <td><b>${esc(p.party_code)}</b></td>
                <td>${esc(p.actual_name_display)}</td>
                <td>${esc(p.city || "-")}</td>
                <td class="num">${fmtNum(p.total_ordered)}</td>
                <td class="num" style="color:#059669">${fmtNum(p.total_dispatched)}</td>
                <td class="num" style="color:#d97706">${fmtNum(p.total_pending)}</td>
                <td>${statusBadge(p.status)}</td>
                <td style="white-space:nowrap;">
                  <button class="btn btn-soft btn-xs" onclick="openPartyModal(${p.party_id})">Edit</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteParty(${p.party_id})">Del</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

async function openPartyModal(partyId) {
  if (!state.cache.parties.length) {
    const r = await api("/api/parties");
    state.cache.parties = r.parties;
  }
  const p = partyId ? state.cache.parties.find((x) => x.party_id === partyId) : null;
  const masked = state.settings.privacy_mask_enabled;

  openModal(
    p ? `Edit Party — ${p.party_code}` : "Add New Party Code",
    `
      <div class="form-grid">
        <div class="field"><label>Party Code (Shown to Employees)</label><input class="input" id="ptyCode" value="${esc(p ? p.party_code : "")}" placeholder="e.g. KRSHN.KAT" /></div>
        <div class="field"><label>Actual Party Name ${masked ? "(Locked)" : "(Owner Only)"}</label><input class="input" id="ptyReal" value="${esc(p && !masked ? p.actual_name : "")}" placeholder="${masked ? "Unlock Privacy to view/edit" : "Real customer name"}" /></div>
        <div class="field"><label>Contact</label><input class="input" id="ptyContact" value="${esc(p ? p.contact : "")}" /></div>
        <div class="field"><label>City</label><input class="input" id="ptyCity" value="${esc(p ? p.city : "")}" /></div>
        <div class="field full"><label>Notes</label><input class="input" id="ptyNotes" value="${esc(p ? p.notes : "")}" /></div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitParty(${partyId || "null"})">Save Party</button>
    `
  );
}

async function submitParty(partyId) {
  const body = {
    party_code: document.getElementById("ptyCode").value,
    actual_name: document.getElementById("ptyReal").value,
    contact: document.getElementById("ptyContact").value,
    city: document.getElementById("ptyCity").value,
    notes: document.getElementById("ptyNotes").value,
  };
  try {
    if (partyId) {
      await api(`/api/parties/${partyId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("Party updated.");
    } else {
      await api("/api/parties", { method: "POST", body: JSON.stringify(body) });
      toast("Party created.");
    }
    state.cache.parties = [];
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteParty(partyId) {
  if (!confirm("Delete this party and its un-dispatched orders?")) return;
  try {
    await api(`/api/parties/${partyId}`, { method: "DELETE" });
    state.cache.parties = [];
    toast("Party deleted.");
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 5. INVENTORY STATUS (SEPARATE WITH HEALTH & SHORTAGE VISUALS) --------------------

async function renderInventory() {
  const qs = new URLSearchParams();
  if (state.filters.dept) qs.set("dept", state.filters.dept);
  if (state.filters.stock_filter) qs.set("stock_filter", state.filters.stock_filter);
  if (state.filters.search) qs.set("search", state.filters.search);

  const [data, allData] = await Promise.all([api(`/api/inventory?${qs.toString()}`), api("/api/inventory")]);
  state.cache.inventory = data.items;
  const all = allData.items;

  const totalOnHand = all.reduce((a, x) => a + x.stock_on_hand, 0);
  const totalAssigned = all.reduce((a, x) => a + x.total_assigned, 0);
  const totalAvail = all.reduce((a, x) => a + x.available_stock, 0);
  const totalShort = all.reduce((a, x) => a + x.shortfall, 0);

  const cntSuff = all.filter((x) => x.health_status === "Sufficient" || x.health_status === "Surplus / Free").length;
  const cntShort = all.filter((x) => x.health_status === "Shortage").length;
  const cntOut = all.filter((x) => x.health_status === "Out of Stock").length;
  const cntZero = all.filter((x) => x.health_status === "Zero / No Demand").length;

  const topShortages = all.filter((x) => x.shortfall > 0).sort((a, b) => b.shortfall - a.shortfall).slice(0, 7);
  const allIds = data.items.map((x) => x.id);

  document.getElementById("appContent").innerHTML = `
    <div class="kpi-strip">
      <div class="kpi-box accent-blue">
        <div class="kpi-head"><span class="kpi-title">Total SKUs</span><span class="kpi-badge-sm">Master</span></div>
        <div class="kpi-val">${all.length}</div>
        <div class="kpi-sub">${cntSuff} healthy &bull; ${cntOut} out of stock</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">On Hand Stock</span><span class="kpi-badge-sm">Physical</span></div>
        <div class="kpi-val">${fmtNum(totalOnHand)}</div>
        <div class="kpi-sub">Total boxes currently inside</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">Assigned (Locked)</span><span class="kpi-badge-sm">Reserved</span></div>
        <div class="kpi-val" style="color:#2546c7;">${fmtNum(totalAssigned)}</div>
        <div class="kpi-sub">Cannot be double-assigned</div>
      </div>
      <div class="kpi-box accent-green">
        <div class="kpi-head"><span class="kpi-title">Available Free</span><span class="kpi-badge-sm">Open</span></div>
        <div class="kpi-val">${fmtNum(totalAvail)}</div>
        <div class="kpi-sub">Ready for new assignments</div>
      </div>
      <div class="kpi-box accent-rose">
        <div class="kpi-head"><span class="kpi-title">Total Shortfall</span><span class="kpi-badge-sm">Gap</span></div>
        <div class="kpi-val">${fmtNum(totalShort)}</div>
        <div class="kpi-sub">${cntShort + cntOut} SKUs need stock</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Inventory Health Status (${all.length} SKUs)</div>
            <div class="card-sub">Instant overview of sufficient, partial, and out-of-stock SKUs</div>
          </div>
        </div>
        ${buildDonutSvg(
          [
            { label: "Sufficient / Surplus", value: cntSuff, color: "#059669" },
            { label: "Partial Shortage", value: cntShort, color: "#f59e0b" },
            { label: "Out of Stock", value: cntOut, color: "#dc2626" },
            { label: "No Pending Demand", value: cntZero, color: "#94a3b8" },
          ],
          `${all.length}`,
          "SKUs"
        )}
      </div>

      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">Critical Stock Shortages</div>
            <div class="card-sub">Items running short against pending order demand</div>
          </div>
          <button class="btn btn-emerald btn-xs" onclick="openDailyOpeningModal()">+ Add Stock</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;max-height:220px;overflow-y:auto;">
          ${
            topShortages.length
              ? topShortages
                  .map((s) => {
                    const pct = s.pending_demand ? Math.round((s.available_stock / s.pending_demand) * 100) : 100;
                    return `
                  <div class="inner-box" style="padding:8px 10px;">
                    <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;">
                      <b>${esc(s.item_name)} <small style="color:#64748b;">(${esc(s.dept)}, P:${s.packing})</small></b>
                      <span>Avail: <b>${s.available_stock}</b> / ${s.pending_demand} &bull; <b style="color:#dc2626">-${s.shortfall}</b></span>
                    </div>
                    <div class="prog-wrap" style="height:7px;">
                      <div style="height:100%;width:${pct}%;background:${pct > 50 ? "#f59e0b" : "#dc2626"};border-radius:999px;"></div>
                    </div>
                  </div>`;
                  })
                  .join("")
              : `<div class="inner-box" style="text-align:center;padding:24px;color:#059669;font-weight:700;">All SKUs have enough stock!</div>`
          }
        </div>
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group">
        <input class="input" placeholder="Search item, dept, pack..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderInventory)" />
        ${renderComboHtml("invDeptCombo", "All Depts...")}
        <select class="select" onchange="state.filters.stock_filter=this.value;renderInventory()">
          <option value="">All Stock Health</option>
          <option value="available" ${state.filters.stock_filter === "available" ? "selected" : ""}>Available &gt; 0</option>
          <option value="shortage" ${state.filters.stock_filter === "shortage" ? "selected" : ""}>Shortage Only</option>
          <option value="assigned" ${state.filters.stock_filter === "assigned" ? "selected" : ""}>Has Locked/Assigned</option>
          <option value="out" ${state.filters.stock_filter === "out" ? "selected" : ""}>Zero Available</option>
        </select>
        <button class="btn btn-primary btn-xs" onclick="openSkuModal(null)">+ New SKU</button>
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteSkus()">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('inventory', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('inventory', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
              <th>Item Name</th>
              <th>Dept</th>
              <th class="num">Pack</th>
              <th class="num">On Hand</th>
              <th class="num">Locked (Assigned)</th>
              <th class="num">Available Free</th>
              <th class="num">Pending Demand</th>
              <th class="num">Shortfall</th>
              <th>Health</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${data.items
              .map(
                (s) => `
              <tr>
                <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${s.id}, this.checked)" /></td>
                <td><b>${esc(s.item_name)}</b></td>
                <td><span class="badge badge-indigo">${esc(s.dept)}</span></td>
                <td class="num">${s.packing}</td>
                <td class="num"><b>${fmtNum(s.stock_on_hand)}</b></td>
                <td class="num" style="color:#2546c7;font-weight:700;">${fmtNum(s.total_assigned)}</td>
                <td class="num" style="color:#059669;font-weight:800;">${fmtNum(s.available_stock)}</td>
                <td class="num">${fmtNum(s.pending_demand)}</td>
                <td class="num" style="color:${s.shortfall > 0 ? "#dc2626" : "#64748b"};font-weight:700;">${s.shortfall > 0 ? "-" + fmtNum(s.shortfall) : "0"}</td>
                <td>${statusBadge(s.health_status)}</td>
                <td style="white-space:nowrap;">
                  <button class="btn btn-soft btn-xs" onclick="openSkuModal(${s.id})">Edit</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteSku(${s.id})">Del</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  initCombo(
    "invDeptCombo",
    [{ value: "", label: "All Depts" }].concat(state.departments.map((d) => ({ value: d, label: d }))),
    state.filters.dept,
    (v) => {
      state.filters.dept = v;
      renderInventory();
    }
  );
}

function openSkuModal(skuId) {
  const s = skuId ? state.cache.inventory.find((x) => x.id === skuId) : null;
  openModal(
    s ? `Edit SKU — ${s.item_name}` : "Add New SKU",
    `
      <div class="form-grid">
        <div class="field full"><label>Item Name</label><input class="input" id="skuName" value="${esc(s ? s.item_name : "")}" /></div>
        <div class="field"><label>Department (Searchable)</label>${renderComboHtml("skuDeptCombo", "Select Department...")}</div>
        <div class="field"><label>Packing</label><input type="number" class="input" id="skuPack" min="1" value="${s ? s.packing : 50}" /></div>
        <div class="field"><label>Stock On Hand</label><input type="number" class="input" id="skuStock" min="0" value="${s ? s.stock_on_hand : 0}" /></div>
        <div class="field"><label>Min Alert Qty</label><input type="number" class="input" id="skuMin" min="0" value="${s ? s.min_alert_qty : 0}" /></div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitSku(${skuId || "null"})">Save SKU</button>
    `
  );
  initCombo(
    "skuDeptCombo",
    state.departments.map((d) => ({ value: d, label: d })),
    s ? s.dept : state.departments[0] || "AMPACK"
  );
}

async function submitSku(skuId) {
  const body = {
    item_name: document.getElementById("skuName").value,
    dept: document.getElementById("skuDeptCombo").value || document.getElementById("inp_skuDeptCombo").value,
    packing: Number(document.getElementById("skuPack").value || 1),
    stock_on_hand: Number(document.getElementById("skuStock").value || 0),
    min_alert_qty: Number(document.getElementById("skuMin").value || 0),
  };
  try {
    if (skuId) {
      await api(`/api/inventory/sku/${skuId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("SKU updated.");
    } else {
      await api("/api/inventory/sku", { method: "POST", body: JSON.stringify(body) });
      toast("SKU created.");
    }
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteSku(skuId) {
  if (!confirm("Delete this SKU?")) return;
  try {
    await api(`/api/inventory/sku/${skuId}`, { method: "DELETE" });
    toast("SKU deleted.");
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function bulkDeleteSkus() {
  if (!confirm(`Delete ${state.selectedIds.size} selected SKU(s)?`)) return;
  try {
    await api("/api/inventory/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) });
    toast("Selected SKUs deleted.");
    clearSelection();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 6. DISPATCH (CLEAN, NO DELIVERY CHALLAN CLUTTER) --------------------

async function renderDispatch() {
  const qs = new URLSearchParams();
  if (state.filters.status) qs.set("status", state.filters.status);
  if (state.filters.search) qs.set("search", state.filters.search);
  const data = await api(`/api/dispatches?${qs.toString()}`);
  state.cache.dispatches = data.dispatches;
  state.cache.readyQueue = data.ready_queue;

  const isQueue = state.dispatchSubTab === "queue";
  const allIds = isQueue ? data.ready_queue.map((o) => o.id) : data.dispatches.map((d) => d.id);

  const readyPartiesMap = new Map();
  data.ready_queue.forEach((o) => {
    if (!readyPartiesMap.has(o.party_id)) readyPartiesMap.set(o.party_id, { code: o.party_code, boxes: 0 });
    readyPartiesMap.get(o.party_id).boxes += o.assigned_qty;
  });

  const tableHtml = isQueue
    ? `
    <table>
      <thead>
        <tr>
          <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
          <th>Party Code</th>
          <th>Item Name</th>
          <th>Dept</th>
          <th class="num">Pack</th>
          <th class="num">Ordered</th>
          <th class="num">Assigned (Ready)</th>
          <th class="num">Dispatched</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${
          data.ready_queue.length
            ? data.ready_queue
                .map(
                  (o) => `
          <tr>
            <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${o.id}, this.checked)" /></td>
            <td><b>${esc(o.party_code)}</b></td>
            <td><b>${esc(o.item_name)}</b></td>
            <td><span class="badge badge-indigo">${esc(o.dept)}</span></td>
            <td class="num">${o.packing}</td>
            <td class="num">${fmtNum(o.ordered_qty)}</td>
            <td class="num" style="color:#059669;font-weight:800;">${fmtNum(o.assigned_qty)}</td>
            <td class="num">${fmtNum(o.dispatched_qty)}</td>
            <td style="white-space:nowrap;">
              <button class="btn btn-emerald btn-xs" onclick="openCreateDispatchModal(${o.party_id})">Dispatch</button>
              <button class="btn btn-soft btn-xs" onclick="openEditOrderModal(${o.id})">Edit</button>
              <button class="btn btn-danger btn-xs" onclick="unassignOrder(${o.id}, ${o.assigned_qty})">Release</button>
            </td>
          </tr>`
                )
                .join("")
            : `<tr><td colspan="9" style="text-align:center;padding:24px;color:#64748b;">No assigned items waiting. Click "+ New Dispatch" to dispatch directly from available stock.</td></tr>`
        }
      </tbody>
    </table>`
    : `
    <table>
      <thead>
        <tr>
          <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
          <th>Dispatch Ref</th>
          <th>Date</th>
          <th>Party Code</th>
          <th class="num">Total Boxes</th>
          <th>Items Dispatched</th>
          <th>Vehicle / Note</th>
          <th>Status</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${
          data.dispatches.length
            ? data.dispatches
                .map(
                  (d) => `
          <tr>
            <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${d.id}, this.checked)" /></td>
            <td><b>${esc(d.challan_no)}</b></td>
            <td>${esc(d.dispatch_date)}</td>
            <td><b>${esc(d.party_code)}</b></td>
            <td class="num"><b>${fmtNum(d.total_boxes)}</b></td>
            <td style="max-width:260px;font-size:12px;">${esc(d.items_summary)}</td>
            <td style="font-size:12px;">${esc(d.vehicle_no || d.remarks || "-")}</td>
            <td>${statusBadge(d.status)}</td>
            <td style="white-space:nowrap;">
              <button class="btn btn-soft btn-xs" onclick="openEditDispatchModal(${d.id})">Edit</button>
              <button class="btn btn-danger btn-xs" onclick="deleteDispatch(${d.id})">Del</button>
            </td>
          </tr>`
                )
                .join("")
            : `<tr><td colspan="9" style="text-align:center;padding:24px;color:#64748b;">No dispatches recorded yet.</td></tr>`
        }
      </tbody>
    </table>`;

  const quickReadyChips = Array.from(readyPartiesMap.entries())
    .map(
      ([pid, info]) =>
        `<button class="btn btn-emerald btn-xs" onclick="openCreateDispatchModal(${pid})">&#128666; Dispatch ${esc(info.code)} (${fmtNum(info.boxes)} box)</button>`
    )
    .join(" ");

  document.getElementById("appContent").innerHTML = `
    ${
      quickReadyChips
        ? `<div class="card" style="padding:11px 15px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong style="font-size:12.5px;">Ready to Dispatch Parties:</strong> ${quickReadyChips}
            </div>
          </div>`
        : ""
    }

    <div class="toolbar">
      <div class="toolbar-group">
        <div class="subtabs">
          <button class="subtab ${isQueue ? "active" : ""}" onclick="state.dispatchSubTab='queue';clearSelection();renderDispatch()">Ready Queue (${data.ready_queue.length})</button>
          <button class="subtab ${!isQueue ? "active" : ""}" onclick="state.dispatchSubTab='history';clearSelection();renderDispatch()">Dispatch History (${data.dispatches.length})</button>
        </div>
        ${
          !isQueue
            ? `
          <input class="input" placeholder="Search party, ref, vehicle..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderDispatch)" />
          <select class="select" onchange="state.filters.status=this.value;renderDispatch()">
            <option value="">All Status</option>
            ${["Dispatched", "Delivered"].map((s) => `<option value="${s}" ${state.filters.status === s ? "selected" : ""}>${s}</option>`).join("")}
          </select>`
            : ""
        }
        <button class="btn btn-primary btn-xs" onclick="openCreateDispatchModal(null)">+ New Dispatch</button>
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="${isQueue ? "bulkDeleteOrders()" : "bulkDeleteDispatches()"}">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('${isQueue ? "orders" : "dispatches"}', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('${isQueue ? "orders" : "dispatches"}', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap"><div class="table-scroll">${tableHtml}</div></div>
  `;
}

async function openCreateDispatchModal(preselectPartyId) {
  const [pRes, oRes] = await Promise.all([api("/api/parties"), api("/api/orders")]);
  const parties = pRes.parties.filter((p) => p.total_ordered > p.total_dispatched);
  const allOrders = oRes.orders;
  const chosenParty = preselectPartyId || (parties[0] ? parties[0].party_id : "");

  openModal(
    "Create Dispatch Entry (Stock Locked)",
    `
      <div class="form-grid">
        <div class="field">
          <label>Party Code (Searchable)</label>
          ${renderComboHtml("dspPartyCombo", "Type Party Code...")}
        </div>
        <div class="field">
          <label>Dispatch Date</label>
          <input type="date" class="input" id="dspDate" value="${state.today}" />
        </div>
        <div class="field">
          <label>Vehicle / Dispatch Info</label>
          <input class="input" id="dspVehicle" placeholder="Optional vehicle or courier note" />
        </div>
        <div class="field">
          <label>Status &amp; Remarks</label>
          <div style="display:flex;gap:6px;">
            <select class="select" id="dspStatus">
              <option value="Dispatched">Dispatched</option>
              <option value="Delivered">Delivered</option>
            </select>
            <input class="input" id="dspRemarks" placeholder="Remarks" style="flex:1" />
          </div>
        </div>
      </div>
      <div class="table-scroll" style="max-height:38vh;border:1px solid var(--border);border-radius:10px;">
        <table>
          <thead>
            <tr><th>Item (Dept / Pack)</th><th class="num">Rem Order</th><th class="num">Assigned</th><th class="num">Avail Free</th><th style="width:110px;">Dispatch Qty</th></tr>
          </thead>
          <tbody id="dspLinesTbody"></tbody>
        </table>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-emerald" onclick="submitCreateDispatch()">Confirm Dispatch</button>
    `,
    true
  );

  window._modalOrdersCache = allOrders;
  initCombo(
    "dspPartyCombo",
    parties.map((p) => ({ value: String(p.party_id), label: `${p.party_code} (Asgn: ${p.total_assigned}, Pend: ${p.total_pending})` })),
    chosenParty ? String(chosenParty) : "",
    (val) => renderDispatchPartyLines(val)
  );
  if (chosenParty) renderDispatchPartyLines(chosenParty);
}

function renderDispatchPartyLines(partyId) {
  const lines = (window._modalOrdersCache || []).filter(
    (o) => String(o.party_id) === String(partyId) && o.ordered_qty - o.dispatched_qty > 0
  );
  const tbody = document.getElementById("dspLinesTbody");
  if (!tbody) return;
  tbody.innerHTML = lines.length
    ? lines
        .map((o) => {
          const rem = o.ordered_qty - o.dispatched_qty;
          const defaultQty = o.assigned_qty > 0 ? o.assigned_qty : 0;
          return `
        <tr>
          <td><b>${esc(o.item_name)}</b> <small>(${esc(o.dept)}, P:${o.packing})</small></td>
          <td class="num">${rem}</td>
          <td class="num" style="color:#2546c7;font-weight:700;">${o.assigned_qty}</td>
          <td class="num" style="color:#059669;font-weight:700;">${o.available_stock}</td>
          <td><input type="number" class="input dsp-line-qty" data-order="${o.id}" min="0" max="${rem}" value="${defaultQty}" style="width:95px;" /></td>
        </tr>`;
        })
        .join("")
    : `<tr><td colspan="5" style="text-align:center;color:#64748b;">No remaining order items for this party.</td></tr>`;
}

async function submitCreateDispatch() {
  const items = [];
  document.querySelectorAll(".dsp-line-qty").forEach((inp) => {
    const q = Number(inp.value || 0);
    if (q > 0) items.push({ order_id: Number(inp.dataset.order), qty: q });
  });
  if (!items.length) {
    toast("Enter dispatch quantity for at least one item.", true);
    return;
  }
  try {
    const res = await api("/api/dispatches", {
      method: "POST",
      body: JSON.stringify({
        party_id: Number(document.getElementById("dspPartyCombo").value),
        dispatch_date: document.getElementById("dspDate").value,
        vehicle_no: document.getElementById("dspVehicle").value,
        status: document.getElementById("dspStatus").value,
        remarks: document.getElementById("dspRemarks").value,
        items,
      }),
    });
    toast(`Dispatched! Reference ${res.challan_no} saved.`);
    closeModal();
    state.dispatchSubTab = "history";
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function openEditDispatchModal(id) {
  const d = state.cache.dispatches.find((x) => x.id === id);
  if (!d) return;
  openModal(
    `Edit Dispatch — ${d.challan_no}`,
    `
      <div class="form-grid">
        <div class="field"><label>Date</label><input type="date" class="input" id="edDspDate" value="${esc(d.dispatch_date)}" /></div>
        <div class="field"><label>Status</label>
          <select class="select" id="edDspStatus">
            ${["Dispatched", "Delivered"].map((s) => `<option value="${s}" ${d.status === s ? "selected" : ""}>${s}</option>`).join("")}
          </select>
        </div>
        <div class="field"><label>Vehicle / Info</label><input class="input" id="edDspVeh" value="${esc(d.vehicle_no)}" /></div>
        <div class="field"><label>Remarks</label><input class="input" id="edDspRem" value="${esc(d.remarks)}" /></div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitEditDispatch(${d.id})">Save Changes</button>
    `
  );
}

async function submitEditDispatch(id) {
  try {
    await api(`/api/dispatches/${id}`, {
      method: "PUT",
      body: JSON.stringify({
        dispatch_date: document.getElementById("edDspDate").value,
        status: document.getElementById("edDspStatus").value,
        vehicle_no: document.getElementById("edDspVeh").value,
        remarks: document.getElementById("edDspRem").value,
      }),
    });
    toast("Dispatch updated.");
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteDispatch(id) {
  if (!confirm("Delete this dispatch record and restore boxes back to inventory?")) return;
  try {
    await api(`/api/dispatches/${id}?restore_stock=true`, { method: "DELETE" });
    toast("Dispatch deleted & stock restored.");
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function bulkDeleteDispatches() {
  if (!confirm(`Delete ${state.selectedIds.size} selected dispatch record(s) and restore stock?`)) return;
  try {
    await api("/api/dispatches/bulk-delete?restore_stock=true", {
      method: "POST",
      body: JSON.stringify({ ids: Array.from(state.selectedIds) }),
    });
    toast("Selected dispatches deleted & stock restored.");
    clearSelection();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 7. SMART ORDER DECIDER (AFTER DISPATCH, OPTIONAL) --------------------

async function renderSmartDecider() {
  const data = await api(`/api/smart-decider?strategy=${encodeURIComponent(state.filters.strategy)}`);
  state.cache.smart = data;

  if (!state.settings.smart_decider_enabled) {
    document.getElementById("appContent").innerHTML = `
      <div class="card" style="text-align:center;padding:38px 22px;">
        <h2>&#9889; Smart Order Decider is Currently OFF</h2>
        <p class="card-sub" style="margin:10px auto 16px;max-width:520px;">
          This advisor is completely optional — you can manage Orders &amp; Dispatch manually anytime, or turn it ON to see which parties can be completed and dispatched fastest based on live stock.
        </p>
        <div><button class="btn btn-primary" onclick="toggleSetting('smart_decider_enabled', true)">Enable Smart Order Decider</button></div>
      </div>
    `;
    return;
  }

  const allIds = data.all_rows.map((r) => r.party_id);
  const unlockCards = (data.recommended_today.length ? data.recommended_today : data.quick_unlock || []).slice(0, 4);
  const showUnlockTitle = data.recommended_today.length
    ? "Finish &amp; Dispatch 100% Today"
    : "Smart Quick-Finish Suggestions (Minor Stock Top-Up Needed)";

  document.getElementById("appContent").innerHTML = `
    <div class="kpi-strip">
      <div class="kpi-box accent-green">
        <div class="kpi-head"><span class="kpi-title">Finish &amp; Dispatch Today</span><span class="kpi-badge-sm">100% Ready</span></div>
        <div class="kpi-val">${data.summary.finish_today_count} Parties</div>
        <div class="kpi-sub">${fmtNum(data.summary.finish_today_boxes)} pending boxes covered</div>
      </div>
      <div class="kpi-box accent-blue">
        <div class="kpi-head"><span class="kpi-title">Coverable Boxes Now</span><span class="kpi-badge-sm">Inventory Match</span></div>
        <div class="kpi-val">${fmtNum(data.summary.total_coverable_boxes || 0)}</div>
        <div class="kpi-sub">${data.summary.already_assigned_ready_count} party already assigned</div>
      </div>
      <div class="kpi-box accent-amber">
        <div class="kpi-head"><span class="kpi-title">Almost Ready (&ge;60%)</span><span class="kpi-badge-sm">Near</span></div>
        <div class="kpi-val" style="color:#d97706;">${data.summary.near_ready_count} Parties</div>
        <div class="kpi-sub">Minor stock addition needed</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">Conflict Alternatives</span><span class="kpi-badge-sm">Shared</span></div>
        <div class="kpi-val">${data.summary.conflict_alternative_count}</div>
        <div class="kpi-sub">Share stock with higher pick</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-head"><span class="kpi-title">Free Pool Available</span><span class="kpi-badge-sm">Stock</span></div>
        <div class="kpi-val" style="color:#0284c7;">${fmtNum(data.summary.total_available_boxes)}</div>
        <div class="kpi-sub">Unreserved boxes in warehouse</div>
      </div>
    </div>

    ${
      unlockCards.length
        ? `
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title">&#9889; ${showUnlockTitle}</div>
            <div class="card-sub">Fastest-to-complete customers based on live inventory and opening balance</div>
          </div>
        </div>
        <div class="grid-2">
          ${unlockCards
            .map((c) => {
              const firstMiss = c.missing_items && c.missing_items[0];
              return `
            <div class="inner-box" style="display:flex;justify-content:space-between;align-items:center;gap:10px;border-left:4px solid ${c.shortfall_qty === 0 ? "#059669" : "#f59e0b"};">
              <div>
                <div style="font-size:13.5px;font-weight:800;color:#152238;">${esc(c.party_code)} &mdash; <span style="color:${c.shortfall_qty === 0 ? "#059669" : "#d97706"}">${c.readiness_pct}% Ready</span></div>
                <div style="font-size:12px;color:#475569;margin-top:3px;">
                  Available Now: <b>${fmtNum(c.coverable_now)} / ${fmtNum(c.total_pending)}</b> pending boxes
                  ${firstMiss ? `<br>Missing: <b style="color:#dc2626;">+${firstMiss.short}</b> of ${esc(firstMiss.item_name)} (P:${firstMiss.packing})` : ""}
                </div>
              </div>
              <div style="display:flex;flex-direction:column;gap:5px;flex-shrink:0;">
                ${c.coverable_now > 0 ? `<button class="btn btn-primary btn-xs" onclick="applySmartParty(${c.party_id}, false)">Assign ${fmtNum(c.coverable_now)}</button>` : ""}
                ${c.shortfall_qty === 0 ? `<button class="btn btn-emerald btn-xs" onclick="applySmartParty(${c.party_id}, true)">Finish &amp; Dispatch</button>` : firstMiss ? `<button class="btn btn-amber btn-xs" onclick="openTopUpSkuModal(${firstMiss.sku_id}, '${esc(firstMiss.item_name)}', ${firstMiss.short})">+ Add ${firstMiss.short} Stock</button>` : ""}
              </div>
            </div>`;
            })
            .join("")}
        </div>
      </div>`
        : ""
    }

    <div class="toolbar">
      <div class="toolbar-group">
        <strong>Strategy:</strong>
        <select class="select" onchange="state.filters.strategy=this.value;toggleSetting('smart_decider_strategy', this.value)">
          <option value="max_parties" ${state.filters.strategy === "max_parties" ? "selected" : ""}>Finish Maximum Parties Today</option>
          <option value="max_boxes" ${state.filters.strategy === "max_boxes" ? "selected" : ""}>Dispatch Maximum Boxes Today</option>
          <option value="fastest_lines" ${state.filters.strategy === "fastest_lines" ? "selected" : ""}>Fewest Pending Items First</option>
        </select>
        <button class="btn btn-soft btn-xs" onclick="toggleSetting('smart_decider_enabled', false)">Turn Off</button>
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeletePartiesFromDash()">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('smart_decider', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('smart_decider', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
              <th>Party Code</th>
              <th>Decision</th>
              <th class="num">Ordered</th>
              <th class="num">Dispatched</th>
              <th class="num">Assigned</th>
              <th class="num">Pending</th>
              <th class="num">Coverable</th>
              <th class="num">Shortfall</th>
              <th>Readiness</th>
              <th>Details / Missing</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${data.all_rows
              .map((r) => {
                const missingTxt = r.missing_items && r.missing_items.length
                  ? r.missing_items.slice(0, 2).map((m) => `${m.item_name} (-${m.short})`).join(", ")
                  : r.reason || "100% ready";
                const rowCls =
                  r.shortfall_qty === 0 && (r.total_pending > 0 || r.total_assigned > 0)
                    ? "row-stock-full"
                    : r.coverable_now > 0
                    ? "row-stock-partial"
                    : "";
                return `
                <tr class="${rowCls}">
                  <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.party_id}, this.checked)" /></td>
                  <td><b>${esc(r.party_code)}</b></td>
                  <td>${statusBadge(r.status_tag)}</td>
                  <td class="num">${fmtNum(r.total_ordered)}</td>
                  <td class="num" style="color:#059669">${fmtNum(r.total_dispatched)}</td>
                  <td class="num" style="color:#2546c7">${fmtNum(r.total_assigned)}</td>
                  <td class="num"><b>${fmtNum(r.total_pending)}</b></td>
                  <td class="num" style="color:#059669;font-weight:700;">${fmtNum(r.coverable_now)}</td>
                  <td class="num" style="color:${r.shortfall_qty > 0 ? "#dc2626" : "#64748b"};font-weight:700;">${fmtNum(r.shortfall_qty)}</td>
                  <td><div class="prog-wrap"><div class="prog-fill" style="width:${r.readiness_pct}%"></div></div> <small>${r.readiness_pct}%</small></td>
                  <td style="max-width:240px;font-size:11.5px;color:#475569;">${esc(missingTxt)}</td>
                  <td style="white-space:nowrap;">
                    ${r.coverable_now > 0 ? `<button class="btn btn-primary btn-xs" onclick="applySmartParty(${r.party_id}, false)">Assign</button>` : ""}
                    ${r.status_tag === "Finish & Dispatch Today" ? `<button class="btn btn-emerald btn-xs" onclick="applySmartParty(${r.party_id}, true)">Finish &amp; Dispatch</button>` : ""}
                    ${r.status_tag === "Assigned & Ready for Dispatch" ? `<button class="btn btn-emerald btn-xs" onclick="openCreateDispatchModal(${r.party_id})">Dispatch</button>` : ""}
                    <button class="btn btn-soft btn-xs" onclick="jumpToPartyOrders(${r.party_id})">Edit</button>
                    <button class="btn btn-danger btn-xs" onclick="deleteParty(${r.party_id})">Del</button>
                  </td>
                </tr>`;
              })
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

async function applySmartParty(partyId, autoDispatch) {
  if (!confirm(autoDispatch ? "Assign & Dispatch this party now?" : "Reserve/Assign coverable items for this party?")) return;
  try {
    const res = await api("/api/smart-decider/apply", {
      method: "POST",
      body: JSON.stringify({ party_id: partyId, strategy: state.filters.strategy, auto_dispatch: autoDispatch }),
    });
    toast(res.challan_no ? `${res.party_code} dispatched (${res.challan_no})!` : `Assigned ${res.newly_assigned_boxes} boxes.`);
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function openTopUpSkuModal(skuId, itemName, suggestedQty) {
  openModal(
    `Quick Stock Top-Up — ${itemName}`,
    `
      <div class="form-grid">
        <div class="field">
          <label>Boxes to Add (+)</label>
          <input type="number" class="input" id="topUpQty" min="1" value="${suggestedQty}" />
        </div>
        <div class="field">
          <label>Date</label>
          <input type="date" class="input" id="topUpDate" value="${state.today}" />
        </div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-emerald" onclick="submitTopUpSku(${skuId})">Add Stock Now</button>
    `
  );
}

async function submitTopUpSku(skuId) {
  try {
    await api("/api/inventory/opening-balance", {
      method: "POST",
      body: JSON.stringify({
        log_date: document.getElementById("topUpDate").value,
        entries: [{ sku_id: skuId, mode: "add", qty: Number(document.getElementById("topUpQty").value || 0), note: "Smart Decider Quick Top-Up" }],
      }),
    });
    toast("Stock added! Smart Decider refreshed.");
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 8. DEPT MASTER --------------------

async function renderDeptMaster() {
  const qs = state.filters.search ? `?search=${encodeURIComponent(state.filters.search)}` : "";
  const data = await api(`/api/departments${qs}`);
  state.cache.depts = data.departments;
  state.departments = data.departments.map((d) => d.dept_code);
  const allIds = data.departments.map((d) => d.id);

  document.getElementById("appContent").innerHTML = `
    <div class="toolbar">
      <div class="toolbar-group">
        <input class="input" placeholder="Search department code, name, head..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderDeptMaster)" />
        <button class="btn btn-primary btn-xs" onclick="openDeptModal(null)">+ Add Department</button>
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteDepts()">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('departments', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('departments', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
              <th>Dept Code</th>
              <th>Department Name</th>
              <th>Description</th>
              <th>Dept Head</th>
              <th class="num">SKUs</th>
              <th class="num">On Hand</th>
              <th class="num">Available</th>
              <th class="num">Ordered</th>
              <th class="num">Dispatched</th>
              <th class="num">Pending</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${data.departments
              .map(
                (d) => `
              <tr>
                <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${d.id}, this.checked)" /></td>
                <td><span class="badge badge-indigo">${esc(d.dept_code)}</span></td>
                <td><b>${esc(d.dept_name)}</b></td>
                <td>${esc(d.description || "-")}</td>
                <td>${esc(d.head_name || "-")}</td>
                <td class="num">${d.sku_count}</td>
                <td class="num">${fmtNum(d.total_on_hand)}</td>
                <td class="num" style="color:#059669;font-weight:700;">${fmtNum(d.available_stock)}</td>
                <td class="num"><b>${fmtNum(d.total_ordered)}</b></td>
                <td class="num" style="color:#059669">${fmtNum(d.total_dispatched)}</td>
                <td class="num" style="color:#d97706">${fmtNum(d.pending_qty)}</td>
                <td style="white-space:nowrap;">
                  <button class="btn btn-soft btn-xs" onclick="openDeptModal(${d.id})">Edit</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteDept(${d.id})">Del</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function openDeptModal(deptId) {
  const d = deptId ? state.cache.depts.find((x) => x.id === deptId) : null;
  openModal(
    d ? `Edit Department — ${d.dept_code}` : "Add New Department",
    `
      <div class="form-grid">
        <div class="field"><label>Dept Code (Unique)</label><input class="input" id="deptCode" value="${esc(d ? d.dept_code : "")}" placeholder="e.g. AMPACK" /></div>
        <div class="field"><label>Department Name</label><input class="input" id="deptName" value="${esc(d ? d.dept_name : "")}" placeholder="e.g. Ampack Paper Cups" /></div>
        <div class="field"><label>Department Head</label><input class="input" id="deptHead" value="${esc(d ? d.head_name : "")}" placeholder="Optional supervisor name" /></div>
        <div class="field"><label>Description</label><input class="input" id="deptDesc" value="${esc(d ? d.description : "")}" placeholder="Product category details" /></div>
      </div>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitDept(${deptId || "null"})">Save Department</button>
    `
  );
}

async function submitDept(deptId) {
  const body = {
    dept_code: document.getElementById("deptCode").value,
    dept_name: document.getElementById("deptName").value,
    head_name: document.getElementById("deptHead").value,
    description: document.getElementById("deptDesc").value,
  };
  try {
    if (deptId) {
      await api(`/api/departments/${deptId}`, { method: "PUT", body: JSON.stringify(body) });
      toast("Department updated.");
    } else {
      await api("/api/departments", { method: "POST", body: JSON.stringify(body) });
      toast("Department created.");
    }
    closeModal();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteDept(deptId) {
  if (!confirm("Delete this department?")) return;
  try {
    await api(`/api/departments/${deptId}`, { method: "DELETE" });
    toast("Department deleted.");
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

async function bulkDeleteDepts() {
  if (!confirm(`Delete ${state.selectedIds.size} selected department(s)?`)) return;
  try {
    await api("/api/departments/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) });
    toast("Selected departments deleted.");
    clearSelection();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 9. REPORTS CENTER --------------------

async function renderReports() {
  const rt = state.reportType;
  const qs = new URLSearchParams();
  if (state.filters.search) qs.set("search", state.filters.search);
  if (state.filters.dept) qs.set("dept", state.filters.dept);
  const data = await api(`/api/reports/${rt}?${qs.toString()}`);
  state.cache.reportRows = data.rows;

  const exportMap = {
    party_completion: "report_party_completion",
    dept_summary: "report_dept_summary",
    inventory_status: "report_inventory_status",
    shortage: "report_shortage",
    dispatch_register: "report_dispatch_register",
    opening_balance_log: "report_opening_balance_log",
  };

  let head = "";
  let body = "";
  let allIds = [];

  if (rt === "party_completion") {
    allIds = data.rows.map((r) => r.party_id);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Party Code</th><th class="num">Lines</th><th class="num">Ordered</th><th class="num">Assigned</th><th class="num">Dispatched</th><th class="num">Pending</th><th>Done %</th><th>Status</th><th>Actions</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.party_id}, this.checked)" /></td>
        <td><b>${esc(r.party_code)}</b></td><td class="num">${r.line_count}</td><td class="num">${fmtNum(r.total_ordered)}</td>
        <td class="num" style="color:#2546c7">${fmtNum(r.total_assigned)}</td><td class="num" style="color:#059669">${fmtNum(r.total_dispatched)}</td>
        <td class="num" style="color:#d97706">${fmtNum(r.total_pending)}</td><td><b>${r.completion_pct}%</b></td><td>${statusBadge(r.status)}</td>
        <td><button class="btn btn-soft btn-xs" onclick="openPartyModal(${r.party_id})">Edit</button> <button class="btn btn-danger btn-xs" onclick="deleteParty(${r.party_id})">Del</button></td>
      </tr>`
      )
      .join("");
  } else if (rt === "dept_summary") {
    allIds = data.rows.map((_, i) => i + 1);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Department</th><th class="num">SKUs</th><th class="num">On Hand</th><th class="num">Available</th><th class="num">Ordered</th><th class="num">Assigned</th><th class="num">Dispatched</th><th class="num">Pending</th><th>Fulfillment %</th></tr>`;
    body = data.rows
      .map(
        (r, i) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${i + 1}, this.checked)" /></td>
        <td><b>${esc(r.dept)}</b></td><td class="num">${r.total_skus}</td><td class="num">${fmtNum(r.total_on_hand)}</td>
        <td class="num" style="color:#059669">${fmtNum(r.available_stock)}</td><td class="num"><b>${fmtNum(r.total_ordered)}</b></td>
        <td class="num" style="color:#2546c7">${fmtNum(r.total_assigned)}</td><td class="num" style="color:#059669">${fmtNum(r.total_dispatched)}</td>
        <td class="num" style="color:#d97706">${fmtNum(r.pending_qty)}</td><td><b>${r.fulfillment_pct}%</b></td>
      </tr>`
      )
      .join("");
  } else if (rt === "inventory_status" || rt === "shortage") {
    allIds = data.rows.map((r) => r.id);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Item Name</th><th>Dept</th><th class="num">Pack</th><th class="num">On Hand</th><th class="num">Assigned</th><th class="num">Available</th><th class="num">Demand</th><th class="num">Shortfall</th><th>Health</th><th>Actions</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.id}, this.checked)" /></td>
        <td><b>${esc(r.item_name)}</b></td><td>${esc(r.dept)}</td><td class="num">${r.packing}</td>
        <td class="num">${fmtNum(r.stock_on_hand)}</td><td class="num">${fmtNum(r.total_assigned)}</td>
        <td class="num" style="color:#059669">${fmtNum(r.available_stock)}</td><td class="num">${fmtNum(r.pending_demand)}</td>
        <td class="num" style="color:#dc2626;font-weight:700;">${fmtNum(r.shortfall)}</td><td>${statusBadge(r.health_status)}</td>
        <td><button class="btn btn-soft btn-xs" onclick="openSkuModal(${r.id})">Edit</button> <button class="btn btn-danger btn-xs" onclick="deleteSku(${r.id})">Del</button></td>
      </tr>`
      )
      .join("");
  } else if (rt === "dispatch_register") {
    allIds = data.rows.map((r) => r.id);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Dispatch Ref</th><th>Date</th><th>Party Code</th><th class="num">Boxes</th><th>Items</th><th>Vehicle / Note</th><th>Status</th><th>Actions</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.id}, this.checked)" /></td>
        <td><b>${esc(r.challan_no)}</b></td><td>${esc(r.dispatch_date)}</td><td><b>${esc(r.party_code)}</b></td>
        <td class="num"><b>${fmtNum(r.total_boxes)}</b></td><td>${esc(r.items_summary)}</td>
        <td>${esc(r.vehicle_no || r.remarks || "-")}</td><td>${statusBadge(r.status)}</td>
        <td><button class="btn btn-soft btn-xs" onclick="openEditDispatchModal(${r.id})">Edit</button> <button class="btn btn-danger btn-xs" onclick="deleteDispatch(${r.id})">Del</button></td>
      </tr>`
      )
      .join("");
  } else {
    allIds = data.rows.map((r) => r.id);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Date</th><th>Item Name</th><th>Dept</th><th class="num">Pack</th><th>Type</th><th class="num">Change</th><th class="num">Prev</th><th class="num">New</th><th>Note</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.id}, this.checked)" /></td>
        <td>${esc(r.log_date)}</td><td><b>${esc(r.item_name)}</b></td><td>${esc(r.dept)}</td><td class="num">${r.packing}</td>
        <td>${statusBadge(r.entry_type)}</td><td class="num">${r.qty_change >= 0 ? "+" : ""}${r.qty_change}</td>
        <td class="num">${r.previous_stock}</td><td class="num"><b>${r.resulting_stock}</b></td><td>${esc(r.note)}</td>
      </tr>`
      )
      .join("");
  }

  const bulkAction =
    rt === "party_completion"
      ? "bulkDeletePartiesFromDash()"
      : rt === "inventory_status" || rt === "shortage"
      ? "bulkDeleteSkus()"
      : rt === "dispatch_register"
      ? "bulkDeleteDispatches()"
      : "toast('Select rows to export Excel/PDF', false)";

  document.getElementById("appContent").innerHTML = `
    <div class="toolbar">
      <div class="toolbar-group">
        <select class="select" onchange="state.reportType=this.value;clearSelection();renderReports()">
          <option value="party_completion" ${rt === "party_completion" ? "selected" : ""}>Party Completion Report</option>
          <option value="dept_summary" ${rt === "dept_summary" ? "selected" : ""}>Department Summary Report</option>
          <option value="inventory_status" ${rt === "inventory_status" ? "selected" : ""}>Full Inventory Status Report</option>
          <option value="shortage" ${rt === "shortage" ? "selected" : ""}>Stock Shortage Report</option>
          <option value="dispatch_register" ${rt === "dispatch_register" ? "selected" : ""}>Dispatch Register Report</option>
          <option value="opening_balance_log" ${rt === "opening_balance_log" ? "selected" : ""}>Opening Balance &amp; Stock Log</option>
        </select>
        <input class="input" placeholder="Type to search report..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderReports)" />
        ${renderComboHtml("repDeptCombo", "All Depts...")}
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="${bulkAction}">Delete Selected</button>
        <button class="btn btn-excel" onclick="exportEntity('${exportMap[rt]}', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('${exportMap[rt]}', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap"><div class="table-scroll"><table><thead>${head}</thead><tbody>${body || `<tr><td colspan="11" style="text-align:center;padding:24px;">No rows found.</td></tr>`}</tbody></table></div></div>
  `;

  initCombo(
    "repDeptCombo",
    [{ value: "", label: "All Depts" }].concat(state.departments.map((d) => ({ value: d, label: d }))),
    state.filters.dept,
    (v) => {
      state.filters.dept = v;
      renderReports();
    }
  );
}

// -------------------- 10. SOFTWARE UPDATE & BACKUPS --------------------

let _updPollTimer = null;

async function renderUpdates() {
  if (_updPollTimer) {
    clearInterval(_updPollTimer);
    _updPollTimer = null;
  }

  const [upd, bRes] = await Promise.all([api("/api/updates/check"), api("/api/backups")]);
  state.cache.updates = upd;
  state.cache.backups = bRes.backups || [];

  const badge = document.getElementById("navUpdateBadge");
  if (badge) badge.style.display = upd.update_available ? "inline-flex" : "none";
  sessionStorage.setItem("smartorder_upd_avail", upd.update_available ? "1" : "0");

  const backups = state.cache.backups;
  const allBackupIds = backups.map((_, idx) => idx + 1);
  window._backupNamesByIdx = backups.map((b) => b.filename);

  const errBanner = upd.error
    ? `<div class="card" style="background:#fffbeb;border-color:#fcd34d;color:#92400e;flex-direction:row;align-items:center;gap:10px;padding:12px 16px;">
         <span>&#9888;</span><span>${esc(upd.error)}</span>
       </div>`
    : "";

  const actionBoxHtml = (isUpdateAvail) => `
    <div class="inner-box" style="background:#edf5f0;border:1px solid #b7e4c7;padding:15px;">
      <div id="btnGroupInitial" style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;">
        <div>
          <div style="font-weight:700;font-size:13.5px;">
            ${
              isUpdateAvail
                ? upd.is_downloaded
                  ? "The update is ready to install"
                  : "Install the latest version"
                : `Latest Setup Package (v${esc(upd.latest_version)}${upd.filesize_mb ? " &middot; " + esc(upd.filesize_mb) : ""})`
            }
          </div>
          <div style="font-size:12px;color:var(--text-muted);margin-top:3px;">
            ${
              isUpdateAvail
                ? "The setup window will open on this computer. Choose Next, Install, then Finish. Your data will be kept."
                : "Need to reinstall or refresh your installed copy? Download and run the latest setup directly — your database stays safe."
            }
          </div>
        </div>
        ${
          isUpdateAvail && upd.is_downloaded
            ? `<button id="btnStartUpdate" type="button" class="btn btn-emerald" onclick="applyUpdateInstallation()">&#9654; Open Setup</button>`
            : `<button id="btnStartUpdate" type="button" class="btn btn-emerald" onclick="startUpdateDownload('${esc(upd.download_url)}', '${esc(upd.latest_version)}')">&#11015; ${isUpdateAvail ? "Download and Install" : "Download &amp; Install Setup"}</button>`
        }
      </div>

      <div id="progressSection" style="display:none;">
        <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:6px;">
          <span id="progressStatusText" style="font-weight:700;">${isUpdateAvail ? "Downloading the update" : "Downloading the setup"}</span>
          <span id="progressPercent" style="font-weight:700;color:#059669;">0%</span>
        </div>
        <div class="prog-wrap" style="height:8px;margin-bottom:6px;">
          <div id="progressBar" class="prog-fill" style="width:0%;background:#059669;"></div>
        </div>
        <div style="display:flex;justify-content:space-between;font-size:11.5px;color:var(--text-muted);">
          <span id="downloadSizeInfo">0 MB</span>
          <span id="downloadSpeedInfo">Connecting</span>
        </div>
      </div>

      <div id="installingSection" style="display:none;text-align:center;padding:8px 0;">
        <div style="width:40px;height:40px;border-radius:10px;background:#059669;color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:18px;margin-bottom:8px;">&#10003;</div>
        <h4 style="font-size:15px;font-weight:700;margin-bottom:4px;">The setup window is open</h4>
        <p style="font-size:12px;color:var(--text-muted);margin-bottom:12px;">
          Stay on that window and choose Next, then Install, then Finish. There is no need to open the Downloads folder.
        </p>
        <button type="button" class="btn btn-emerald" onclick="applyUpdateInstallation()">Open the setup window again</button>
      </div>
    </div>
  `;

  const mainStatusCard = upd.update_available
    ? `
    <div class="card">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:14px;">
        <div style="display:flex;align-items:center;gap:13px;">
          <div style="width:44px;height:44px;border-radius:11px;background:#dcfce7;color:#059669;display:flex;align-items:center;justify-content:center;font-size:20px;">&#8599;</div>
          <div>
            <span class="badge badge-emerald">New release</span>
            <h4 style="font-size:16px;font-weight:700;margin:6px 0 3px;">${esc(upd.title)}</h4>
            <div style="font-size:12px;color:var(--text-muted);">
              Version ${esc(upd.latest_version)}
              ${upd.release_date ? " &middot; Released " + esc(upd.release_date) : ""}
              ${upd.filesize_mb && upd.filesize_mb !== "Setup" ? " &middot; " + esc(upd.filesize_mb) : ""}
            </div>
          </div>
        </div>
        <div style="text-align:right;">
          <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--text-muted);">Installed version</div>
          <div style="font-size:18px;font-weight:800;">v${esc(upd.current_version)}</div>
        </div>
      </div>
      ${upd.summary ? `<p style="font-size:13px;line-height:1.5;">${esc(upd.summary)}</p>` : ""}
      ${actionBoxHtml(true)}
    </div>`
    : `
    <div class="card">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;">
        <div style="display:flex;align-items:center;gap:13px;">
          <div style="width:44px;height:44px;border-radius:11px;background:#059669;color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;">&#10003;</div>
          <div>
            <h4 style="font-size:16px;font-weight:700;margin-bottom:3px;">You are using the latest version</h4>
            <p style="font-size:12.5px;color:var(--text-muted);">SmartOrder Pro is up to date. A newer release will appear automatically when published.</p>
          </div>
        </div>
        <div style="text-align:right;">
          <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--text-muted);">Current version</div>
          <div style="font-size:18px;font-weight:800;color:#059669;">v${esc(upd.current_version)}</div>
          <div style="font-size:11.5px;color:var(--text-muted);">Last checked ${esc(upd.checked_at)}</div>
        </div>
      </div>
      ${upd.download_url ? actionBoxHtml(false) : ""}
    </div>`;

  const highlightsHtml =
    upd.highlights && upd.highlights.length
      ? `
    <div class="card">
      <div class="card-head">
        <div class="card-title">What is included in this release</div>
        <div class="toolbar-group">
          <button class="btn btn-excel btn-xs" onclick="exportEntity('updates', 'xlsx')">Excel</button>
          <button class="btn btn-pdf btn-xs" onclick="exportEntity('updates', 'pdf')">PDF</button>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:9px;">
        ${upd.highlights
          .map((item) => {
            const cls = item.category === "fix" ? "badge-rose" : item.category === "new" || item.category === "feature" ? "badge-emerald" : "badge-indigo";
            return `
          <div class="inner-box" style="display:flex;align-items:flex-start;gap:12px;">
            <span class="badge ${cls}" style="margin-top:2px;">${esc(item.badge || "Update")}</span>
            <div>
              <div style="font-weight:700;font-size:13px;">${esc(item.title)}</div>
              <div style="font-size:12px;color:var(--text-muted);margin-top:2px;">${esc(item.detail)}</div>
            </div>
          </div>`;
          })
          .join("")}
      </div>
    </div>`
      : "";

  const historyHtml =
    upd.history && upd.history.length
      ? `
    <div class="card">
      <div class="card-title">Earlier releases</div>
      <div style="display:flex;flex-direction:column;gap:12px;">
        ${upd.history
          .map(
            (item) => `
          <div style="border-left:3px solid #10b981;padding-left:12px;">
            <div style="font-weight:700;font-size:13.5px;">${esc(item.title)}</div>
            <div style="font-size:11.5px;color:var(--text-muted);">${esc(item.release_date)}</div>
            <div style="font-size:12.5px;margin-top:3px;">${esc(item.summary)}</div>
          </div>`
          )
          .join("")}
      </div>
    </div>`
      : "";

  document.getElementById("appContent").innerHTML = `
    <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;">
      <div>
        <h2 style="font-size:19px;font-weight:800;">&#128640; Software Update</h2>
        <p style="font-size:12.5px;color:var(--text-muted);margin-top:2px;">Check for a new release, review what has changed, and install it on this computer.</p>
      </div>
      <button id="btnCheckUpdates" type="button" class="btn btn-soft" onclick="manualCheckUpdates()">
        <span id="checkSpinner" style="display:none;">&#8987;</span>
        <span>&#128260; Check for Updates</span>
      </button>
    </div>

    ${errBanner}
    ${mainStatusCard}
    ${highlightsHtml}
    ${historyHtml}

    <div class="toolbar">
      <div class="toolbar-group">
        <strong>SQLite Data Backups (${backups.length})</strong>
        <button class="btn btn-emerald btn-xs" onclick="createManualBackup()">+ Create Backup Now</button>
        <button class="btn btn-amber btn-xs" onclick="cleanAllDataStart()">&#129529; Fresh Clean Start (Clear All Data)</button>
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteBackups()">Delete Selected</button>
      </div>
      <div class="toolbar-group">
        <button class="btn btn-excel" onclick="exportEntity('backups', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('backups', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap">
      <div class="table-scroll" style="max-height:30vh;">
        <table>
          <thead>
            <tr>
              <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allBackupIds.join(",")}])" /></th>
              <th>Backup Filename</th>
              <th>Label</th>
              <th>Created At</th>
              <th class="num">Size (KB)</th>
              <th>Integrity</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${
              backups.length
                ? backups
                    .map(
                      (b, idx) => `
              <tr>
                <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${idx + 1}, this.checked)" /></td>
                <td><b>${esc(b.filename)}</b></td>
                <td>${statusBadge(b.label)}</td>
                <td>${esc(b.created_at)}</td>
                <td class="num">${b.size_kb} KB</td>
                <td><span class="badge badge-emerald">${esc(b.integrity || "ok")}</span></td>
                <td style="white-space:nowrap;">
                  <button class="btn btn-primary btn-xs" onclick="restoreBackup('${esc(b.filename)}')">Restore</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteBackupFile('${esc(b.filename)}')">Del</button>
                </td>
              </tr>`
                    )
                    .join("")
                : `<tr><td colspan="7" style="text-align:center;padding:18px;color:#64748b;">No backups yet. Click "+ Create Backup Now" or start an update.</td></tr>`
            }
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function manualCheckUpdates() {
  const btn = document.getElementById("btnCheckUpdates");
  const spinner = document.getElementById("checkSpinner");
  if (btn) btn.disabled = true;
  if (spinner) spinner.style.display = "inline-block";
  sessionStorage.removeItem("smartorder_upd_avail");
  fetch("/api/updates/check")
    .then((r) => r.json())
    .then(() => renderUpdates())
    .catch(() => {
      if (spinner) spinner.style.display = "none";
      if (btn) btn.disabled = false;
      toast("Could not reach the update service. Check your internet connection.", true);
    });
}

function resetUpdateUI() {
  if (_updPollTimer) {
    clearInterval(_updPollTimer);
    _updPollTimer = null;
  }
  const initBox = document.getElementById("btnGroupInitial");
  const progBox = document.getElementById("progressSection");
  const instBox = document.getElementById("installingSection");
  if (initBox) initBox.style.display = "flex";
  if (progBox) progBox.style.display = "none";
  if (instBox) instBox.style.display = "none";
}

function startUpdateDownload(url, version) {
  const initBox = document.getElementById("btnGroupInitial");
  const progBox = document.getElementById("progressSection");
  if (initBox) initBox.style.display = "none";
  if (progBox) progBox.style.display = "block";

  fetch("/api/updates/download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ download_url: url, version: version }),
  })
    .then((res) => res.json())
    .then((data) => {
      if (data.success) {
        _updPollTimer = setInterval(checkDownloadProgress, 500);
      } else {
        toast(data.message || "The download could not be started.", true);
        resetUpdateUI();
      }
    })
    .catch(() => {
      toast("The download could not be started.", true);
      resetUpdateUI();
    });
}

function checkDownloadProgress() {
  fetch("/api/updates/status")
    .then((res) => res.json())
    .then((st) => {
      if (st.status === "downloading") {
        const pct = st.progress || 0;
        const bar = document.getElementById("progressBar");
        const pctEl = document.getElementById("progressPercent");
        const szEl = document.getElementById("downloadSizeInfo");
        const spEl = document.getElementById("downloadSpeedInfo");
        if (bar) bar.style.width = pct + "%";
        if (pctEl) pctEl.innerText = pct + "%";
        if (szEl) szEl.innerText = (st.downloaded_mb || 0) + " MB / " + (st.total_mb || 0) + " MB";
        if (spEl) spEl.innerText = st.speed || "Downloading";
      } else if (st.status === "completed") {
        clearInterval(_updPollTimer);
        _updPollTimer = null;
        const txt = document.getElementById("progressStatusText");
        if (txt) txt.innerText = "Download complete";
        setTimeout(applyUpdateInstallation, 800);
      } else if (st.status === "error") {
        clearInterval(_updPollTimer);
        _updPollTimer = null;
        toast(st.error_message || "The download did not complete.", true);
        resetUpdateUI();
      }
    });
}

function applyUpdateInstallation() {
  const initBox = document.getElementById("btnGroupInitial");
  const progBox = document.getElementById("progressSection");
  const instBox = document.getElementById("installingSection");
  if (initBox) initBox.style.display = "none";
  if (progBox) progBox.style.display = "none";
  if (instBox) instBox.style.display = "block";
  fetch("/api/updates/install", { method: "POST" })
    .then((res) => res.json())
    .then((data) => {
      if (data.success) toast(data.message);
      else toast(data.message || "Could not launch setup.", true);
    })
    .catch(() => toast("Setup launch error.", true));
}

async function createManualBackup() {
  try {
    const res = await api("/api/backups/create?label=manual", { method: "POST" });
    toast(`Backup saved: ${res.backup.filename}`);
    renderUpdates();
  } catch (e) {
    toast(e.message, true);
  }
}

async function cleanAllDataStart() {
  if (!confirm("Clear ALL orders, inventory, opening balance, dispatches, and parties for a Fresh Clean Start? An automatic SQLite backup will be saved first.")) return;
  try {
    const res = await api("/api/system/clean-all-data", { method: "POST" });
    toast(res.message);
    renderUpdates();
  } catch (e) {
    toast(e.message, true);
  }
}

async function restoreBackup(filename) {
  if (!confirm(`Restore database from '${filename}'? A pre-restore safety backup will be created automatically first.`)) return;
  try {
    const res = await api(`/api/backups/restore/${encodeURIComponent(filename)}`, { method: "POST" });
    toast(res.message);
    renderUpdates();
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteBackupFile(filename) {
  if (!confirm(`Delete backup '${filename}'?`)) return;
  try {
    await api(`/api/backups/${encodeURIComponent(filename)}`, { method: "DELETE" });
    toast("Backup deleted.");
    renderUpdates();
  } catch (e) {
    toast(e.message, true);
  }
}

async function bulkDeleteBackups() {
  const names = Array.from(state.selectedIds)
    .map((idx) => (window._backupNamesByIdx || [])[idx - 1])
    .filter(Boolean);
  if (!names.length) return;
  if (!confirm(`Delete ${names.length} selected backup(s)?`)) return;
  try {
    await api("/api/backups/bulk-delete", { method: "POST", body: JSON.stringify({ filenames: names }) });
    toast("Selected backups deleted.");
    clearSelection();
    renderUpdates();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- Excel Import Modal --------------------

function openImportExcelModal() {
  openModal(
    "Import Matrix Order Sheet (.xlsx)",
    `
      <p style="font-size:13px;color:var(--text-muted);">
        Upload your matrix Order Sheet (ITEM NAME, DEPT, PACKING, Party Code columns). Our importer automatically fixes Excel SUM formula errors and registers new Departments &amp; Party Codes.
      </p>
      <div class="field"><label>Select Excel File (.xlsx)</label><input type="file" class="input" id="impExcelFile" accept=".xlsx,.xlsm" /></div>
      <label style="display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer;">
        <input type="checkbox" id="impReplace" />
        <span>Replace existing orders &amp; dispatches (uncheck to append new orders)</span>
      </label>
    `,
    `
      <button class="btn btn-soft" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitImportExcel()">Upload &amp; Import</button>
    `
  );
}

async function submitImportExcel() {
  const fileInput = document.getElementById("impExcelFile");
  if (!fileInput.files.length) {
    toast("Please choose an .xlsx file first.", true);
    return;
  }
  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  fd.append("replace_existing", document.getElementById("impReplace").checked ? "true" : "false");
  try {
    const res = await api("/api/orders/import-excel", { method: "POST", body: fd });
    toast(`Imported ${res.stats.orders_created} orders (${fmtNum(res.stats.total_boxes_imported)} boxes)!`);
    closeModal();
    await bootstrap();
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// Init
(async () => {
  const ok = await bootstrap();
  if (ok) {
    if (window.location.pathname === "/updates") {
      navigate("updates");
    } else {
      await renderPage();
    }
  }
})();
