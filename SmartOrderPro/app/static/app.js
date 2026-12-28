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
  boardMode: "party", // 'party' | 'sku'
  boardFilter: "all", // 'all' | 'ready' | 'small' | 'large' | 'impacted' | 'selected'
  boardSkuFilter: "all", // 'all' | 'short' | 'surplus' | 'in_stock'
  boardSmallLimit: 15,
  boardSelectedPartyIds: [],
  boardActivePartyId: null,
  boardActiveSkuId: null,
  stockSubTab: "sheet", // 'sheet' | 'logs'
  ordersSubTab: "by_customer", // 'by_customer' | 'all_lines'
  ordersPartyFilter: "all", // 'all' | 'ready' | 'packed' | 'done'
  activePartyId: null,
  dispatchSubTab: "ready", // 'ready' | 'history'
  setupSubTab: "parties", // 'parties' | 'depts'
  reportType: "party_completion",
  filters: {
    search: "",
    dept: "",
    party_id: "",
    status: "",
    stock_filter: "",
    onlyStockAvail: false,
  },
  cache: {
    dashboard: null,
    orders: [],
    partySummary: [],
    inventory: [],
    logs: [],
    smart: null,
    dispatches: [],
    readyQueue: [],
    parties: [],
    depts: [],
    reportRows: [],
    planner: null,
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
  if (s.includes("completed") || s === "dispatched" || s === "delivered" || s === "sufficient" || s.includes("all stock ready") || s.includes("finish")) {
    return `<span class="badge badge-emerald">${esc(st)}</span>`;
  }
  if (s.includes("ready") || s.includes("packed") || s.includes("surplus")) {
    return `<span class="badge badge-cyan">${esc(st)}</span>`;
  }
  if (s.includes("partial") || s.includes("some stock") || s.includes("almost") || s.includes("progress") || s === "shortage") {
    return `<span class="badge badge-amber">${esc(st)}</span>`;
  }
  if (s.includes("out of stock") || s.includes("no stock") || s.includes("empty") || s.includes("urgent")) {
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
  document.getElementById(`menu_${id}`)?.classList.add("open");
}

function filterCombo(id, query) {
  renderComboMenu(id, query);
  document.getElementById(`menu_${id}`)?.classList.add("open");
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
  if (_comboRegistry[id]?.onSelect) _comboRegistry[id].onSelect(val, label);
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

// -------------------- Trial & Bootstrap --------------------

async function checkTrialBanner() {
  const tr = await api("/api/trial/status");
  state.trial = tr;
  if (!tr.is_valid) {
    document.getElementById("navBar").style.display = "none";
    document.querySelector(".header-actions").style.display = "none";
    document.getElementById("appContent").innerHTML = `
      <div class="card" style="max-width:540px;margin:48px auto;text-align:center;padding:30px;">
        <div style="font-size:38px;">&#128274;</div>
        <h2 style="color:#991b1b;margin-top:8px;">Software Activation Required</h2>
        <p class="card-sub" style="margin:10px 0 18px;font-size:13.5px;">
          ${esc(tr.error || "Your 30-day evaluation period has ended. Enter your Activation Key below to unlock SmartOrder Pro.")}
        </p>
        <div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap;">
          <input class="input" id="trialLicKey" placeholder="Enter Activation Key (SMRT-...)" style="min-width:240px;" />
          <button class="btn btn-primary" onclick="submitTrialKey()">Unlock Software</button>
        </div>
      </div>`;
    return false;
  }
  return true;
}

async function submitTrialKey(inputId = "trialLicKey") {
  const inp = document.getElementById(inputId);
  const key = (inp ? inp.value : "").trim();
  if (!key) return toast("Enter an Activation Key first.", true);
  try {
    const res = await api("/api/trial/activate", { method: "POST", body: JSON.stringify({ license_key: key }) });
    toast(res.message);
    state.trial = res.trial;
    if (inputId === "trialLicKey") window.location.reload();
    else renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function renderActivationCard(tr) {
  if (!tr) return "";
  if (tr.is_activated) {
    return `
      <div class="card" style="margin-top:14px;border-left:4px solid #059669;background:linear-gradient(135deg,#ecfdf5 0%,#ffffff 100%);">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;">
          <div>
            <div style="font-size:15px;font-weight:800;color:#065f46;">&#9989; Software Activation — Full License Active</div>
            <div style="font-size:12.5px;color:#475569;margin-top:2px;">All features are permanently unlocked. No expiry lock is active on this computer.</div>
          </div>
          <span class="badge badge-emerald" style="font-size:12px;padding:6px 12px;">Activated</span>
        </div>
      </div>`;
  }
  return `
    <div class="card" style="margin-top:14px;border-left:4px solid #2546c7;background:linear-gradient(135deg,#eef4ff 0%,#ffffff 100%);">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;">
        <div>
          <div style="font-size:15px;font-weight:800;color:#1b2a78;">&#128273; 30-Day License &amp; Software Activation</div>
          <div style="font-size:12.5px;color:#475569;margin-top:3px;">
            <b>${esc(tr.status_text || `30-Day License Active (${tr.days_remaining}d left)`)}</b> &mdash; Enter your Activation Key anytime to unlock permanently.
          </div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <input class="input" id="setupActivationKey" placeholder="Enter Activation Key (SMRT-...)" style="min-width:220px;" />
          <button class="btn btn-primary" onclick="submitTrialKey('setupActivationKey')">Activate &amp; Unlock</button>
        </div>
      </div>
    </div>`;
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
  syncSettingsUI();
  runSessionUpdateCheck();
  return true;
}

function syncSettingsUI() {
  document.getElementById("toggleSmartDecider").checked = !!state.settings.smart_decider_enabled;
  document.getElementById("togglePrivacyMask").checked = !!state.settings.privacy_mask_enabled;
}

async function toggleSetting(key, value) {
  try {
    const res = await api("/api/settings", { method: "POST", body: JSON.stringify({ [key]: value }) });
    state.settings = res.settings;
    syncSettingsUI();
    toast(`${key === "smart_decider_enabled" ? "Smart Advisor" : "Hide Real Names"} ${value ? "enabled" : "disabled"}.`);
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
  state.filters.party_id = "";
  state.filters.status = "";
  state.filters.stock_filter = "";
  state.filters.onlyStockAvail = false;
  document.querySelectorAll(".nav-pill").forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  renderPage();
}

async function renderPage() {
  try {
    if (state.page === "dashboard") await renderDashboard();
    else if (state.page === "stock") await renderStock();
    else if (state.page === "orders") await renderOrders();
    else if (state.page === "dispatch") await renderDispatch();
    else if (state.page === "reports") await renderReports();
    else if (state.page === "setup") await renderSetup();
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
    document.getElementById("navSkuCount").textContent = d.kpis.sku_count;
    document.getElementById("navOrdersCount").textContent = d.kpis.order_lines_count;
    document.getElementById("navDispatchCount").textContent = d.kpis.dispatch_count;
    document.getElementById("navPartiesCount").textContent = d.kpis.party_count;
  } catch (_) {}
}

// -------------------- SVG Visual Helpers --------------------

function buildDonutSvg(segments, centerTop, centerBottom) {
  const total = segments.reduce((a, s) => a + s.value, 0) || 1;
  const r = 50;
  const c = 2 * Math.PI * r;
  let offset = 0;
  const arcs = segments
    .map((s) => {
      const len = (s.value / total) * c;
      const el = `<circle cx="70" cy="70" r="${r}" fill="none" stroke="${s.color}" stroke-width="16"
        stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-offset}" transform="rotate(-90 70 70)">
        <title>${esc(s.label)}: ${fmtNum(s.value)}</title>
      </circle>`;
      offset += len;
      return el;
    })
    .join("");

  return `
    <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap;">
      <svg width="140" height="140" viewBox="0 0 140 140" style="flex-shrink:0;">
        <circle cx="70" cy="70" r="${r}" fill="none" stroke="#e2e8f0" stroke-width="16" />
        ${arcs}
        <text x="70" y="67" text-anchor="middle" font-size="18" font-weight="800" fill="#152238">${esc(centerTop)}</text>
        <text x="70" y="84" text-anchor="middle" font-size="10.5" font-weight="600" fill="#5a6c87">${esc(centerBottom)}</text>
      </svg>
      <div style="display:flex;flex-direction:column;gap:7px;flex:1;min-width:165px;">
        ${segments
          .map((s) => {
            const pct = Math.round((s.value / total) * 100);
            return `
            <div class="inner-box" style="padding:7px 10px;">
              <div style="display:flex;justify-content:space-between;font-size:12px;">
                <span class="legend-item"><span class="dot" style="background:${s.color}"></span><b>${esc(s.label)}</b></span>
                <span><b>${fmtNum(s.value)}</b> <small style="color:#64748b;">(${pct}%)</small></span>
              </div>
              <div class="prog-wrap" style="margin-top:4px;height:5px;">
                <div style="height:100%;width:${pct}%;background:${s.color};border-radius:999px;"></div>
              </div>
            </div>`;
          })
          .join("")}
      </div>
    </div>
  `;
}

// -------------------- 1. OVERVIEW (DAILY WORKFLOW DASHBOARD) --------------------

function _boardStatusBadge(p) {
  if (p.state_key === "selected_ready") return `<span class="badge badge-emerald">&#10003; Selected Ready</span>`;
  if (p.state_key === "selected_partial" || p.state_key === "selected_short") return `<span class="badge badge-amber">${esc(p.status_tag)}</span>`;
  if (p.state_key === "packed") return `<span class="badge badge-cyan">&#128230; ${esc(p.status_tag)}</span>`;
  if (p.state_key === "ready") return `<span class="badge badge-emerald">&#10003; Ready Now</span>`;
  if (p.state_key === "impacted_short") return `<span class="badge badge-amber" style="border:1px solid #f59e0b;font-weight:800;">&#9888; ${esc(p.status_tag)}</span>`;
  if (p.state_key === "partial") return `<span class="badge badge-amber">${esc(p.status_tag)}</span>`;
  if (p.state_key === "done") return `<span class="badge badge-slate">Completed</span>`;
  return `<span class="badge badge-rose">${esc(p.status_tag)}</span>`;
}

async function renderDashboard() {
  const leftBody = document.getElementById("cmdLeftScroll");
  const rightBody = document.getElementById("cmdRightScroll");
  const prevLeftScroll = leftBody ? leftBody.scrollTop : 0;
  const prevRightScroll = rightBody ? rightBody.scrollTop : 0;

  const plan = await api("/api/planner/simulate", {
    method: "POST",
    body: JSON.stringify({
      selected_party_ids: state.boardSelectedPartyIds,
      small_threshold: state.boardSmallLimit,
    }),
  });
  state.cache.planner = plan;
  state.boardSelectedPartyIds = plan.selected_party_ids || [];

  const s = plan.summary;
  const isCleanEmpty = plan.sku_ledger.length === 0 && plan.parties.length === 0;

  if (isCleanEmpty) {
    document.getElementById("appContent").innerHTML = `
      <div class="card" style="background:linear-gradient(135deg,#eef4ff 0%,#ecfdf5 100%);border:1px solid #93c5fd;padding:28px;">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:16px;">
          <div>
            <h2 style="font-size:19px;font-weight:800;color:#1b2a78;">Welcome to SmartOrder Pro — Live Control Board</h2>
            <p style="font-size:13.5px;color:#334155;margin-top:6px;">
              1. Upload your Excel Order Sheet &rarr; 2. Upload or Enter Today's Physical Stock &rarr; 3. Tick which orders to finish today &amp; print Worker Sheet.
            </p>
          </div>
          <div style="display:flex;gap:9px;flex-wrap:wrap;">
            <button class="btn btn-primary" onclick="openImportExcelModal()">&#128229; Import Order Sheet (.xlsx)</button>
            <button class="btn btn-emerald" onclick="openImportOpeningExcelModal()">&#128230; Import Stock Excel (.xlsx)</button>
            <button class="btn btn-soft" onclick="openNewOrderModal()">+ Add First Order</button>
          </div>
        </div>
      </div>`;
    return;
  }

  // Prune/default active Party & SKU
  const allParties = plan.parties;
  if (!state.boardActivePartyId || !allParties.some((p) => p.party_id === state.boardActivePartyId)) {
    state.boardActivePartyId = allParties[0] ? allParties[0].party_id : null;
  }
  const allSkus = plan.sku_ledger;
  if (!state.boardActiveSkuId || !allSkus.some((x) => x.id === state.boardActiveSkuId)) {
    state.boardActiveSkuId = allSkus[0] ? allSkus[0].id : null;
  }

  // Top aligned slim summary bar
  const topBarHtml = `
    <div class="cmd-summary-bar">
      <div class="cmd-metrics">
        <div class="cmd-metric m-blue">
          <div class="cmd-m-label">Physical Free</div>
          <div class="cmd-m-val" style="color:#0284c7;">${fmtNum(s.physical_free)}</div>
          <div class="cmd-m-sub">Godown: ${fmtNum(s.physical_total)} &bull; Packed: ${fmtNum(s.already_packed)}</div>
        </div>
        <div class="cmd-metric m-amber">
          <div class="cmd-m-label">Order Book Left</div>
          <div class="cmd-m-val" style="color:#d97706;">${fmtNum(s.book_pending)}</div>
          <div class="cmd-m-sub">Net SKU Short: <b style="color:#dc2626;">${fmtNum(s.total_shortage_boxes)}</b></div>
        </div>
        <div class="cmd-metric m-green">
          <div class="cmd-m-label">Selected for Today</div>
          <div class="cmd-m-val" style="color:#059669;">${s.selected_parties_count} <small style="font-size:12px;font-weight:700;">parties</small></div>
          <div class="cmd-m-sub">${fmtNum(s.selected_boxes)} boxes reserved in plan</div>
        </div>
        <div class="cmd-metric m-indigo">
          <div class="cmd-m-label">Remaining After Plan</div>
          <div class="cmd-m-val">${fmtNum(s.remaining_free_after_plan)}</div>
          <div class="cmd-m-sub">
            ${
              s.impacted_parties_count > 0
                ? `<b style="color:#b45309;">&#9888; ${s.impacted_parties_count} party(ies) turned short</b>`
                : `${s.ready_after_plan_count} other party(ies) still 100% ready`
            }
          </div>
        </div>
      </div>

      <div class="cmd-actions">
        <button class="btn btn-soft" onclick="openImportOpeningExcelModal()">&#128229; Import Stock Excel</button>
        <button class="btn btn-primary" ${s.selected_boxes > 0 ? "" : "disabled"} onclick="lockSelectedBoardParties()">
          &#128274; Lock Selected (${fmtNum(s.selected_boxes)})
        </button>
        <button class="btn btn-emerald" onclick="downloadWorkerSheet('pdf')">&#128196; Worker PDF</button>
        <button class="btn btn-excel" onclick="downloadWorkerSheet('xlsx')">&#128202; Worker Excel</button>
      </div>
    </div>`;

  // Sub-view 1: Party Plan & Live Impact
  let splitHtml = "";
  if (state.boardMode === "party") {
    let filtParties = allParties;
    const q = (state.filters.search || "").trim().toLowerCase();
    if (q) {
      filtParties = filtParties.filter(
        (p) => p.party_code.toLowerCase().includes(q) || (p.actual_name_display || "").toLowerCase().includes(q)
      );
    }
    if (state.boardFilter === "ready") filtParties = filtParties.filter((p) => p.state_key === "ready" || p.state_key === "selected_ready");
    else if (state.boardFilter === "small") filtParties = filtParties.filter((p) => p.size_tier === "Small");
    else if (state.boardFilter === "large") filtParties = filtParties.filter((p) => p.size_tier === "Large");
    else if (state.boardFilter === "impacted") filtParties = filtParties.filter((p) => p.impacted_by_selection || p.shortfall_after_plan > 0);
    else if (state.boardFilter === "selected") filtParties = filtParties.filter((p) => p.selected);

    const activeP = allParties.find((p) => p.party_id === state.boardActivePartyId) || filtParties[0] || null;

    const leftRowsHtml = filtParties.length
      ? filtParties
          .map((p) => {
            const isAct = activeP && p.party_id === activeP.party_id;
            const rowCls = [
              "cmd-row",
              isAct ? "cmd-row-active" : "",
              p.selected ? "cmd-row-selected" : p.impacted_by_selection ? "cmd-row-impacted" : "",
            ]
              .filter(Boolean)
              .join(" ");
            const tierCls = p.size_tier === "Small" ? "tier-small" : p.size_tier === "Large" ? "tier-large" : "";
            const tierHtml = tierCls ? `<span class="tier-pill ${tierCls}">${p.size_tier}</span>` : "";
            const rankHtml = p.selection_rank ? `<span class="badge badge-indigo" style="margin-left:3px;">#${p.selection_rank}</span>` : "";
            return `
              <tr class="${rowCls}" onclick="state.boardActivePartyId=${p.party_id};renderDashboard()">
                <td class="chk-col" onclick="event.stopPropagation()">
                  <input type="checkbox" ${p.selected ? "checked" : ""} ${p.total_pending === 0 && p.total_assigned === 0 ? "disabled" : ""}
                    onchange="toggleBoardParty(${p.party_id})" title="Tick to allocate physical stock to this party first" />
                </td>
                <td><b>${esc(p.party_code)}</b>${tierHtml}${rankHtml}</td>
                <td class="num">${fmtNum(p.total_ordered)}</td>
                <td class="num" style="color:#059669;">${fmtNum(p.total_dispatched)}</td>
                <td class="num" style="color:#2546c7;font-weight:700;">${fmtNum(p.total_assigned)}</td>
                <td class="num" style="color:#d97706;font-weight:800;">${fmtNum(p.total_pending)}</td>
                <td>${_boardStatusBadge(p)}</td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="7" style="text-align:center;padding:24px;color:#64748b;">No parties match this filter.</td></tr>`;

    const rightPanelContent = activeP
      ? `
        <div class="cmd-panel-head">
          <div>
            <div style="font-size:15px;font-weight:800;color:#1b2a78;">
              ${esc(activeP.party_code)}
              <span style="font-size:12px;font-weight:500;color:#64748b;">(${esc(activeP.actual_name_display)})</span>
              ${activeP.size_tier !== "Done" ? `<span class="tier-pill ${activeP.size_tier === "Small" ? "tier-small" : "tier-large"}">${activeP.size_tier} Order</span>` : ""}
            </div>
            <div style="font-size:11.5px;color:#475569;margin-top:2px;">
              Ord: <b>${activeP.total_ordered}</b> &bull;
              Sent: <b style="color:#059669">${activeP.total_dispatched}</b> &bull;
              Packed: <b style="color:#2546c7">${activeP.total_assigned}</b> &bull;
              Left: <b style="color:#d97706">${activeP.total_pending}</b>
              ${activeP.shortfall_after_plan > 0 ? ` &bull; <b style="color:#dc2626">Short: -${activeP.shortfall_after_plan} box</b>` : ""}
            </div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn ${activeP.selected ? "btn-amber" : "btn-soft"} btn-xs" onclick="toggleBoardParty(${activeP.party_id})">
              ${activeP.selected ? "&#10003; Selected (Unselect)" : "+ Select for Today"}
            </button>
            ${activeP.baseline_coverable > 0 ? `<button class="btn btn-primary btn-xs" onclick="boardPackAllParty(${activeP.party_id})">&#9889; Pack Available (${activeP.baseline_coverable})</button>` : ""}
            ${activeP.total_assigned > 0 ? `<button class="btn btn-emerald btn-xs" onclick="openCreateDispatchModal(${activeP.party_id})">&#128666; Dispatch (${activeP.total_assigned})</button>` : ""}
          </div>
        </div>
        ${
          activeP.impacted_by_selection
            ? `<div class="impact-alert-box">
                 <b>&#9888; Stock Consumed by Earlier Selection:</b> This party lost <b>${activeP.lost_to_selection} box(es)</b> to the higher-priority order(s) you selected, and is now short by <b>${activeP.shortfall_after_plan} box(es)</b>. Add stock inline below or unselect an earlier order.
               </div>`
            : ""
        }
        <div class="cmd-panel-body" id="cmdRightScroll">
          <table>
            <thead>
              <tr>
                <th>Item Name</th>
                <th class="num">Left</th>
                <th class="num">Godown Free</th>
                <th class="num">After Plan</th>
                <th class="num">Short</th>
                <th>+ Stock</th>
                <th>Pack / Unpack</th>
              </tr>
            </thead>
            <tbody>
              ${activeP.lines
                .map((ln) => {
                  const rowCls = ln.pending_qty > 0 && ln.line_short === 0 ? "row-stock-full" : ln.planned_pack > 0 && ln.line_short > 0 ? "row-stock-partial" : "";
                  return `
                  <tr class="${rowCls}">
                    <td><b>${esc(ln.item_name)}</b><br><small style="color:#64748b;">${esc(ln.dept)} &bull; P:${ln.packing}</small></td>
                    <td class="num" style="color:#d97706;font-weight:800;">${ln.pending_qty}</td>
                    <td class="num"><span class="badge ${ln.free_godown > 0 ? "badge-emerald" : "badge-rose"}">${ln.free_godown}</span></td>
                    <td class="num" style="font-weight:700;color:#2546c7;">${ln.free_after_plan}</td>
                    <td class="num">${ln.line_short > 0 ? `<b style="color:#dc2626;">-${ln.line_short}</b>` : `<span style="color:#059669;font-weight:700;">OK</span>`}</td>
                    <td style="white-space:nowrap;">
                      <div class="inline-qty-group">
                        <input type="number" class="inline-qty-input" id="bpStk_${ln.sku_id}" style="width:52px;" min="1" placeholder="${ln.line_short > 0 ? ln.line_short : "+Qty"}" />
                        <button class="btn btn-emerald btn-xs" onclick="addSkuStockQty(${ln.sku_id}, 'bpStk_${ln.sku_id}', renderDashboard)" title="Add physical stock">+</button>
                      </div>
                    </td>
                    <td style="white-space:nowrap;">
                      ${
                        ln.pending_qty > 0
                          ? `<div class="inline-qty-group">
                               <input type="number" class="inline-qty-input" id="bpPack_${ln.order_id}" style="width:52px;" min="1" max="${ln.ordered_qty}" value="${ln.free_godown > 0 ? Math.min(ln.pending_qty, ln.free_godown) : ln.pending_qty}" />
                               <button class="btn btn-primary btn-xs" onclick="boardInlinePack(${ln.order_id})">Pack</button>
                             </div>`
                          : `<span class="badge badge-emerald">Done</span>`
                      }
                      ${ln.assigned_qty > 0 ? `<button class="btn btn-soft btn-xs" style="margin-left:3px;" onclick="boardUnpack(${ln.order_id}, ${ln.assigned_qty})" title="Unpack ${ln.assigned_qty} back to godown">-${ln.assigned_qty}</button>` : ""}
                    </td>
                  </tr>`;
                })
                .join("")}
            </tbody>
          </table>
        </div>`
      : `<div style="padding:32px;text-align:center;color:#64748b;">Select any party on the left to inspect its items, shortage, and packing controls.</div>`;

    splitHtml = `
      <div class="toolbar">
        <div class="toolbar-group">
          <div class="subtabs">
            <button class="subtab active" onclick="state.boardMode='party';renderDashboard()">&#128101; Party Planner (${allParties.length})</button>
            <button class="subtab" onclick="state.boardMode='sku';renderDashboard()">&#128230; All SKUs: Book vs Physical (${allSkus.length})</button>
          </div>
          <input class="input" placeholder="Search party code..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderDashboard)" />
          <select class="select" onchange="state.boardSmallLimit=Number(this.value);renderDashboard()" title="Define Small vs Large order threshold">
            ${[10, 15, 20, 30, 50].map((v) => `<option value="${v}" ${state.boardSmallLimit === v ? "selected" : ""}>Small &le; ${v} box</option>`).join("")}
          </select>
        </div>
        <div class="toolbar-group">
          <button class="btn btn-xs ${state.boardFilter === "all" ? "btn-primary" : "btn-soft"}" onclick="state.boardFilter='all';renderDashboard()">All (${allParties.length})</button>
          <button class="btn btn-xs ${state.boardFilter === "ready" ? "btn-emerald" : "btn-soft"}" onclick="state.boardFilter='ready';renderDashboard()">Ready (${s.ready_after_plan_count})</button>
          <button class="btn btn-xs ${state.boardFilter === "small" ? "btn-primary" : "btn-soft"}" onclick="state.boardFilter='small';renderDashboard()">Small</button>
          <button class="btn btn-xs ${state.boardFilter === "large" ? "btn-primary" : "btn-soft"}" onclick="state.boardFilter='large';renderDashboard()">Large</button>
          <button class="btn btn-xs ${state.boardFilter === "impacted" ? "btn-amber" : "btn-soft"}" onclick="state.boardFilter='impacted';renderDashboard()">Short / Impacted</button>
          <button class="btn btn-xs ${state.boardFilter === "selected" ? "btn-emerald" : "btn-soft"}" onclick="state.boardFilter='selected';renderDashboard()">Selected (${s.selected_parties_count})</button>
          <button class="btn btn-soft btn-xs" onclick="autoPickSmallReady()" title="Pick smallest 100% ready orders first">&#9889; Pick Small Ready</button>
          ${s.selected_parties_count > 0 ? `<button class="btn btn-danger btn-xs" onclick="state.boardSelectedPartyIds=[];renderDashboard()">Clear &#10003;</button>` : ""}
        </div>
      </div>

      <div class="cmd-split">
        <div class="cmd-panel">
          <div class="cmd-panel-head">
            <div>
              <b style="font-size:13.5px;color:#1b2a78;">All Running Parties (Tick &#10003; in Your Priority Order)</b>
              <div style="font-size:11px;color:#64748b;">Tick an urgent Large or Small order &rarr; remaining parties recalculate live below!</div>
            </div>
          </div>
          <div class="cmd-panel-body" id="cmdLeftScroll">
            <table>
              <thead>
                <tr>
                  <th class="chk-col">&#10003;</th>
                  <th>Party Code</th>
                  <th class="num">Ord</th>
                  <th class="num">Sent</th>
                  <th class="num">Pack</th>
                  <th class="num">Left</th>
                  <th>Live Today Status</th>
                </tr>
              </thead>
              <tbody>${leftRowsHtml}</tbody>
            </table>
          </div>
        </div>
        <div class="cmd-panel">${rightPanelContent}</div>
      </div>`;
  } else {
    // Sub-view 2: All SKUs: Physical vs Book Demand (Aligned Side-by-Side)
    let filtSkus = allSkus;
    const q = (state.filters.search || "").trim().toLowerCase();
    if (q) filtSkus = filtSkus.filter((x) => x.item_name.toLowerCase().includes(q) || x.dept.toLowerCase().includes(q));
    if (state.filters.dept) filtSkus = filtSkus.filter((x) => x.dept === state.filters.dept);
    if (state.boardSkuFilter === "short") filtSkus = filtSkus.filter((x) => x.net_gap < 0);
    else if (state.boardSkuFilter === "surplus") filtSkus = filtSkus.filter((x) => x.net_gap >= 0 && x.book_pending > 0);
    else if (state.boardSkuFilter === "in_stock") filtSkus = filtSkus.filter((x) => x.physical_free > 0);

    const activeS = allSkus.find((x) => x.id === state.boardActiveSkuId) || filtSkus[0] || null;

    const skuRowsHtml = filtSkus.length
      ? filtSkus
          .map((x) => {
            const isAct = activeS && x.id === activeS.id;
            const gapBadge =
              x.book_pending === 0
                ? `<span class="badge badge-slate">No Pending Book</span>`
                : x.net_gap >= 0
                ? `<span class="badge badge-emerald">&#10003; Covers Book (+${fmtNum(x.net_gap)})</span>`
                : `<span class="badge badge-rose">Need ${fmtNum(Math.abs(x.net_gap))} Box</span>`;
            const resNote = x.selected_reserved > 0 ? `<br><small style="color:#2546c7;font-weight:700;">-${x.selected_reserved} in plan (${x.remaining_free} left)</small>` : "";
            return `
              <tr class="cmd-row ${isAct ? "cmd-row-active" : ""}" onclick="state.boardActiveSkuId=${x.id};renderDashboard()">
                <td><b>${esc(x.item_name)}</b><br><small style="color:#64748b;">${esc(x.dept)} &bull; P:${x.packing}</small></td>
                <td class="num"><b>${fmtNum(x.physical_free)}</b> free<br><small style="color:#64748b;">Tot ${x.physical_total} | Pack ${x.already_packed}</small>${resNote}</td>
                <td class="num" style="color:#d97706;font-weight:800;">${fmtNum(x.book_pending)}<br><small style="color:#64748b;">${x.small_orders_count}S / ${x.large_orders_count}L</small></td>
                <td>${gapBadge}</td>
                <td style="white-space:nowrap;" onclick="event.stopPropagation()">
                  <div class="inline-qty-group">
                    <input type="number" class="inline-qty-input" id="bsStk_${x.id}" style="width:52px;" min="1" placeholder="${x.shortfall > 0 ? x.shortfall : "+Qty"}" />
                    <button class="btn btn-emerald btn-xs" onclick="addSkuStockQty(${x.id}, 'bsStk_${x.id}', renderDashboard)">+</button>
                  </div>
                </td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="5" style="text-align:center;padding:24px;color:#64748b;">No SKUs match this filter.</td></tr>`;

    const skuRightHtml = activeS
      ? `
        <div class="cmd-panel-head">
          <div>
            <div style="font-size:15px;font-weight:800;color:#1b2a78;">${esc(activeS.item_name)}</div>
            <div style="font-size:11.5px;color:#475569;margin-top:2px;">
              ${esc(activeS.dept)} &bull; P:${activeS.packing} &bull;
              Physical Free: <b style="color:#0284c7">${activeS.physical_free}</b> &bull;
              Book Left: <b style="color:#d97706">${activeS.book_pending}</b> &bull;
              ${activeS.net_gap < 0 ? `<b style="color:#dc2626">Short: ${Math.abs(activeS.net_gap)}</b>` : `<b style="color:#059669">Surplus: +${activeS.net_gap}</b>`}
            </div>
          </div>
          <div class="inline-qty-group">
            <input type="number" class="inline-qty-input" id="bsTopStk_${activeS.id}" style="width:60px;" min="1" placeholder="+Stock" />
            <button class="btn btn-emerald btn-xs" onclick="addSkuStockQty(${activeS.id}, 'bsTopStk_${activeS.id}', renderDashboard)">+ Add Stock</button>
          </div>
        </div>
        <div class="cmd-panel-body" id="cmdRightScroll">
          <table>
            <thead>
              <tr>
                <th class="chk-col">&#10003;</th>
                <th>Waiting Party</th>
                <th class="num">Left</th>
                <th class="num">Packed</th>
                <th>Quick Pack</th>
              </tr>
            </thead>
            <tbody>
              ${
                activeS.waiting_parties.length
                  ? activeS.waiting_parties
                      .map((wp) => `
                    <tr class="${wp.selected ? "cmd-row-selected" : ""}">
                      <td class="chk-col">
                        <input type="checkbox" ${wp.selected ? "checked" : ""} onchange="toggleBoardParty(${wp.party_id})" />
                      </td>
                      <td>
                        <b>${esc(wp.party_code)}</b>
                        <span class="tier-pill ${wp.size_tier === "Small" ? "tier-small" : "tier-large"}">${wp.size_tier}</span>
                      </td>
                      <td class="num" style="color:#d97706;font-weight:800;">${wp.pending_qty}</td>
                      <td class="num" style="color:#2546c7;font-weight:700;">${wp.assigned_qty}</td>
                      <td style="white-space:nowrap;">
                        ${
                          wp.pending_qty > 0
                            ? `<div class="inline-qty-group">
                                 <input type="number" class="inline-qty-input" id="bsPack_${wp.order_id}" style="width:52px;" min="1" max="${wp.ordered_qty}" value="${activeS.physical_free > 0 ? Math.min(wp.pending_qty, activeS.physical_free) : wp.pending_qty}" />
                                 <button class="btn btn-primary btn-xs" onclick="boardInlinePackSkuView(${wp.order_id})">Pack</button>
                               </div>`
                            : `<span class="badge badge-emerald">Packed</span>`
                        }
                      </td>
                    </tr>`)
                      .join("")
                  : `<tr><td colspan="5" style="text-align:center;padding:24px;color:#64748b;">No parties waiting for this item.</td></tr>`
              }
            </tbody>
          </table>
        </div>`
      : `<div style="padding:32px;text-align:center;color:#64748b;">Click any SKU on the left to view all waiting customer orders.</div>`;

    splitHtml = `
      <div class="toolbar">
        <div class="toolbar-group">
          <div class="subtabs">
            <button class="subtab" onclick="state.boardMode='party';renderDashboard()">&#128101; Party Planner (${allParties.length})</button>
            <button class="subtab active" onclick="state.boardMode='sku';renderDashboard()">&#128230; All SKUs: Book vs Physical (${allSkus.length})</button>
          </div>
          <input class="input" placeholder="Search item or dept..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderDashboard)" />
          ${renderComboHtml("boardDeptCombo", "All Depts...")}
        </div>
        <div class="toolbar-group">
          <button class="btn btn-xs ${state.boardSkuFilter === "all" ? "btn-primary" : "btn-soft"}" onclick="state.boardSkuFilter='all';renderDashboard()">All (${allSkus.length})</button>
          <button class="btn btn-xs ${state.boardSkuFilter === "short" ? "btn-danger" : "btn-soft"}" onclick="state.boardSkuFilter='short';renderDashboard()">Short vs Book</button>
          <button class="btn btn-xs ${state.boardSkuFilter === "surplus" ? "btn-emerald" : "btn-soft"}" onclick="state.boardSkuFilter='surplus';renderDashboard()">Covers Book</button>
          <button class="btn btn-xs ${state.boardSkuFilter === "in_stock" ? "btn-primary" : "btn-soft"}" onclick="state.boardSkuFilter='in_stock';renderDashboard()">Has Free Stock</button>
        </div>
      </div>

      <div class="cmd-split">
        <div class="cmd-panel">
          <div class="cmd-panel-head">
            <div>
              <b style="font-size:13.5px;color:#1b2a78;">All SKUs — Physical Stock vs Order Book</b>
              <div style="font-size:11px;color:#64748b;">Every item side-by-side: Physical Free vs Book Pending vs Shortage + instant +Stock</div>
            </div>
          </div>
          <div class="cmd-panel-body" id="cmdLeftScroll">
            <table>
              <thead>
                <tr>
                  <th>Item Name</th>
                  <th class="num">Physical</th>
                  <th class="num">Book Left</th>
                  <th>Book Status</th>
                  <th>+ Stock</th>
                </tr>
              </thead>
              <tbody>${skuRowsHtml}</tbody>
            </table>
          </div>
        </div>
        <div class="cmd-panel">${skuRightHtml}</div>
      </div>`;
  }

  document.getElementById("appContent").innerHTML = `${topBarHtml}${splitHtml}`;

  if (state.boardMode === "sku") {
    initCombo(
      "boardDeptCombo",
      [{ value: "", label: "All Depts" }].concat(state.departments.map((d) => ({ value: d, label: d }))),
      state.filters.dept,
      (v) => {
        state.filters.dept = v;
        renderDashboard();
      }
    );
  }

  const newLeft = document.getElementById("cmdLeftScroll");
  const newRight = document.getElementById("cmdRightScroll");
  if (newLeft && prevLeftScroll) newLeft.scrollTop = prevLeftScroll;
  if (newRight && prevRightScroll) newRight.scrollTop = prevRightScroll;
}

function toggleBoardParty(partyId) {
  const idx = state.boardSelectedPartyIds.indexOf(partyId);
  if (idx >= 0) state.boardSelectedPartyIds.splice(idx, 1);
  else state.boardSelectedPartyIds.push(partyId);
  state.boardActivePartyId = partyId;
  renderDashboard();
}

function autoPickSmallReady() {
  const plan = state.cache.planner;
  if (!plan) return;
  const smallReady = plan.parties
    .filter((p) => p.size_tier === "Small" && (p.state_key === "ready" || p.state_key === "selected_ready"))
    .sort((a, b) => a.total_pending - b.total_pending)
    .map((p) => p.party_id);
  const merged = [...state.boardSelectedPartyIds];
  smallReady.forEach((pid) => {
    if (!merged.includes(pid)) merged.push(pid);
  });
  state.boardSelectedPartyIds = merged;
  renderDashboard();
}

async function lockSelectedBoardParties() {
  if (!state.boardSelectedPartyIds.length) return toast("Tick at least one party first.", true);
  try {
    const res = await api("/api/planner/lock-selected", {
      method: "POST",
      body: JSON.stringify({
        selected_party_ids: state.boardSelectedPartyIds,
        small_threshold: state.boardSmallLimit,
      }),
    });
    toast(`Locked ${res.total_newly_locked} boxes across ${res.locked_parties} party(ies)!`);
    await renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

function downloadWorkerSheet(fmt) {
  const ids = state.boardSelectedPartyIds.join(",");
  window.open(`/api/planner/worker-sheet?party_ids=${encodeURIComponent(ids)}&fmt=${fmt}&small_threshold=${state.boardSmallLimit}`, "_blank");
}

async function addSkuStockQty(skuId, inputId, refreshFn) {
  const inp = document.getElementById(inputId);
  const qty = Number(inp ? inp.value : 0);
  if (!qty || qty <= 0) {
    toast("Enter a positive box quantity first.", true);
    return;
  }
  try {
    await api("/api/inventory/opening-balance", {
      method: "POST",
      body: JSON.stringify({
        log_date: state.today,
        entries: [{ sku_id: skuId, mode: "add", qty, note: "Quick daily stock added" }],
      }),
    });
    toast(`Added +${qty} boxes to stock!`);
    await refreshFn();
    updateNavBadges();
  } catch (e) {
    toast(e.message, true);
  }
}

async function boardPackAllParty(partyId) {
  try {
    const res = await api("/api/smart-decider/apply", {
      method: "POST",
      body: JSON.stringify({ party_id: partyId, auto_dispatch: false }),
    });
    toast(`Packed ${res.newly_assigned_boxes} box(es) for ${res.party_code}!`);
    await renderDashboard();
    updateNavBadges();
  } catch (e) {
    toast(e.message, true);
  }
}

async function _boardPackFromInput(orderId, inputId) {
  const inp = document.getElementById(inputId);
  const qty = Number(inp ? inp.value : 0);
  if (!qty || qty <= 0) return toast("Enter a valid quantity to pack.", true);
  try {
    const res = await api("/api/orders/assign", {
      method: "POST",
      body: JSON.stringify({ order_id: orderId, qty }),
    });
    toast(`Packed ${qty} box(es)! Remaining free stock: ${res.new_available_stock}`);
    await renderDashboard();
    updateNavBadges();
  } catch (e) {
    toast(e.message, true);
  }
}
const boardInlinePack = (orderId) => _boardPackFromInput(orderId, `bpPack_${orderId}`);
const boardInlinePackSkuView = (orderId) => _boardPackFromInput(orderId, `bsPack_${orderId}`);

async function boardUnpack(orderId, qty) {
  try {
    await api("/api/orders/unassign", { method: "POST", body: JSON.stringify({ order_id: orderId, qty }) });
    toast(`Unpacked ${qty} box(es) back to free stock.`);
    await renderDashboard();
    updateNavBadges();
  } catch (e) {
    toast(e.message, true);
  }
}

function openCustomerAndJump(partyId) {
  state.activePartyId = partyId;
  state.ordersSubTab = "by_customer";
  navigate("orders");
}

// -------------------- 2. STEP 1: STOCK & DAILY OPENING --------------------

async function renderStock() {
  const qs = new URLSearchParams();
  if (state.filters.dept) qs.set("dept", state.filters.dept);
  if (state.filters.search) qs.set("search", state.filters.search);

  const [sumData, invData] = await Promise.all([
    api(`/api/opening-balance/summary?${qs.toString()}`),
    api(`/api/inventory?${qs.toString()}`),
  ]);
  state.cache.inventory = invData.items;
  state.cache.logs = sumData.logs || [];

  const k = sumData.kpis;
  const isSheet = state.stockSubTab === "sheet";

  let items = invData.items;
  if (state.filters.stock_filter === "in_stock") items = items.filter((x) => x.available_stock > 0);
  else if (state.filters.stock_filter === "empty") items = items.filter((x) => x.available_stock === 0);

  const allIds = isSheet ? items.map((x) => x.id) : state.cache.logs.map((l) => l.id);
  const deptColors = ["#2546c7", "#059669", "#d97706", "#0284c7", "#7c3aed"];
  const deptSegs = sumData.dept_stock.map((d, i) => ({
    label: d.dept,
    value: d.on_hand,
    color: deptColors[i % deptColors.length],
  }));
  const topStocked = sumData.top_stocked || [];
  const maxSt = Math.max(...topStocked.map((x) => x.stock_on_hand), 1);

  const tableHtml = isSheet
    ? `
    <table>
      <thead>
        <tr>
          <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
          <th>Item Name</th>
          <th>Dept</th>
          <th class="num">Packing</th>
          <th class="num">In Godown (Total)</th>
          <th class="num">Packed (Locked)</th>
          <th class="num">Free to Use</th>
          <th>Add Today's Stock (+)</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${
          items.length
            ? items
                .map(
                  (s) => `
          <tr class="${s.available_stock > 0 ? "row-stock-full" : ""}">
            <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${s.id}, this.checked)" /></td>
            <td><b>${esc(s.item_name)}</b><br><small style="color:#64748b;">Last Open: ${esc(s.last_opening_date || "Not updated")}</small></td>
            <td><span class="badge badge-indigo">${esc(s.dept)}</span></td>
            <td class="num">${s.packing}</td>
            <td class="num"><b>${fmtNum(s.stock_on_hand)}</b></td>
            <td class="num" style="color:#2546c7;font-weight:700;">${fmtNum(s.total_assigned)}</td>
            <td class="num"><span class="badge ${s.available_stock > 0 ? "badge-emerald" : "badge-rose"}">${fmtNum(s.available_stock)} Free</span></td>
            <td style="white-space:nowrap;">
              <div class="inline-qty-group">
                <input type="number" class="inline-qty-input" id="addStk_${s.id}" min="1" placeholder="+Qty" />
                <button class="btn btn-emerald btn-xs" onclick="quickAddSkuStock(${s.id})">+ Add</button>
              </div>
            </td>
            <td style="white-space:nowrap;">
              <button class="btn btn-soft btn-xs" onclick="openSingleOpeningModal(${s.id})">Set</button>
              <button class="btn btn-soft btn-xs" onclick="openSkuModal(${s.id})">Edit</button>
              <button class="btn btn-danger btn-xs" onclick="deleteSku(${s.id})">Del</button>
            </td>
          </tr>`
                )
                .join("")
            : `<tr><td colspan="9" style="text-align:center;padding:24px;color:#64748b;">No items found. Click "+ Add New Item" or import your Order Sheet Excel.</td></tr>`
        }
      </tbody>
    </table>`
    : `
    <table>
      <thead>
        <tr>
          <th>Date</th><th>Item Name</th><th>Dept</th><th class="num">Pack</th><th>Type</th><th class="num">Change</th><th class="num">Prev</th><th class="num">New Stock</th><th>Note</th>
        </tr>
      </thead>
      <tbody>
        ${
          state.cache.logs.length
            ? state.cache.logs
                .map(
                  (l) => `
          <tr>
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
                .join("")
            : `<tr><td colspan="9" style="text-align:center;padding:22px;color:#64748b;">No stock movement logs yet.</td></tr>`
        }
      </tbody>
    </table>`;

  document.getElementById("appContent").innerHTML = `
    <div class="hero-bar">
      <div class="hero-left">
        <div class="hero-icon">&#128230;</div>
        <div>
          <div class="hero-label">Step 1 of Daily Flow &mdash; Warehouse Stock</div>
          <div style="font-size:15px;font-weight:700;">Add Today's Opening Stock / Production</div>
          <div style="font-size:11.5px;color:#cbd5e1;">Type +Qty directly on any item row or open Bulk Sheet. Packed boxes stay locked so stock is never double-assigned.</div>
        </div>
      </div>
      <div class="hero-right">
        <button class="btn btn-emerald" onclick="openDailyOpeningModal()">+ Bulk Opening Entry</button>
        <button class="btn btn-hero-soft" onclick="openImportOpeningExcelModal()">&#128229; Import Stock Excel</button>
        <button class="btn btn-hero-soft" onclick="openSkuModal(null)">+ Add New Item</button>
        <button class="btn btn-hero-soft" onclick="navigate('orders')">Next: Pack Orders &rarr;</button>
      </div>
    </div>

    <div class="kpi-strip">
      <div class="kpi-box accent-blue"><div class="kpi-head"><span class="kpi-title">Total In Godown</span></div><div class="kpi-val">${fmtNum(k.total_on_hand)}</div><div class="kpi-sub">${k.stocked_skus} of ${k.total_skus} items in stock</div></div>
      <div class="kpi-box accent-green"><div class="kpi-head"><span class="kpi-title">Free to Use</span></div><div class="kpi-val">${fmtNum(k.total_available)}</div><div class="kpi-sub">Available to pack for customers</div></div>
      <div class="kpi-box"><div class="kpi-head"><span class="kpi-title">Packed (Locked)</span></div><div class="kpi-val" style="color:#2546c7;">${fmtNum(k.total_assigned)}</div><div class="kpi-sub">Reserved for customer orders</div></div>
      <div class="kpi-box accent-amber"><div class="kpi-head"><span class="kpi-title">Added Today</span></div><div class="kpi-val" style="color:#d97706;">+${fmtNum(k.today_added)}</div><div class="kpi-sub">${k.today_skus_updated} item(s) updated today</div></div>
      <div class="kpi-box"><div class="kpi-head"><span class="kpi-title">Total Items</span></div><div class="kpi-val">${k.total_skus}</div><div class="kpi-sub">Active SKUs across depts</div></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-title">Stock by Department</div>
        ${
          k.total_on_hand > 0
            ? buildDonutSvg(deptSegs, fmtNum(k.total_on_hand), "In Godown")
            : `<div class="inner-box" style="text-align:center;padding:22px;color:#64748b;">Warehouse stock is 0. Use the <b>+ Add</b> box below or <b>+ Bulk Opening Entry</b> to add today's stock.</div>`
        }
      </div>
      <div class="card">
        <div class="card-title">Top Stocked Items (Free vs Locked)</div>
        <div style="display:flex;flex-direction:column;gap:7px;max-height:190px;overflow-y:auto;">
          ${
            topStocked.length
              ? topStocked
                  .map(
                    (s) => `
              <div class="inner-box" style="padding:7px 10px;">
                <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;">
                  <b>${esc(s.item_name)} <small>(P:${s.packing})</small></b>
                  <span>Free: <b style="color:#059669">${s.available_stock}</b> &bull; Packed: <b style="color:#2546c7">${s.total_assigned}</b></span>
                </div>
                <div style="height:8px;background:#dde6f3;border-radius:999px;overflow:hidden;display:flex;">
                  <div style="width:${(s.available_stock / maxSt) * 100}%;background:#10b981;"></div>
                  <div style="width:${(s.total_assigned / maxSt) * 100}%;background:#2546c7;"></div>
                </div>
              </div>`
                  )
                  .join("")
              : `<div class="inner-box" style="text-align:center;padding:22px;color:#64748b;">No stocked items yet.</div>`
          }
        </div>
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group">
        <div class="subtabs">
          <button class="subtab ${isSheet ? "active" : ""}" onclick="state.stockSubTab='sheet';clearSelection();renderStock()">Stock Sheet (${items.length})</button>
          <button class="subtab ${!isSheet ? "active" : ""}" onclick="state.stockSubTab='logs';clearSelection();renderStock()">Stock History (${state.cache.logs.length})</button>
        </div>
        ${
          isSheet
            ? `
          <input class="input" placeholder="Search item, packing..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderStock)" />
          ${renderComboHtml("stkDeptCombo", "All Depts...")}
          <select class="select" onchange="state.filters.stock_filter=this.value;renderStock()">
            <option value="">All Items</option>
            <option value="in_stock" ${state.filters.stock_filter === "in_stock" ? "selected" : ""}>Has Free Stock</option>
            <option value="empty" ${state.filters.stock_filter === "empty" ? "selected" : ""}>Zero Free Stock</option>
          </select>`
            : ""
        }
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        ${isSheet ? `<button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteSkus()">Delete Selected</button>` : `<button id="bulkDeleteBtn" style="display:none"></button>`}
        <button class="btn btn-excel" onclick="exportEntity('${isSheet ? "inventory" : "inventory_logs"}', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('${isSheet ? "inventory" : "inventory_logs"}', 'pdf')">PDF</button>
      </div>
    </div>

    <div class="table-wrap"><div class="table-scroll">${tableHtml}</div></div>
  `;

  if (isSheet) {
    initCombo(
      "stkDeptCombo",
      [{ value: "", label: "All Depts" }].concat(state.departments.map((d) => ({ value: d, label: d }))),
      state.filters.dept,
      (v) => {
        state.filters.dept = v;
        renderStock();
      }
    );
  }
}

const quickAddSkuStock = (skuId) => addSkuStockQty(skuId, `addStk_${skuId}`, renderStock);

// -------------------- 3. STEP 2: CUSTOMER ORDERS (PARTY-FIRST WORKSPACE) --------------------

async function renderOrders() {
  const qs = new URLSearchParams();
  if (state.filters.dept) qs.set("dept", state.filters.dept);
  if (state.filters.party_id) qs.set("party_id", state.filters.party_id);
  if (state.filters.status) qs.set("status", state.filters.status);
  if (state.filters.search) qs.set("search", state.filters.search);

  const [allOrdersRes, filteredOrdersRes, pData] = await Promise.all([
    api("/api/orders"),
    api(`/api/orders?${qs.toString()}`),
    api("/api/parties"),
  ]);
  state.cache.orders = allOrdersRes.orders;
  state.cache.partySummary = pData.parties;
  state.cache.parties = pData.parties;

  const isByCust = state.ordersSubTab === "by_customer";

  let workspaceHtml = "";
  if (isByCust) {
    // Sort parties: Ready stock first, then Packed, then Waiting, then Completed
    let parties = pData.parties.filter((p) => p.total_ordered > 0);
    if (state.filters.search) {
      const q = state.filters.search.toLowerCase();
      parties = parties.filter((p) => p.party_code.toLowerCase().includes(q));
    }
    if (state.ordersPartyFilter === "ready") parties = parties.filter((p) => p.coverable_now > 0);
    else if (state.ordersPartyFilter === "packed") parties = parties.filter((p) => p.total_assigned > 0);
    else if (state.ordersPartyFilter === "done") parties = parties.filter((p) => p.total_pending === 0 && p.total_assigned === 0);

    parties.sort((a, b) => {
      const score = (x) =>
        x.total_pending > 0 && x.coverable_now >= x.total_pending
          ? 0
          : x.coverable_now > 0
          ? 1
          : x.total_assigned > 0
          ? 2
          : x.total_pending > 0
          ? 3
          : 4;
      return score(a) - score(b) || b.coverable_now - a.coverable_now || a.party_code.localeCompare(b.party_code);
    });

    if (!state.activePartyId || !parties.some((p) => p.party_id === state.activePartyId)) {
      state.activePartyId = parties[0] ? parties[0].party_id : null;
    }

    const selParty = parties.find((p) => p.party_id === state.activePartyId) || null;
    const custLines = selParty ? allOrdersRes.orders.filter((o) => o.party_id === selParty.party_id) : [];

    const partyCardsHtml = parties.length
      ? parties
          .map((p) => {
            const isActive = p.party_id === state.activePartyId;
            let cls = "party-item";
            let lbl = "";
            if (p.total_pending === 0 && p.total_assigned === 0) {
              cls += " p-done";
              lbl = `<span class="badge badge-emerald">Completed</span>`;
            } else if (p.total_pending > 0 && p.coverable_now >= p.total_pending) {
              cls += " p-ready";
              lbl = `<span class="badge badge-emerald">All Stock Ready</span>`;
            } else if (p.coverable_now > 0) {
              cls += " p-partial";
              lbl = `<span class="badge badge-amber">${p.coverable_now} Box Ready</span>`;
            } else if (p.total_assigned > 0) {
              cls += " p-packed";
              lbl = `<span class="badge badge-cyan">${p.total_assigned} Packed</span>`;
            } else {
              lbl = `<span class="badge badge-slate">Waiting Stock</span>`;
            }
            return `
            <div class="${cls} ${isActive ? "active" : ""}" onclick="state.activePartyId=${p.party_id};renderOrders()">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <b style="font-size:13.5px;">${esc(p.party_code)}</b>
                ${lbl}
              </div>
              <div style="font-size:11px;color:#5a6c87;margin-top:4px;">
                Ord: <b>${p.total_ordered}</b> &bull; Packed: <b style="color:#2546c7">${p.total_assigned}</b> &bull; Sent: <b style="color:#059669">${p.total_dispatched}</b>
              </div>
              <div class="prog-wrap" style="margin-top:5px;height:5px;">
                <div class="prog-fill" style="width:${p.completion_pct}%"></div>
              </div>
            </div>`;
          })
          .join("")
      : `<div style="padding:20px;text-align:center;color:#64748b;font-size:12.5px;">No customers match this filter.</div>`;

    const rightPanelHtml = selParty
      ? `
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-title" style="font-size:17px;">Customer: ${esc(selParty.party_code)} <span style="font-size:12px;font-weight:500;color:#64748b;">(${esc(selParty.actual_name_display)})</span></div>
            <div class="card-sub">
              Ordered: <b>${fmtNum(selParty.total_ordered)}</b> &bull;
              Packed: <b style="color:#2546c7">${fmtNum(selParty.total_assigned)}</b> &bull;
              Dispatched: <b style="color:#059669">${fmtNum(selParty.total_dispatched)}</b> &bull;
              Left: <b style="color:#d97706">${fmtNum(selParty.total_pending)}</b>
            </div>
          </div>
          <div style="display:flex;gap:7px;flex-wrap:wrap;">
            ${selParty.coverable_now > 0 ? `<button class="btn btn-primary" onclick="packAllForCustomer(${selParty.party_id})">&#9889; Pack All Ready (${fmtNum(selParty.coverable_now)} box)</button>` : ""}
            ${selParty.total_assigned > 0 ? `<button class="btn btn-emerald" onclick="openCreateDispatchModal(${selParty.party_id})">&#128666; Send to Dispatch (${fmtNum(selParty.total_assigned)} box)</button>` : ""}
            <button class="btn btn-soft btn-xs" onclick="openNewOrderModal(${selParty.party_id})">+ Add Item</button>
          </div>
        </div>

        <div class="table-wrap">
          <div class="table-scroll" style="max-height:54vh;">
            <table>
              <thead>
                <tr>
                  <th>Item Name</th>
                  <th>Dept / Pack</th>
                  <th class="num">Ordered</th>
                  <th class="num">Packed</th>
                  <th class="num">Sent</th>
                  <th class="num">Left</th>
                  <th class="num">Free in Godown</th>
                  <th>Pack / Unpack</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${custLines
                  .map((o) => {
                    const rowCls =
                      o.pending_qty > 0 && o.available_stock >= o.pending_qty
                        ? "row-stock-full"
                        : o.can_assign_now > 0
                        ? "row-stock-partial"
                        : "";
                    return `
                  <tr class="${rowCls}">
                    <td><b>${esc(o.item_name)}</b><br><small style="color:#64748b;">${esc(o.order_date)}</small></td>
                    <td><span class="badge badge-indigo">${esc(o.dept)}</span> <small>P:${o.packing}</small></td>
                    <td class="num"><b>${o.ordered_qty}</b></td>
                    <td class="num" style="color:#2546c7;font-weight:700;">${o.assigned_qty}</td>
                    <td class="num" style="color:#059669;font-weight:700;">${o.dispatched_qty}</td>
                    <td class="num" style="color:#d97706;font-weight:700;">${o.pending_qty}</td>
                    <td class="num"><span class="badge ${o.available_stock > 0 ? "badge-emerald" : "badge-rose"}">${o.available_stock} Free</span></td>
                    <td style="white-space:nowrap;">
                      ${
                        o.pending_qty > 0
                          ? `<div class="inline-qty-group">
                               <input type="number" class="inline-qty-input" id="packQty_${o.id}" min="1" max="${o.ordered_qty}" value="${o.can_assign_now > 0 ? o.can_assign_now : o.pending_qty}" />
                               <button class="btn btn-primary btn-xs" onclick="inlinePackOrder(${o.id})">Pack</button>
                             </div>`
                          : `<span class="badge badge-emerald">All Packed/Sent</span>`
                      }
                      ${o.assigned_qty > 0 ? `<button class="btn btn-soft btn-xs" style="margin-left:4px;" onclick="unassignOrder(${o.id}, ${o.assigned_qty})" title="Release packed boxes back to Free Stock">Unpack</button>` : ""}
                    </td>
                    <td style="white-space:nowrap;">
                      <button class="btn btn-soft btn-xs" onclick="openEditOrderModal(${o.id})">Edit</button>
                      <button class="btn btn-danger btn-xs" onclick="deleteOrder(${o.id})">Del</button>
                    </td>
                  </tr>`;
                  })
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>`
      : `<div class="card" style="text-align:center;padding:42px;color:#64748b;">
           <h3>No Customer Orders Yet</h3>
           <p style="margin:8px 0 16px;">Import your Excel Order Sheet or click "+ New Order" to create customer orders.</p>
           <div style="display:flex;gap:8px;justify-content:center;">
             <button class="btn btn-primary" onclick="openImportExcelModal()">Import Excel</button>
             <button class="btn btn-emerald" onclick="openNewOrderModal()">+ New Order</button>
           </div>
         </div>`;

    workspaceHtml = `
      <div class="split-workspace">
        <div class="party-list-panel">
          <div style="padding:10px;border-bottom:1px solid var(--border);display:flex;flex-direction:column;gap:8px;">
            <input class="input" placeholder="Search customer code..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderOrders)" />
            <div style="display:flex;gap:4px;flex-wrap:wrap;">
              <button class="btn btn-xs ${state.ordersPartyFilter === "all" ? "btn-primary" : "btn-soft"}" onclick="state.ordersPartyFilter='all';renderOrders()">All</button>
              <button class="btn btn-xs ${state.ordersPartyFilter === "ready" ? "btn-emerald" : "btn-soft"}" onclick="state.ordersPartyFilter='ready';renderOrders()">Stock Ready</button>
              <button class="btn btn-xs ${state.ordersPartyFilter === "packed" ? "btn-primary" : "btn-soft"}" onclick="state.ordersPartyFilter='packed';renderOrders()">Packed</button>
              <button class="btn btn-xs ${state.ordersPartyFilter === "done" ? "btn-primary" : "btn-soft"}" onclick="state.ordersPartyFilter='done';renderOrders()">Done</button>
            </div>
          </div>
          <div class="party-list-scroll">${partyCardsHtml}</div>
        </div>
        <div>${rightPanelHtml}</div>
      </div>`;
  } else {
    const displayed = state.filters.onlyStockAvail
      ? filteredOrdersRes.orders.filter((o) => o.can_assign_now > 0)
      : filteredOrdersRes.orders;
    const allIds = displayed.map((o) => o.id);
    workspaceHtml = `
      <div class="toolbar">
        <div class="toolbar-group">
          <input class="input" placeholder="Search item or party..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderOrders)" />
          ${renderComboHtml("ordDeptCombo", "All Depts...")}
          ${renderComboHtml("ordPartyCombo", "All Parties...")}
          <button class="btn ${state.filters.onlyStockAvail ? "btn-emerald" : "btn-soft"} btn-xs" onclick="state.filters.onlyStockAvail=!state.filters.onlyStockAvail;renderOrders()">
            ${state.filters.onlyStockAvail ? "&#10003; Stock Ready Only" : "Show Stock Ready Only"}
          </button>
        </div>
        <div class="toolbar-group">
          <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
          <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteOrders()">Delete Selected</button>
          <button class="btn btn-excel" onclick="exportEntity('orders', 'xlsx')">Excel</button>
          <button class="btn btn-pdf" onclick="exportEntity('orders', 'pdf')">PDF</button>
        </div>
      </div>
      <div class="table-wrap">
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
                <th>Party Code</th>
                <th>Item Name</th>
                <th>Dept / Pack</th>
                <th class="num">Ordered</th>
                <th class="num">Packed</th>
                <th class="num">Sent</th>
                <th class="num">Left</th>
                <th class="num">Free Stock</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              ${
                displayed.length
                  ? displayed
                      .map((o) => {
                        const rowCls =
                          o.pending_qty > 0 && o.available_stock >= o.pending_qty
                            ? "row-stock-full"
                            : o.can_assign_now > 0
                            ? "row-stock-partial"
                            : "";
                        return `
                <tr class="${rowCls}">
                  <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${o.id}, this.checked)" /></td>
                  <td><b>${esc(o.party_code)}</b></td>
                  <td><b>${esc(o.item_name)}</b></td>
                  <td><span class="badge badge-indigo">${esc(o.dept)}</span> <small>P:${o.packing}</small></td>
                  <td class="num"><b>${o.ordered_qty}</b></td>
                  <td class="num" style="color:#2546c7;font-weight:700;">${o.assigned_qty}</td>
                  <td class="num" style="color:#059669;font-weight:700;">${o.dispatched_qty}</td>
                  <td class="num" style="color:#d97706;font-weight:700;">${o.pending_qty}</td>
                  <td class="num"><span class="badge ${o.available_stock > 0 ? "badge-emerald" : "badge-rose"}">${o.available_stock}</span></td>
                  <td>${statusBadge(o.status)}</td>
                  <td style="white-space:nowrap;">
                    <button class="btn btn-primary btn-xs" onclick="openCustomerAndJump(${o.party_id})">Open</button>
                    <button class="btn btn-soft btn-xs" onclick="openEditOrderModal(${o.id})">Edit</button>
                    <button class="btn btn-danger btn-xs" onclick="deleteOrder(${o.id})">Del</button>
                  </td>
                </tr>`;
                      })
                      .join("")
                  : `<tr><td colspan="11" style="text-align:center;padding:24px;">No orders match your filter.</td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>`;
  }

  document.getElementById("appContent").innerHTML = `
    <div class="hero-bar">
      <div class="hero-left">
        <div class="hero-icon">&#128203;</div>
        <div>
          <div class="hero-label">Step 2 of Daily Flow &mdash; Customer Orders</div>
          <div style="font-size:15px;font-weight:700;">Select a Customer &amp; Pack Available Stock</div>
          <div style="font-size:11.5px;color:#cbd5e1;">Green = All items in stock &bull; Amber = Some items in stock. Packing locks stock so another customer cannot take the same boxes.</div>
        </div>
      </div>
      <div class="hero-right">
        <div class="subtabs" style="background:rgba(255,255,255,0.16);">
          <button class="subtab ${isByCust ? "active" : ""}" onclick="state.ordersSubTab='by_customer';clearSelection();renderOrders()">By Customer (Easy View)</button>
          <button class="subtab ${!isByCust ? "active" : ""}" onclick="state.ordersSubTab='all_lines';clearSelection();renderOrders()">All Order Lines (${allOrdersRes.orders.length})</button>
        </div>
        <button class="btn btn-emerald" onclick="openNewOrderModal()">+ New Order</button>
        <button class="btn btn-excel" onclick="exportEntity('orders', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('orders', 'pdf')">PDF</button>
      </div>
    </div>

    ${workspaceHtml}
  `;

  if (!isByCust) {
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

async function inlinePackOrder(orderId) {
  const inp = document.getElementById(`packQty_${orderId}`);
  const qty = Number(inp ? inp.value : 0);
  if (!qty || qty <= 0) {
    toast("Enter a valid quantity to pack.", true);
    return;
  }
  try {
    const res = await api("/api/orders/assign", {
      method: "POST",
      body: JSON.stringify({ order_id: orderId, qty }),
    });
    toast(`Packed ${qty} box(es)! Remaining free stock: ${res.new_available_stock}`);
    renderOrders();
  } catch (e) {
    toast(e.message, true);
  }
}

async function packAllForCustomer(partyId) {
  try {
    const res = await api("/api/smart-decider/apply", {
      method: "POST",
      body: JSON.stringify({ party_id: partyId, auto_dispatch: false }),
    });
    toast(`Packed ${res.newly_assigned_boxes} available box(es) for ${res.party_code}!`);
    renderOrders();
  } catch (e) {
    toast(e.message, true);
  }
}

async function unassignOrder(orderId, qty) {
  try {
    await api("/api/orders/unassign", { method: "POST", body: JSON.stringify({ order_id: orderId, qty }) });
    toast(`Unpacked ${qty} box(es) back to free stock.`);
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 4. STEP 3: DISPATCH --------------------

async function renderDispatch() {
  const qs = new URLSearchParams();
  if (state.filters.search) qs.set("search", state.filters.search);
  const [data, smartData] = await Promise.all([
    api(`/api/dispatches?${qs.toString()}`),
    state.settings.smart_decider_enabled ? api("/api/smart-decider") : Promise.resolve(null),
  ]);
  state.cache.dispatches = data.dispatches;
  state.cache.readyQueue = data.ready_queue;

  const isReady = state.dispatchSubTab === "ready";
  const readyByParty = new Map();
  data.ready_queue.forEach((o) => {
    if (!readyByParty.has(o.party_id)) {
      readyByParty.set(o.party_id, { party_id: o.party_id, party_code: o.party_code, boxes: 0, lines: [] });
    }
    const g = readyByParty.get(o.party_id);
    g.boxes += o.assigned_qty;
    g.lines.push(o);
  });
  const readyGroups = Array.from(readyByParty.values());
  const allIds = isReady ? data.ready_queue.map((o) => o.id) : data.dispatches.map((d) => d.id);

  const smartQuickHtml =
    state.settings.smart_decider_enabled && smartData && smartData.recommended_today.length
      ? `
    <div class="smart-banner">
      <div>
        <strong style="font-size:13px;color:#1b2a78;">&#9889; Smart Advisor: ${smartData.recommended_today.length} customer(s) can be packed &amp; dispatched 100% right now!</strong>
        <div class="smart-chips">
          ${smartData.recommended_today
            .slice(0, 4)
            .map(
              (p) =>
                `<button class="btn btn-emerald btn-xs" onclick="smartFinishDispatch(${p.party_id})">&#128666; Finish &amp; Dispatch ${esc(p.party_code)} (${p.total_pending} box)</button>`
            )
            .join("")}
        </div>
      </div>
    </div>`
      : "";

  const readyCardsHtml = readyGroups.length
    ? `<div class="grid-2">
        ${readyGroups
          .map(
            (g) => `
          <div class="card" style="border-left:4px solid #059669;">
            <div class="card-head">
              <div>
                <div class="card-title" style="font-size:16px;">${esc(g.party_code)}</div>
                <div class="card-sub">${g.lines.length} item(s) packed &bull; <b>${fmtNum(g.boxes)} boxes</b> ready</div>
              </div>
              <button class="btn btn-emerald" onclick="openCreateDispatchModal(${g.party_id})">&#128666; Dispatch Now</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:5px;font-size:12px;">
              ${g.lines
                .map(
                  (l) => `
                <div class="inner-box" style="padding:6px 10px;display:flex;justify-content:space-between;">
                  <span><b>${esc(l.item_name)}</b> (${esc(l.dept)}, P:${l.packing})</span>
                  <b>${l.assigned_qty} box</b>
                </div>`
                )
                .join("")}
            </div>
          </div>`
          )
          .join("")}
      </div>`
    : `<div class="card" style="text-align:center;padding:34px;color:#64748b;">
         <h3>No Packed Orders Waiting</h3>
         <p style="margin:6px 0 14px;">Go to <b>2. Customer Orders</b> to pack available stock for a customer, or click <b>+ Direct Dispatch</b>.</p>
         <div style="display:flex;gap:8px;justify-content:center;">
           <button class="btn btn-primary" onclick="navigate('orders')">Go to Customer Orders</button>
           <button class="btn btn-emerald" onclick="openCreateDispatchModal(null)">+ Direct Dispatch</button>
         </div>
       </div>`;

  const historyHtml = `
    <div class="table-wrap">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th>
              <th>Dispatch Ref</th>
              <th>Date</th>
              <th>Party Code</th>
              <th class="num">Boxes</th>
              <th>Items Sent</th>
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
                <td>${esc(d.vehicle_no || d.remarks || "-")}</td>
                <td>${statusBadge(d.status)}</td>
                <td style="white-space:nowrap;">
                  <button class="btn btn-soft btn-xs" onclick="openEditDispatchModal(${d.id})">Edit</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteDispatch(${d.id})">Del &amp; Restore</button>
                </td>
              </tr>`
                    )
                    .join("")
                : `<tr><td colspan="9" style="text-align:center;padding:24px;color:#64748b;">No dispatches recorded yet.</td></tr>`
            }
          </tbody>
        </table>
      </div>
    </div>`;

  document.getElementById("appContent").innerHTML = `
    <div class="hero-bar">
      <div class="hero-left">
        <div class="hero-icon">&#128666;</div>
        <div>
          <div class="hero-label">Step 3 of Daily Flow &mdash; Dispatch</div>
          <div style="font-size:15px;font-weight:700;">Send Packed Orders &amp; Track Dispatched History</div>
          <div style="font-size:11.5px;color:#cbd5e1;">Click "Dispatch Now" on any ready customer to deduct stock and mark their order as Dispatched.</div>
        </div>
      </div>
      <div class="hero-right">
        <button class="btn btn-emerald" onclick="openCreateDispatchModal(null)">+ Direct Dispatch</button>
        <button class="btn btn-excel" onclick="exportEntity('dispatches', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('dispatches', 'pdf')">PDF</button>
      </div>
    </div>

    ${smartQuickHtml}

    <div class="toolbar">
      <div class="toolbar-group">
        <div class="subtabs">
          <button class="subtab ${isReady ? "active" : ""}" onclick="state.dispatchSubTab='ready';clearSelection();renderDispatch()">Ready to Send (${readyGroups.length} parties)</button>
          <button class="subtab ${!isReady ? "active" : ""}" onclick="state.dispatchSubTab='history';clearSelection();renderDispatch()">Dispatched History (${data.dispatches.length})</button>
        </div>
        ${!isReady ? `<input class="input" placeholder="Search party, ref, vehicle..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderDispatch)" />` : ""}
      </div>
      <div class="toolbar-group">
        ${
          !isReady
            ? `<span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
               <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteDispatches()">Delete Selected</button>`
            : ""
        }
        <button class="btn btn-excel" onclick="exportEntity('${isReady ? "orders" : "dispatches"}', 'xlsx')">Excel</button>
        <button class="btn btn-pdf" onclick="exportEntity('${isReady ? "orders" : "dispatches"}', 'pdf')">PDF</button>
      </div>
    </div>

    ${isReady ? readyCardsHtml : historyHtml}
  `;
}

async function smartFinishDispatch(partyId) {
  if (!confirm("Pack all remaining items and dispatch this customer now?")) return;
  try {
    const res = await api("/api/smart-decider/apply", {
      method: "POST",
      body: JSON.stringify({ party_id: partyId, auto_dispatch: true }),
    });
    toast(`${res.party_code} dispatched (${res.challan_no})!`);
    state.dispatchSubTab = "history";
    renderPage();
  } catch (e) {
    toast(e.message, true);
  }
}

// -------------------- 5. STEP 4: REPORTS --------------------

async function renderReports() {
  const rt = state.reportType;
  const qs = new URLSearchParams();
  if (state.filters.search) qs.set("search", state.filters.search);
  if (state.filters.dept) qs.set("dept", state.filters.dept);
  const data = await api(`/api/reports/${rt}?${qs.toString()}`);

  const exportMap = {
    party_completion: "report_party_completion",
    inventory_status: "report_inventory_status",
    shortage: "report_shortage",
    dept_summary: "report_dept_summary",
    dispatch_register: "report_dispatch_register",
  };

  let head = "";
  let body = "";
  let allIds = [];

  if (rt === "party_completion") {
    allIds = data.rows.map((r) => r.party_id);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Party Code</th><th class="num">Ordered</th><th class="num">Packed</th><th class="num">Sent</th><th class="num">Left</th><th>Done %</th><th>Status</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.party_id}, this.checked)" /></td>
        <td><b>${esc(r.party_code)}</b></td><td class="num">${fmtNum(r.total_ordered)}</td>
        <td class="num" style="color:#2546c7">${fmtNum(r.total_assigned)}</td><td class="num" style="color:#059669">${fmtNum(r.total_dispatched)}</td>
        <td class="num" style="color:#d97706">${fmtNum(r.total_pending)}</td><td><b>${r.completion_pct}%</b></td><td>${statusBadge(r.status)}</td>
      </tr>`
      )
      .join("");
  } else if (rt === "dept_summary") {
    allIds = data.rows.map((_, i) => i + 1);
    head = `<tr><th>Department</th><th class="num">Items</th><th class="num">In Godown</th><th class="num">Free</th><th class="num">Ordered</th><th class="num">Packed</th><th class="num">Sent</th><th class="num">Left</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td><b>${esc(r.dept)}</b></td><td class="num">${r.total_skus}</td><td class="num">${fmtNum(r.total_on_hand)}</td>
        <td class="num" style="color:#059669">${fmtNum(r.available_stock)}</td><td class="num"><b>${fmtNum(r.total_ordered)}</b></td>
        <td class="num" style="color:#2546c7">${fmtNum(r.total_assigned)}</td><td class="num" style="color:#059669">${fmtNum(r.total_dispatched)}</td>
        <td class="num" style="color:#d97706">${fmtNum(r.pending_qty)}</td>
      </tr>`
      )
      .join("");
  } else if (rt === "inventory_status" || rt === "shortage") {
    allIds = data.rows.map((r) => r.id);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Item Name</th><th>Dept</th><th class="num">Pack</th><th class="num">In Godown</th><th class="num">Packed</th><th class="num">Free</th><th class="num">Ordered Left</th><th class="num">Shortfall</th><th>Health</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.id}, this.checked)" /></td>
        <td><b>${esc(r.item_name)}</b></td><td>${esc(r.dept)}</td><td class="num">${r.packing}</td>
        <td class="num">${fmtNum(r.stock_on_hand)}</td><td class="num">${fmtNum(r.total_assigned)}</td>
        <td class="num" style="color:#059669">${fmtNum(r.available_stock)}</td><td class="num">${fmtNum(r.pending_demand)}</td>
        <td class="num" style="color:#dc2626;font-weight:700;">${fmtNum(r.shortfall)}</td><td>${statusBadge(r.health_status)}</td>
      </tr>`
      )
      .join("");
  } else {
    allIds = data.rows.map((r) => r.id);
    head = `<tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Ref</th><th>Date</th><th>Party Code</th><th class="num">Boxes</th><th>Items</th><th>Note</th><th>Status</th></tr>`;
    body = data.rows
      .map(
        (r) => `<tr>
        <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${r.id}, this.checked)" /></td>
        <td><b>${esc(r.challan_no)}</b></td><td>${esc(r.dispatch_date)}</td><td><b>${esc(r.party_code)}</b></td>
        <td class="num"><b>${fmtNum(r.total_boxes)}</b></td><td>${esc(r.items_summary)}</td>
        <td>${esc(r.vehicle_no || r.remarks || "-")}</td><td>${statusBadge(r.status)}</td>
      </tr>`
      )
      .join("");
  }

  document.getElementById("appContent").innerHTML = `
    <div class="toolbar">
      <div class="toolbar-group">
        <select class="select" onchange="state.reportType=this.value;clearSelection();renderReports()">
          <option value="party_completion" ${rt === "party_completion" ? "selected" : ""}>Customer Summary Report</option>
          <option value="inventory_status" ${rt === "inventory_status" ? "selected" : ""}>Full Stock Status Report</option>
          <option value="shortage" ${rt === "shortage" ? "selected" : ""}>Stock Shortage Report</option>
          <option value="dept_summary" ${rt === "dept_summary" ? "selected" : ""}>Department Summary Report</option>
          <option value="dispatch_register" ${rt === "dispatch_register" ? "selected" : ""}>Dispatch Register</option>
        </select>
        <input class="input" placeholder="Search report..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderReports)" />
        ${renderComboHtml("repDeptCombo", "All Depts...")}
      </div>
      <div class="toolbar-group">
        <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
        <button class="btn btn-excel" onclick="exportEntity('${exportMap[rt]}', 'xlsx')">Excel Export</button>
        <button class="btn btn-pdf" onclick="exportEntity('${exportMap[rt]}', 'pdf')">PDF Export</button>
      </div>
    </div>
    <div class="table-wrap"><div class="table-scroll"><table><thead>${head}</thead><tbody>${body || `<tr><td colspan="10" style="text-align:center;padding:24px;">No rows found.</td></tr>`}</tbody></table></div></div>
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

// -------------------- 6. SETUP (PARTIES & DEPTS) --------------------

async function renderSetup() {
  const isParties = state.setupSubTab === "parties";
  const qs = state.filters.search ? `?search=${encodeURIComponent(state.filters.search)}` : "";

  if (isParties) {
    const data = await api(`/api/parties${qs}`);
    state.cache.parties = data.parties;
    const allIds = data.parties.map((p) => p.party_id);
    document.getElementById("appContent").innerHTML = `
      <div class="toolbar">
        <div class="toolbar-group">
          <div class="subtabs">
            <button class="subtab active" onclick="state.setupSubTab='parties';clearSelection();renderSetup()">Party Codes (${data.parties.length})</button>
            <button class="subtab" onclick="state.setupSubTab='depts';clearSelection();renderSetup()">Departments</button>
          </div>
          <input class="input" placeholder="Search party code or city..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderSetup)" />
          <button class="btn btn-primary btn-xs" onclick="openPartyModal(null)">+ Add Party Code</button>
          <span class="badge ${data.privacy_mask_enabled ? "badge-indigo" : "badge-amber"}">
            ${data.privacy_mask_enabled ? "&#128274; Real Names Hidden" : "&#128275; Real Names Visible"}
          </span>
        </div>
        <div class="toolbar-group">
          <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
          <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteParties()">Delete Selected</button>
          <button class="btn btn-excel" onclick="exportEntity('parties', 'xlsx')">Excel</button>
          <button class="btn btn-pdf" onclick="exportEntity('parties', 'pdf')">PDF</button>
        </div>
      </div>
      <div class="table-wrap"><div class="table-scroll">
        <table>
          <thead><tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Party Code</th><th>Real Name</th><th>City</th><th class="num">Ordered</th><th class="num">Sent</th><th class="num">Left</th><th>Actions</th></tr></thead>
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
                <td style="white-space:nowrap;">
                  <button class="btn btn-soft btn-xs" onclick="openPartyModal(${p.party_id})">Edit</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteParty(${p.party_id})">Del</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div></div>
      ${renderActivationCard(state.trial)}`;
  } else {
    const data = await api(`/api/departments${qs}`);
    state.cache.depts = data.departments;
    state.departments = data.departments.map((d) => d.dept_code);
    const allIds = data.departments.map((d) => d.id);
    document.getElementById("appContent").innerHTML = `
      <div class="toolbar">
        <div class="toolbar-group">
          <div class="subtabs">
            <button class="subtab" onclick="state.setupSubTab='parties';clearSelection();renderSetup()">Party Codes</button>
            <button class="subtab active" onclick="state.setupSubTab='depts';clearSelection();renderSetup()">Departments (${data.departments.length})</button>
          </div>
          <input class="input" placeholder="Search department..." value="${esc(state.filters.search)}" oninput="debouncedSearch(this.value, renderSetup)" />
          <button class="btn btn-primary btn-xs" onclick="openDeptModal(null)">+ Add Department</button>
        </div>
        <div class="toolbar-group">
          <span class="badge badge-indigo" id="selectedCountLabel">0 selected</span>
          <button class="btn btn-danger btn-xs" id="bulkDeleteBtn" disabled onclick="bulkDeleteDepts()">Delete Selected</button>
          <button class="btn btn-excel" onclick="exportEntity('departments', 'xlsx')">Excel</button>
          <button class="btn btn-pdf" onclick="exportEntity('departments', 'pdf')">PDF</button>
        </div>
      </div>
      <div class="table-wrap"><div class="table-scroll">
        <table>
          <thead><tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allIds.join(",")}])" /></th><th>Dept Code</th><th>Department Name</th><th>Head</th><th>Description</th><th class="num">Items</th><th class="num">In Godown</th><th class="num">Ordered</th><th>Actions</th></tr></thead>
          <tbody>
            ${data.departments
              .map(
                (d) => `
              <tr>
                <td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${d.id}, this.checked)" /></td>
                <td><span class="badge badge-indigo">${esc(d.dept_code)}</span></td>
                <td><b>${esc(d.dept_name)}</b></td>
                <td>${esc(d.head_name || "-")}</td>
                <td>${esc(d.description || "-")}</td>
                <td class="num">${d.sku_count}</td>
                <td class="num">${fmtNum(d.total_on_hand)}</td>
                <td class="num"><b>${fmtNum(d.total_ordered)}</b></td>
                <td style="white-space:nowrap;">
                  <button class="btn btn-soft btn-xs" onclick="openDeptModal(${d.id})">Edit</button>
                  <button class="btn btn-danger btn-xs" onclick="deleteDept(${d.id})">Del</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div></div>
      ${renderActivationCard(state.trial)}`;
  }
}

// -------------------- 7. SOFTWARE UPDATE & BACKUPS --------------------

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
    ? `<div class="card" style="background:#fffbeb;border-color:#fcd34d;color:#92400e;flex-direction:row;align-items:center;gap:10px;padding:12px 16px;"><span>&#9888;</span><span>${esc(upd.error)}</span></div>`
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
        <p style="font-size:12px;color:var(--text-muted);margin-bottom:12px;">Stay on that window and choose Next, then Install, then Finish. There is no need to open the Downloads folder.</p>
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
            <div style="font-size:12px;color:var(--text-muted);">Version ${esc(upd.latest_version)}${upd.release_date ? " &middot; Released " + esc(upd.release_date) : ""}${upd.filesize_mb && upd.filesize_mb !== "Setup" ? " &middot; " + esc(upd.filesize_mb) : ""}</div>
          </div>
        </div>
        <div style="text-align:right;"><div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--text-muted);">Installed version</div><div style="font-size:18px;font-weight:800;">v${esc(upd.current_version)}</div></div>
      </div>
      ${upd.summary ? `<p style="font-size:13px;line-height:1.5;">${esc(upd.summary)}</p>` : ""}
      ${actionBoxHtml(true)}
    </div>`
    : `
    <div class="card">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;">
        <div style="display:flex;align-items:center;gap:13px;">
          <div style="width:44px;height:44px;border-radius:11px;background:#059669;color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;">&#10003;</div>
          <div><h4 style="font-size:16px;font-weight:700;margin-bottom:3px;">You are using the latest version</h4><p style="font-size:12.5px;color:var(--text-muted);">SmartOrder Pro is up to date. A newer release will appear automatically when published.</p></div>
        </div>
        <div style="text-align:right;"><div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--text-muted);">Current version</div><div style="font-size:18px;font-weight:800;color:#059669;">v${esc(upd.current_version)}</div><div style="font-size:11.5px;color:var(--text-muted);">Last checked ${esc(upd.checked_at)}</div></div>
      </div>
      ${upd.download_url ? actionBoxHtml(false) : ""}
    </div>`;

  const highlightsHtml =
    upd.highlights && upd.highlights.length
      ? `
    <div class="card">
      <div class="card-head"><div class="card-title">What is included in this release</div><div class="toolbar-group"><button class="btn btn-excel btn-xs" onclick="exportEntity('updates', 'xlsx')">Excel</button><button class="btn btn-pdf btn-xs" onclick="exportEntity('updates', 'pdf')">PDF</button></div></div>
      <div style="display:flex;flex-direction:column;gap:9px;">
        ${upd.highlights
          .map((item) => {
            const cls = item.category === "fix" ? "badge-rose" : item.category === "new" || item.category === "feature" ? "badge-emerald" : "badge-indigo";
            return `<div class="inner-box" style="display:flex;align-items:flex-start;gap:12px;"><span class="badge ${cls}" style="margin-top:2px;">${esc(item.badge || "Update")}</span><div><div style="font-weight:700;font-size:13px;">${esc(item.title)}</div><div style="font-size:12px;color:var(--text-muted);margin-top:2px;">${esc(item.detail)}</div></div></div>`;
          })
          .join("")}
      </div>
    </div>`
      : "";

  const historyHtml =
    upd.history && upd.history.length
      ? `<div class="card"><div class="card-title">Earlier releases</div><div style="display:flex;flex-direction:column;gap:12px;">${upd.history.map((item) => `<div style="border-left:3px solid #10b981;padding-left:12px;"><div style="font-weight:700;font-size:13.5px;">${esc(item.title)}</div><div style="font-size:11.5px;color:var(--text-muted);">${esc(item.release_date)}</div><div style="font-size:12.5px;margin-top:3px;">${esc(item.summary)}</div></div>`).join("")}</div></div>`
      : "";

  document.getElementById("appContent").innerHTML = `
    <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;">
      <div><h2 style="font-size:19px;font-weight:800;">&#128640; Software Update</h2><p style="font-size:12.5px;color:var(--text-muted);margin-top:2px;">Check for a new release, review what has changed, and install it on this computer.</p></div>
      <button id="btnCheckUpdates" type="button" class="btn btn-soft" onclick="manualCheckUpdates()"><span id="checkSpinner" style="display:none;">&#8987;</span><span>&#128260; Check for Updates</span></button>
    </div>
    ${errBanner}
    ${renderActivationCard(state.trial)}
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
      <div class="toolbar-group"><button class="btn btn-excel" onclick="exportEntity('backups', 'xlsx')">Excel</button><button class="btn btn-pdf" onclick="exportEntity('backups', 'pdf')">PDF</button></div>
    </div>
    <div class="table-wrap"><div class="table-scroll" style="max-height:28vh;">
      <table>
        <thead><tr><th class="chk-col"><input type="checkbox" onclick="toggleSelectAll(this, [${allBackupIds.join(",")}])" /></th><th>Backup Filename</th><th>Label</th><th>Created At</th><th class="num">Size (KB)</th><th>Integrity</th><th>Actions</th></tr></thead>
        <tbody>
          ${backups.length ? backups.map((b, idx) => `<tr><td class="chk-col"><input type="checkbox" class="row-chk" onchange="toggleRowSelect(${idx + 1}, this.checked)" /></td><td><b>${esc(b.filename)}</b></td><td>${statusBadge(b.label)}</td><td>${esc(b.created_at)}</td><td class="num">${b.size_kb} KB</td><td><span class="badge badge-emerald">${esc(b.integrity || "ok")}</span></td><td style="white-space:nowrap;"><button class="btn btn-primary btn-xs" onclick="restoreBackup('${esc(b.filename)}')">Restore</button> <button class="btn btn-danger btn-xs" onclick="deleteBackupFile('${esc(b.filename)}')">Del</button></td></tr>`).join("") : `<tr><td colspan="7" style="text-align:center;padding:18px;color:#64748b;">No backups yet.</td></tr>`}
        </tbody>
      </table>
    </div></div>`;
}

function manualCheckUpdates() {
  const btn = document.getElementById("btnCheckUpdates");
  const spinner = document.getElementById("checkSpinner");
  if (btn) btn.disabled = true;
  if (spinner) spinner.style.display = "inline-block";
  sessionStorage.removeItem("smartorder_upd_avail");
  fetch("/api/updates/check").then((r) => r.json()).then(() => renderUpdates()).catch(() => { if (spinner) spinner.style.display = "none"; if (btn) btn.disabled = false; toast("Could not reach update service.", true); });
}

function resetUpdateUI() {
  if (_updPollTimer) { clearInterval(_updPollTimer); _updPollTimer = null; }
  document.getElementById("btnGroupInitial").style.display = "flex";
  document.getElementById("progressSection").style.display = "none";
  document.getElementById("installingSection").style.display = "none";
}

function startUpdateDownload(url, version) {
  document.getElementById("btnGroupInitial").style.display = "none";
  document.getElementById("progressSection").style.display = "block";
  fetch("/api/updates/download", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ download_url: url, version }) })
    .then((r) => r.json())
    .then((d) => { if (d.success) _updPollTimer = setInterval(checkDownloadProgress, 500); else { toast(d.message || "Download failed.", true); resetUpdateUI(); } })
    .catch(() => { toast("Download failed.", true); resetUpdateUI(); });
}

function checkDownloadProgress() {
  fetch("/api/updates/status").then((r) => r.json()).then((st) => {
    if (st.status === "downloading") {
      const pct = st.progress || 0;
      document.getElementById("progressBar").style.width = pct + "%";
      document.getElementById("progressPercent").innerText = pct + "%";
      document.getElementById("downloadSizeInfo").innerText = (st.downloaded_mb || 0) + " MB / " + (st.total_mb || 0) + " MB";
      document.getElementById("downloadSpeedInfo").innerText = st.speed || "Downloading";
    } else if (st.status === "completed") {
      clearInterval(_updPollTimer); _updPollTimer = null;
      document.getElementById("progressStatusText").innerText = "Download complete";
      setTimeout(applyUpdateInstallation, 800);
    } else if (st.status === "error") {
      clearInterval(_updPollTimer); _updPollTimer = null;
      toast(st.error_message || "Download error.", true); resetUpdateUI();
    }
  });
}

function applyUpdateInstallation() {
  document.getElementById("btnGroupInitial").style.display = "none";
  document.getElementById("progressSection").style.display = "none";
  document.getElementById("installingSection").style.display = "block";
  fetch("/api/updates/install", { method: "POST" }).then((r) => r.json()).then((d) => toast(d.message, !d.success));
}

// -------------------- Shared Modals & CRUD Actions --------------------

async function openDailyOpeningModal() {
  const res = await api("/api/inventory");
  const skus = res.items;
  openModal(
    "Bulk Daily Opening Stock Entry",
    `
      <div style="display:flex;gap:10px;flex-wrap:wrap;" class="inner-box">
        <div class="field" style="flex:1;"><label>Date</label><input type="date" class="input" id="bulkOpenDate" value="${state.today}" /></div>
        <div class="field" style="flex:1;"><label>Mode</label><select class="select" id="bulkOpenMode"><option value="add">Add Today's Stock (+)</option><option value="set">Set Total Stock (=)</option></select></div>
        <div class="field" style="flex:1;"><label>Filter Items</label><input class="input" placeholder="Search..." oninput="filterOpeningRows(this.value)" /></div>
      </div>
      <div class="table-scroll" style="max-height:46vh;border:1px solid var(--border);border-radius:10px;">
        <table>
          <thead><tr><th>Item (Dept / Pack)</th><th class="num">In Godown</th><th class="num">Packed</th><th class="num">Free</th><th style="width:110px;">Qty</th></tr></thead>
          <tbody id="bulkOpeningTbody">
            ${skus.map((s) => `<tr data-search="${esc((s.item_name + " " + s.dept).toLowerCase())}"><td><b>${esc(s.item_name)}</b> <small>(${esc(s.dept)} &bull; P:${s.packing})</small></td><td class="num">${s.stock_on_hand}</td><td class="num" style="color:#2546c7">${s.total_assigned}</td><td class="num" style="color:#059669">${s.available_stock}</td><td><input type="number" class="input opening-qty-input" data-sku="${s.id}" min="0" placeholder="0" style="width:95px;" /></td></tr>`).join("")}
          </tbody>
        </table>
      </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-emerald" onclick="submitDailyOpeningBulk()">Save All</button>`,
    true
  );
}
function filterOpeningRows(q) {
  const n = q.trim().toLowerCase();
  document.querySelectorAll("#bulkOpeningTbody tr").forEach((tr) => { tr.style.display = tr.dataset.search.includes(n) ? "" : "none"; });
}
async function submitDailyOpeningBulk() {
  const logDate = document.getElementById("bulkOpenDate").value;
  const mode = document.getElementById("bulkOpenMode").value;
  const entries = [];
  document.querySelectorAll(".opening-qty-input").forEach((inp) => {
    const val = inp.value.trim();
    if (val !== "" && Number(val) >= 0) {
      if (mode === "add" && Number(val) === 0) return;
      entries.push({ sku_id: Number(inp.dataset.sku), mode, qty: Number(val), note: "Bulk Opening Entry" });
    }
  });
  if (!entries.length) return toast("Enter quantity for at least one item.", true);
  try {
    const res = await api("/api/inventory/opening-balance", { method: "POST", body: JSON.stringify({ log_date: logDate, entries }) });
    toast(`Updated stock for ${res.updated} item(s).`);
    closeModal();
    renderPage();
  } catch (e) { toast(e.message, true); }
}

function openSingleOpeningModal(skuId) {
  const s = state.cache.inventory.find((x) => x.id === skuId);
  if (!s) return;
  openModal(
    `Set / Add Stock — ${s.item_name}`,
    `<div class="inner-box" style="font-size:13px;">In Godown: <b>${s.stock_on_hand}</b> &bull; Packed: <b>${s.total_assigned}</b> &bull; Free: <b style="color:#059669">${s.available_stock}</b></div>
     <div class="form-grid">
       <div class="field"><label>Mode</label><select class="select" id="sinOpenMode"><option value="add">Add Stock (+)</option><option value="set">Set Total In Godown (=)</option></select></div>
       <div class="field"><label>Quantity</label><input type="number" class="input" id="sinOpenQty" min="0" value="0" /></div>
       <div class="field"><label>Date</label><input type="date" class="input" id="sinOpenDate" value="${state.today}" /></div>
       <div class="field"><label>Note</label><input class="input" id="sinOpenNote" placeholder="Optional note" /></div>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-emerald" onclick="submitSingleOpening(${s.id})">Save Stock</button>`
  );
}
async function submitSingleOpening(skuId) {
  try {
    await api("/api/inventory/opening-balance", {
      method: "POST",
      body: JSON.stringify({
        log_date: document.getElementById("sinOpenDate").value,
        entries: [{ sku_id: skuId, mode: document.getElementById("sinOpenMode").value, qty: Number(document.getElementById("sinOpenQty").value || 0), note: document.getElementById("sinOpenNote").value }],
      }),
    });
    toast("Stock updated."); closeModal(); renderPage();
  } catch (e) { toast(e.message, true); }
}

function openSkuModal(skuId) {
  const s = skuId ? state.cache.inventory.find((x) => x.id === skuId) : null;
  openModal(
    s ? `Edit Item — ${s.item_name}` : "Add New Item (SKU)",
    `<div class="form-grid">
       <div class="field full"><label>Item Name</label><input class="input" id="skuName" value="${esc(s ? s.item_name : "")}" /></div>
       <div class="field"><label>Department</label>${renderComboHtml("skuDeptCombo", "Select Dept...")}</div>
       <div class="field"><label>Packing</label><input type="number" class="input" id="skuPack" min="1" value="${s ? s.packing : 50}" /></div>
       <div class="field"><label>In Godown Stock</label><input type="number" class="input" id="skuStock" min="0" value="${s ? s.stock_on_hand : 0}" /></div>
       <div class="field"><label>Low Stock Alert</label><input type="number" class="input" id="skuMin" min="0" value="${s ? s.min_alert_qty : 0}" /></div>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="submitSku(${skuId || "null"})">Save Item</button>`
  );
  initCombo("skuDeptCombo", state.departments.map((d) => ({ value: d, label: d })), s ? s.dept : state.departments[0] || "AMPACK");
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
    if (skuId) await api(`/api/inventory/sku/${skuId}`, { method: "PUT", body: JSON.stringify(body) });
    else await api("/api/inventory/sku", { method: "POST", body: JSON.stringify(body) });
    toast("Item saved."); closeModal(); renderPage();
  } catch (e) { toast(e.message, true); }
}
async function deleteSku(skuId) {
  if (!confirm("Delete this item?")) return;
  try { await api(`/api/inventory/sku/${skuId}`, { method: "DELETE" }); toast("Item deleted."); renderPage(); } catch (e) { toast(e.message, true); }
}
async function bulkDeleteSkus() {
  if (!confirm(`Delete ${state.selectedIds.size} selected item(s)?`)) return;
  try { await api("/api/inventory/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) }); toast("Deleted."); clearSelection(); renderPage(); } catch (e) { toast(e.message, true); }
}

async function openNewOrderModal(prePartyId = null) {
  const [pRes, iRes] = await Promise.all([api("/api/parties"), api("/api/inventory")]);
  const parties = pRes.parties;
  const skus = iRes.items;
  openModal(
    "Add Customer Order",
    `<div class="form-grid">
       <div class="field"><label>Party Code</label>${renderComboHtml("newOrdPartyCombo", "Type Party Code...")}</div>
       <div class="field"><label>Order Date</label><input type="date" class="input" id="newOrdDate" value="${state.today}" /></div>
       <div class="field full"><label>Item / SKU</label>${renderComboHtml("newOrdSkuCombo", "Type item name...")}</div>
       <div class="field"><label>Ordered Qty (Boxes)</label><input type="number" class="input" id="newOrdQty" min="1" value="20" /></div>
       <div class="field"><label>Pack Now (Optional)</label><input type="number" class="input" id="newOrdAssign" min="0" value="0" /></div>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="submitNewOrder()">Save Order</button>`
  );
  initCombo("newOrdPartyCombo", parties.map((p) => ({ value: String(p.party_id), label: p.party_code })), String(prePartyId || (parties[0] ? parties[0].party_id : "")));
  initCombo("newOrdSkuCombo", skus.map((s) => ({ value: String(s.id), label: `${s.item_name} | ${s.dept} | P:${s.packing} (Free: ${s.available_stock})` })), skus[0] ? String(skus[0].id) : "");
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
        priority: "Normal",
        notes: "",
      }),
    });
    toast("Order saved."); closeModal(); renderPage();
  } catch (e) { toast(e.message, true); }
}

function openEditOrderModal(orderId) {
  const o = state.cache.orders.find((x) => x.id === orderId);
  if (!o) return;
  openModal(
    `Edit Order — ${o.party_code}`,
    `<div class="form-grid">
       <div class="field"><label>Ordered Qty</label><input type="number" class="input" id="edOrdQty" min="${Math.max(1, o.dispatched_qty)}" value="${o.ordered_qty}" /></div>
       <div class="field"><label>Packed Qty (Free: ${o.available_stock})</label><input type="number" class="input" id="edOrdAssign" min="0" value="${o.assigned_qty}" /></div>
       <div class="field full"><label>Notes</label><input class="input" id="edOrdNotes" value="${esc(o.notes)}" /></div>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="submitEditOrder(${o.id})">Update</button>`
  );
}
async function submitEditOrder(orderId) {
  try {
    await api(`/api/orders/${orderId}`, {
      method: "PUT",
      body: JSON.stringify({
        ordered_qty: Number(document.getElementById("edOrdQty").value),
        assigned_qty: Number(document.getElementById("edOrdAssign").value),
        notes: document.getElementById("edOrdNotes").value,
      }),
    });
    toast("Order updated."); closeModal(); renderPage();
  } catch (e) { toast(e.message, true); }
}
async function deleteOrder(orderId) {
  if (!confirm("Delete this order?")) return;
  try { await api(`/api/orders/${orderId}`, { method: "DELETE" }); toast("Order deleted."); renderPage(); } catch (e) { toast(e.message, true); }
}
async function bulkDeleteOrders() {
  if (!confirm(`Delete ${state.selectedIds.size} selected order(s)?`)) return;
  try { await api("/api/orders/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) }); toast("Deleted."); clearSelection(); renderPage(); } catch (e) { toast(e.message, true); }
}

async function openCreateDispatchModal(preselectPartyId) {
  const [pRes, oRes] = await Promise.all([api("/api/parties"), api("/api/orders")]);
  const parties = pRes.parties.filter((p) => p.total_ordered > p.total_dispatched);
  const chosenParty = preselectPartyId || (parties[0] ? parties[0].party_id : "");
  window._modalOrdersCache = oRes.orders;

  openModal(
    "Confirm Dispatch",
    `<div class="form-grid">
       <div class="field"><label>Party Code</label>${renderComboHtml("dspPartyCombo", "Type Party Code...")}</div>
       <div class="field"><label>Dispatch Date</label><input type="date" class="input" id="dspDate" value="${state.today}" /></div>
       <div class="field"><label>Vehicle / Info (Optional)</label><input class="input" id="dspVehicle" placeholder="Vehicle number or note" /></div>
       <div class="field"><label>Status</label><select class="select" id="dspStatus"><option value="Dispatched">Dispatched</option><option value="Delivered">Delivered</option></select></div>
     </div>
     <div class="table-scroll" style="max-height:36vh;border:1px solid var(--border);border-radius:10px;">
       <table><thead><tr><th>Item (Dept / Pack)</th><th class="num">Left</th><th class="num">Packed</th><th class="num">Free</th><th style="width:105px;">Send Qty</th></tr></thead><tbody id="dspLinesTbody"></tbody></table>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-emerald" onclick="submitCreateDispatch()">Confirm Dispatch</button>`,
    true
  );
  initCombo("dspPartyCombo", parties.map((p) => ({ value: String(p.party_id), label: `${p.party_code} (Packed: ${p.total_assigned})` })), chosenParty ? String(chosenParty) : "", (v) => renderDispatchPartyLines(v));
  if (chosenParty) renderDispatchPartyLines(chosenParty);
}
function renderDispatchPartyLines(partyId) {
  const lines = (window._modalOrdersCache || []).filter((o) => String(o.party_id) === String(partyId) && o.ordered_qty - o.dispatched_qty > 0);
  const tbody = document.getElementById("dspLinesTbody");
  if (!tbody) return;
  tbody.innerHTML = lines.length
    ? lines.map((o) => {
        const rem = o.ordered_qty - o.dispatched_qty;
        return `<tr><td><b>${esc(o.item_name)}</b> <small>(${esc(o.dept)}, P:${o.packing})</small></td><td class="num">${rem}</td><td class="num" style="color:#2546c7">${o.assigned_qty}</td><td class="num" style="color:#059669">${o.available_stock}</td><td><input type="number" class="input dsp-line-qty" data-order="${o.id}" min="0" max="${rem}" value="${o.assigned_qty}" style="width:90px;" /></td></tr>`;
      }).join("")
    : `<tr><td colspan="5" style="text-align:center;color:#64748b;">No items remaining for this party.</td></tr>`;
}
async function submitCreateDispatch() {
  const items = [];
  document.querySelectorAll(".dsp-line-qty").forEach((inp) => { const q = Number(inp.value || 0); if (q > 0) items.push({ order_id: Number(inp.dataset.order), qty: q }); });
  if (!items.length) return toast("Enter quantity to send for at least one item.", true);
  try {
    const res = await api("/api/dispatches", {
      method: "POST",
      body: JSON.stringify({
        party_id: Number(document.getElementById("dspPartyCombo").value),
        dispatch_date: document.getElementById("dspDate").value,
        vehicle_no: document.getElementById("dspVehicle").value,
        status: document.getElementById("dspStatus").value,
        remarks: "",
        items,
      }),
    });
    toast(`Dispatched (${res.challan_no})!`); closeModal(); state.dispatchSubTab = "history"; renderPage();
  } catch (e) { toast(e.message, true); }
}

function openEditDispatchModal(id) {
  const d = state.cache.dispatches.find((x) => x.id === id);
  if (!d) return;
  openModal(
    `Edit Dispatch — ${d.challan_no}`,
    `<div class="form-grid">
       <div class="field"><label>Date</label><input type="date" class="input" id="edDspDate" value="${esc(d.dispatch_date)}" /></div>
       <div class="field"><label>Status</label><select class="select" id="edDspStatus"><option value="Dispatched" ${d.status === "Dispatched" ? "selected" : ""}>Dispatched</option><option value="Delivered" ${d.status === "Delivered" ? "selected" : ""}>Delivered</option></select></div>
       <div class="field full"><label>Vehicle / Note</label><input class="input" id="edDspVeh" value="${esc(d.vehicle_no)}" /></div>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="submitEditDispatch(${d.id})">Save</button>`
  );
}
async function submitEditDispatch(id) {
  try {
    await api(`/api/dispatches/${id}`, { method: "PUT", body: JSON.stringify({ dispatch_date: document.getElementById("edDspDate").value, status: document.getElementById("edDspStatus").value, vehicle_no: document.getElementById("edDspVeh").value }) });
    toast("Dispatch updated."); closeModal(); renderPage();
  } catch (e) { toast(e.message, true); }
}
async function deleteDispatch(id) {
  if (!confirm("Delete this dispatch and restore boxes back to stock?")) return;
  try { await api(`/api/dispatches/${id}?restore_stock=true`, { method: "DELETE" }); toast("Deleted & stock restored."); renderPage(); } catch (e) { toast(e.message, true); }
}
async function bulkDeleteDispatches() {
  if (!confirm(`Delete ${state.selectedIds.size} selected dispatch(es) and restore stock?`)) return;
  try { await api("/api/dispatches/bulk-delete?restore_stock=true", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) }); toast("Deleted & stock restored."); clearSelection(); renderPage(); } catch (e) { toast(e.message, true); }
}

async function openPartyModal(partyId) {
  if (!state.cache.parties.length) state.cache.parties = (await api("/api/parties")).parties;
  const p = partyId ? state.cache.parties.find((x) => x.party_id === partyId) : null;
  const masked = state.settings.privacy_mask_enabled;
  openModal(
    p ? `Edit Party — ${p.party_code}` : "Add Party Code",
    `<div class="form-grid">
       <div class="field"><label>Party Code (Shown to Staff)</label><input class="input" id="ptyCode" value="${esc(p ? p.party_code : "")}" placeholder="e.g. VEF" /></div>
       <div class="field"><label>Real Name ${masked ? "(Hidden)" : "(Owner View)"}</label><input class="input" id="ptyReal" value="${esc(p && !masked ? p.actual_name : "")}" placeholder="${masked ? "Turn off Hide Real Names to edit" : "Customer real name"}" /></div>
       <div class="field"><label>Contact</label><input class="input" id="ptyContact" value="${esc(p ? p.contact : "")}" /></div>
       <div class="field"><label>City</label><input class="input" id="ptyCity" value="${esc(p ? p.city : "")}" /></div>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="submitParty(${partyId || "null"})">Save</button>`
  );
}
async function submitParty(partyId) {
  const body = { party_code: document.getElementById("ptyCode").value, actual_name: document.getElementById("ptyReal").value, contact: document.getElementById("ptyContact").value, city: document.getElementById("ptyCity").value, notes: "" };
  try {
    if (partyId) await api(`/api/parties/${partyId}`, { method: "PUT", body: JSON.stringify(body) });
    else await api("/api/parties", { method: "POST", body: JSON.stringify(body) });
    toast("Party saved."); closeModal(); renderPage();
  } catch (e) { toast(e.message, true); }
}
async function deleteParty(partyId) {
  if (!confirm("Delete this party and its un-dispatched orders?")) return;
  try { await api(`/api/parties/${partyId}`, { method: "DELETE" }); toast("Party deleted."); renderPage(); } catch (e) { toast(e.message, true); }
}
async function bulkDeleteParties() {
  if (!confirm(`Delete ${state.selectedIds.size} selected party(ies)?`)) return;
  try { await api("/api/parties/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) }); toast("Deleted."); clearSelection(); renderPage(); } catch (e) { toast(e.message, true); }
}

function openDeptModal(deptId) {
  const d = deptId ? state.cache.depts.find((x) => x.id === deptId) : null;
  openModal(
    d ? `Edit Dept — ${d.dept_code}` : "Add Department",
    `<div class="form-grid">
       <div class="field"><label>Dept Code</label><input class="input" id="deptCode" value="${esc(d ? d.dept_code : "")}" /></div>
       <div class="field"><label>Department Name</label><input class="input" id="deptName" value="${esc(d ? d.dept_name : "")}" /></div>
       <div class="field"><label>Head</label><input class="input" id="deptHead" value="${esc(d ? d.head_name : "")}" /></div>
       <div class="field"><label>Description</label><input class="input" id="deptDesc" value="${esc(d ? d.description : "")}" /></div>
     </div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="submitDept(${deptId || "null"})">Save</button>`
  );
}
async function submitDept(deptId) {
  const body = { dept_code: document.getElementById("deptCode").value, dept_name: document.getElementById("deptName").value, head_name: document.getElementById("deptHead").value, description: document.getElementById("deptDesc").value };
  try {
    if (deptId) await api(`/api/departments/${deptId}`, { method: "PUT", body: JSON.stringify(body) });
    else await api("/api/departments", { method: "POST", body: JSON.stringify(body) });
    toast("Department saved."); closeModal(); renderPage();
  } catch (e) { toast(e.message, true); }
}
async function deleteDept(deptId) {
  if (!confirm("Delete this department?")) return;
  try { await api(`/api/departments/${deptId}`, { method: "DELETE" }); toast("Department deleted."); renderPage(); } catch (e) { toast(e.message, true); }
}
async function bulkDeleteDepts() {
  if (!confirm(`Delete ${state.selectedIds.size} selected department(s)?`)) return;
  try { await api("/api/departments/bulk-delete", { method: "POST", body: JSON.stringify({ ids: Array.from(state.selectedIds) }) }); toast("Deleted."); clearSelection(); renderPage(); } catch (e) { toast(e.message, true); }
}

async function createManualBackup() {
  try { const res = await api("/api/backups/create?label=manual", { method: "POST" }); toast(`Backup saved: ${res.backup.filename}`); renderUpdates(); } catch (e) { toast(e.message, true); }
}
async function cleanAllDataStart() {
  if (!confirm("Clear ALL orders, stock, dispatches, and parties? An automatic backup will be created first.")) return;
  try { const res = await api("/api/system/clean-all-data", { method: "POST" }); toast(res.message); renderUpdates(); } catch (e) { toast(e.message, true); }
}
async function restoreBackup(filename) {
  if (!confirm(`Restore database from '${filename}'?`)) return;
  try { const res = await api(`/api/backups/restore/${encodeURIComponent(filename)}`, { method: "POST" }); toast(res.message); renderUpdates(); } catch (e) { toast(e.message, true); }
}
async function deleteBackupFile(filename) {
  if (!confirm(`Delete backup '${filename}'?`)) return;
  try { await api(`/api/backups/${encodeURIComponent(filename)}`, { method: "DELETE" }); toast("Backup deleted."); renderUpdates(); } catch (e) { toast(e.message, true); }
}
async function bulkDeleteBackups() {
  const names = Array.from(state.selectedIds).map((idx) => (window._backupNamesByIdx || [])[idx - 1]).filter(Boolean);
  if (!names.length || !confirm(`Delete ${names.length} selected backup(s)?`)) return;
  try { await api("/api/backups/bulk-delete", { method: "POST", body: JSON.stringify({ filenames: names }) }); toast("Backups deleted."); clearSelection(); renderUpdates(); } catch (e) { toast(e.message, true); }
}

function openImportOpeningExcelModal() {
  openModal(
    "Import Opening Stock from Excel (.xlsx)",
    `<p style="font-size:13px;color:var(--text-muted);">
       Upload an Excel sheet with columns <b>ITEM NAME</b>, <b>DEPT</b>, <b>PACKING</b>, and <b>OPENING STOCK</b>. New items are auto-created and existing items are updated safely.
     </p>
     <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;" class="inner-box">
       <span style="font-size:12.5px;color:#334155;">Need a ready-to-fill Excel format of your items?</span>
       <a href="/api/inventory/opening-template" class="btn btn-soft btn-xs" download="SmartOrderPro_Opening_Stock_Template.xlsx">&#128196; Download Excel Template</a>
     </div>
     <div class="form-grid">
       <div class="field"><label>Stock Date</label><input type="date" class="input" id="impStockDate" value="${state.today}" /></div>
       <div class="field"><label>Update Mode</label><select class="select" id="impStockMode"><option value="add">Add Today's Stock (+)</option><option value="set">Set Total In Godown (=)</option></select></div>
     </div>
     <div class="field"><label>Choose Opening Stock Excel (.xlsx)</label><input type="file" class="input" id="impStockExcelFile" accept=".xlsx,.xlsm" /></div>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-emerald" onclick="submitImportOpeningExcel()">Upload &amp; Update Stock</button>`
  );
}
async function submitImportOpeningExcel() {
  const f = document.getElementById("impStockExcelFile");
  if (!f.files.length) return toast("Select an .xlsx Opening Stock file first.", true);
  const fd = new FormData();
  fd.append("file", f.files[0]);
  fd.append("log_date", document.getElementById("impStockDate").value);
  fd.append("mode", document.getElementById("impStockMode").value);
  try {
    const res = await api("/api/inventory/import-opening-excel", { method: "POST", body: fd });
    const st = res.stats;
    toast(`Updated ${st.updated} item(s) (+${fmtNum(st.total_qty_entered)} boxes)!`);
    closeModal();
    await bootstrap();
    renderPage();
  } catch (e) { toast(e.message, true); }
}

function openImportExcelModal() {
  openModal(
    "Import Matrix Order Sheet (.xlsx)",
    `<p style="font-size:13px;color:var(--text-muted);">Upload your Order Sheet Excel (ITEM NAME, DEPT, PACKING, and Party columns). It automatically imports all items, party codes, and quantities.</p>
     <div class="field"><label>Choose Excel File (.xlsx)</label><input type="file" class="input" id="impExcelFile" accept=".xlsx,.xlsm" /></div>
     <label style="display:flex;align-items:center;gap:8px;font-size:13px;cursor:pointer;"><input type="checkbox" id="impReplace" /><span>Replace existing orders (uncheck to add to existing)</span></label>`,
    `<button class="btn btn-soft" onclick="closeModal()">Cancel</button><button class="btn btn-primary" onclick="submitImportExcel()">Upload &amp; Import</button>`
  );
}
async function submitImportExcel() {
  const f = document.getElementById("impExcelFile");
  if (!f.files.length) return toast("Select an .xlsx file first.", true);
  const fd = new FormData();
  fd.append("file", f.files[0]);
  fd.append("replace_existing", document.getElementById("impReplace").checked ? "true" : "false");
  try {
    const res = await api("/api/orders/import-excel", { method: "POST", body: fd });
    toast(`Imported ${res.stats.orders_created} orders (${fmtNum(res.stats.total_boxes_imported)} boxes)!`);
    closeModal();
    await bootstrap();
    renderPage();
  } catch (e) { toast(e.message, true); }
}

// Init
(async () => {
  const ok = await bootstrap();
  if (ok) {
    if (window.location.pathname === "/updates") navigate("updates");
    else await renderPage();
  }
})();
