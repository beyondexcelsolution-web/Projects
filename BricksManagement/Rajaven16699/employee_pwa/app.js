/* ============================================================================
   RS Construction — Employee Mobile & Laptop PWA
   - Works via Firebase RTDB Zero-Storage Relay (Firebase Hosting URL)
     OR directly on Same-WiFi LAN (/employee-app).
   - Strictly restricts tabs, views & actions to Admin-assigned User Pages.
   ============================================================================ */

const LS_RTDB = "rs_pwa_rtdb_url_v1";
const LS_QUEUE = "rs_pwa_offline_queue_v1";
const SS_SESSION = "rs_pwa_session_v1";

const MODULE_META = {
  dashboard: { label: "📊 Dashboard", title: "RS Construction" },
  plant: { label: "🧱 1. ईंट प्लान्ट (VR)", title: "VR Construction" },
  labour: { label: "👷 2. लेबर A/P", title: "RS Construction" },
  daily_expense: { label: "💸 3. खर्चा (JCB)", title: "RS Construction" },
  transport: { label: "🚛 4. गाडी हिसाब", title: "RS Construction" },
};

let appSession = null;
let currentBundle = null;
let activeTab = "";
let deferredPrompt = null;

function todayISO() {
  const d = new Date();
  const off = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - off).toISOString().slice(0, 10);
}

function genId(prefix) {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

function esc(str) {
  return String(str ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function fmtNum(n) {
  const v = Number(n || 0);
  if (Number.isInteger(v)) return v.toLocaleString("en-IN");
  return v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function showToast(msg) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2600);
}

function isLocalFlaskHost() {
  return window.location.pathname.startsWith("/employee-app");
}

function extractRtdbFromUrl() {
  const sources = [window.location.hash, window.location.search];
  for (const s of sources) {
    if (!s) continue;
    const m = s.match(/rtdb=([^&]+)/i);
    if (m && m[1]) {
      const decoded = decodeURIComponent(m[1]).trim().replace(/\/+$/, "");
      if (decoded.startsWith("http")) {
        localStorage.setItem(LS_RTDB, decoded);
        return decoded;
      }
    }
  }
  return "";
}

function getRtdbUrl() {
  const fromUrl = extractRtdbFromUrl();
  if (fromUrl) return fromUrl;
  const saved = (localStorage.getItem(LS_RTDB) || "").trim().replace(/\/+$/, "");
  if (saved) return saved;
  const cfg = window.RS_FIREBASE_CONFIG || {};
  const cfgUrl = (cfg.rtdbUrl || "").trim().replace(/\/+$/, "");
  if (cfgUrl) return cfgUrl;
  if (cfg.projectId && cfg.projectId.trim()) {
    return `https://${cfg.projectId.trim()}-default-rtdb.asia-southeast1.firebasedatabase.app`;
  }
  return "";
}

function toggleRtdbConfig() {
  const box = document.getElementById("rtdbConfigBox");
  box.classList.toggle("hidden");
  document.getElementById("rtdbUrlInput").value = getRtdbUrl();
}

function saveRtdbFromInput() {
  const val = (document.getElementById("rtdbUrlInput").value || "").trim().replace(/\/+$/, "");
  if (val && !val.startsWith("http")) {
    showToast("Valid https:// Firebase RTDB URL daalein.");
    return;
  }
  localStorage.setItem(LS_RTDB, val);
  document.getElementById("rtdbConfigBox").classList.add("hidden");
  updateConnectionBanner();
  showToast("Firebase link saved!");
}

function updateConnectionBanner() {
  const b = document.getElementById("connBanner");
  if (!b) return;
  if (isLocalFlaskHost()) {
    b.textContent = "✓ Connected directly to RS Construction Local Server";
    b.classList.remove("hidden");
    return;
  }
  const rtdb = getRtdbUrl();
  if (rtdb) {
    b.textContent = "✓ Firebase Relay Ready — Admin PC se live connect karega";
    b.classList.remove("hidden");
  } else {
    b.textContent = "⚠ Firebase RTDB URL set nahi hai. Admin ke share kiye gaye full link se kholen ya ⚙ Firebase Connection me URL dalein.";
    b.classList.remove("hidden");
  }
}

async function rtdbFetch(path, method = "GET", body = null) {
  const base = getRtdbUrl();
  if (!base) throw new Error("Firebase RTDB URL configured nahi hai.");
  const url = `${base}/rs_relay/${path.replace(/^\/+/, "")}.json`;
  const opts = { method, headers: { Accept: "application/json" } };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`Firebase HTTP ${res.status}`);
  const txt = await res.text();
  return txt ? JSON.parse(txt) : null;
}

async function rpcCall(payload, timeoutMs = 13000) {
  if (isLocalFlaskHost()) {
    const res = await fetch("/api/pwa/rpc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return await res.json();
  }

  const reqId = genId("rpc");
  await rtdbFetch(`rpc_req/${reqId}`, "PUT", { ...payload, _ts: Math.floor(Date.now() / 1000) });

  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    await new Promise((r) => setTimeout(r, 750));
    const resp = await rtdbFetch(`rpc_res/${reqId}`, "GET");
    if (resp && typeof resp === "object") {
      rtdbFetch(`rpc_res/${reqId}`, "DELETE").catch(() => {});
      return resp;
    }
  }
  rtdbFetch(`rpc_req/${reqId}`, "DELETE").catch(() => {});
  throw new Error("PC_OFFLINE");
}

function getLocalQueue() {
  try {
    return JSON.parse(localStorage.getItem(LS_QUEUE) || "[]");
  } catch {
    return [];
  }
}

function saveLocalQueue(arr) {
  localStorage.setItem(LS_QUEUE, JSON.stringify(arr));
  renderQueueBadge();
}

function renderQueueBadge() {
  const q = getLocalQueue();
  const btn = document.getElementById("queueFlushBtn");
  const cnt = document.getElementById("queueCount");
  if (!btn || !cnt) return;
  cnt.textContent = String(q.length);
  btn.classList.toggle("hidden", q.length === 0);
}

async function mutateOrQueue(action, payload) {
  const body = {
    action,
    user_id: appSession.id,
    token: appSession.token,
    date: (document.getElementById("labDate") && document.getElementById("labDate").value) || todayISO(),
    ...payload,
  };
  try {
    const resp = await rpcCall(body, 11000);
    if (!resp.ok) {
      if (resp.auth_error) {
        logoutUser();
        showToast(resp.error);
        return false;
      }
      showToast(resp.error || "Failed");
      return false;
    }
    applyBundle(resp);
    setSyncBadge(true);
    showToast(resp.message || "Saved!");
    return true;
  } catch (err) {
    // Queue safely into Firebase RTDB queue (if reachable) or local browser queue
    const txId = genId("tx");
    const queued = { ...body, _ts: Math.floor(Date.now() / 1000) };
    if (!isLocalFlaskHost() && getRtdbUrl()) {
      try {
        await rtdbFetch(`queue/${txId}`, "PUT", queued);
        setSyncBadge(false, "Saved to Relay Queue (PC OFF)");
        showToast("Admin PC abhi band hai — Entry Firebase Queue me safe hai! PC on hote hi sync hogi.");
        return true;
      } catch {
        // Fallback to localStorage offline queue
      }
    }
    const q = getLocalQueue();
    q.push(queued);
    saveLocalQueue(q);
    setSyncBadge(false, "Offline Queue");
    showToast("Offline saved! Internet / PC aane par Sync button dabayen.");
    return true;
  }
}

async function flushOfflineQueue() {
  const q = getLocalQueue();
  if (!q.length) return;
  const remaining = [];
  for (const item of q) {
    try {
      const resp = await rpcCall(item, 9000);
      if (resp && resp.ok) {
        applyBundle(resp);
      } else {
        remaining.push(item);
      }
    } catch {
      remaining.push(item);
    }
  }
  saveLocalQueue(remaining);
  if (!remaining.length) {
    setSyncBadge(true);
    showToast("All offline entries synced!");
  } else {
    showToast(`${remaining.length} entries still pending.`);
  }
}

function setSyncBadge(online, customText = "") {
  const el = document.getElementById("syncStatusBadge");
  if (!el) return;
  if (online) {
    el.className = "badge b-green";
    el.textContent = "PC Online ✓";
  } else {
    el.className = "badge b-amber";
    el.textContent = customText || "PC Offline (Queue)";
  }
}

// ---------------------------------------------------------------------------
// AUTH & SESSION
// ---------------------------------------------------------------------------
document.getElementById("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const username = document.getElementById("loginUser").value.trim();
  const password = document.getElementById("loginPass").value;
  const errBox = document.getElementById("loginError");
  const btn = document.getElementById("loginBtn");
  errBox.classList.add("hidden");
  btn.disabled = true;
  btn.textContent = "Connecting to RS Construction...";

  try {
    const resp = await rpcCall({ action: "login", username, password, date: todayISO() }, 14000);
    if (!resp || !resp.ok) {
      throw new Error((resp && resp.error) || "Login failed.");
    }
    appSession = resp.user;
    sessionStorage.setItem(SS_SESSION, JSON.stringify(appSession));
    showAppShell(resp);
  } catch (err) {
    errBox.textContent =
      err.message === "PC_OFFLINE"
        ? "Admin ka Laptop/Desktop software abhi chalu nahi hai ya Internet band hai. PC par RS Construction open hone par dobara Login karein."
        : err.message;
    errBox.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "🔐 Login";
  }
});

function logoutUser() {
  appSession = null;
  currentBundle = null;
  sessionStorage.removeItem(SS_SESSION);
  document.getElementById("appView").classList.add("hidden");
  document.getElementById("loginView").classList.remove("hidden");
  document.getElementById("loginPass").value = "";
}

async function refreshData() {
  if (!appSession) return;
  const labDate = (document.getElementById("labDate") && document.getElementById("labDate").value) || todayISO();
  try {
    const resp = await rpcCall({
      action: "refresh",
      user_id: appSession.id,
      token: appSession.token,
      date: labDate,
    });
    if (!resp || !resp.ok) {
      if (resp && resp.auth_error) {
        logoutUser();
        showToast(resp.error);
      }
      return;
    }
    appSession.allowed_pages = resp.user.allowed_pages;
    sessionStorage.setItem(SS_SESSION, JSON.stringify(appSession));
    applyBundle(resp);
    setSyncBadge(true);
    flushOfflineQueue();
  } catch {
    setSyncBadge(false);
  }
}

function showAppShell(bundle) {
  document.getElementById("loginView").classList.add("hidden");
  document.getElementById("appView").classList.remove("hidden");
  setDefaultDates();
  applyBundle(bundle);
  setSyncBadge(true);
  renderQueueBadge();
}

function setDefaultDates() {
  const t = todayISO();
  ["pDate", "labDate", "eDate", "tDate"].forEach((id) => {
    const el = document.getElementById(id);
    if (el && !el.value) el.value = t;
  });
}

function applyBundle(bundle) {
  currentBundle = bundle;
  const allowed = (bundle.user && bundle.user.allowed_pages) || [];
  document.getElementById("topUserInfo").textContent = `${bundle.user.full_name} (@${bundle.user.username})`;

  // Render strictly permitted tabs only
  const tabBar = document.getElementById("tabBar");
  tabBar.innerHTML = "";
  allowed.forEach((mod) => {
    const meta = MODULE_META[mod];
    if (!meta) return;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "tab-btn";
    b.dataset.mod = mod;
    b.textContent = meta.label;
    b.onclick = () => switchTab(mod);
    tabBar.appendChild(b);
  });

  if (!allowed.length) {
    document.querySelectorAll(".pane").forEach((p) => p.classList.add("hidden"));
    showToast("Admin ne aapko koi page access assign nahi kiya hai.");
    return;
  }

  if (!activeTab || !allowed.includes(activeTab)) {
    activeTab = allowed[0];
  }
  switchTab(activeTab);

  renderDashboard();
  renderPlant();
  renderLabour();
  renderExpenses();
  renderTransport();
}

function switchTab(mod) {
  activeTab = mod;
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mod === mod);
  });
  document.querySelectorAll(".pane").forEach((p) => p.classList.add("hidden"));
  const pane = document.getElementById(`pane-${mod}`);
  if (pane) pane.classList.remove("hidden");

  // Exact branding rule: VR Construction on Plant page, RS Construction everywhere else
  const topTitle = document.getElementById("topBrandTitle");
  const biz = (currentBundle && currentBundle.biz) || {};
  topTitle.textContent = mod === "plant" ? (biz.plant_business_name || "VR Construction") : (biz.business_name || "RS Construction");
}

// ---------------------------------------------------------------------------
// MODULE RENDERERS
// ---------------------------------------------------------------------------
function renderDashboard() {
  const d = currentBundle && currentBundle.modules && currentBundle.modules.dashboard;
  if (!d) return;
  document.getElementById("dashKpis").innerHTML = `
    <div class="kpi"><div class="lbl">शेष ईंट स्टॉक (Stock)</div><div class="val">${fmtNum(d.remaining_stock)}</div></div>
    <div class="kpi green"><div class="lbl">ईंट बिक्री (Total ₹)</div><div class="val">₹${fmtNum(d.plant_sale_total)}</div></div>
    <div class="kpi blue"><div class="lbl">आज हाजरी (Labour)</div><div class="val">${d.present_today} / ${d.active_labours}</div></div>
    <div class="kpi"><div class="lbl">आज का खर्चा</div><div class="val">₹${fmtNum(d.daily_expense_today)}</div></div>
    <div class="kpi green"><div class="lbl">गाडी बचत (Net)</div><div class="val">₹${fmtNum(d.transport_saving)}</div></div>
  `;
  const allowed = (currentBundle.user && currentBundle.user.allowed_pages) || [];
  document.getElementById("dashAccessInfo").innerHTML = allowed
    .map((m) => `<span class="badge b-blue" style="margin:2px;">${esc((MODULE_META[m] && MODULE_META[m].label) || m)}</span>`)
    .join("");
}

// ---- PLANT (VR Construction) ----
function renderPlant() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.plant;
  if (!m) return;
  document.getElementById("plantKpis").innerHTML = `
    <div class="kpi"><div class="lbl">VR Construction — शेष स्टाक</div><div class="val">${fmtNum(m.remaining_stock)}</div></div>
    <div class="kpi green"><div class="lbl">कुल ईंट पथा</div><div class="val">${fmtNum(m.bricks_made_total)}</div></div>
    <div class="kpi blue"><div class="lbl">कुल ईंट बिका</div><div class="val">${fmtNum(m.bricks_sold_total)}</div></div>
  `;
  const tb = document.getElementById("plantTbody");
  tb.innerHTML = (m.entries || [])
    .map(
      (r) => `<tr>
      <td>${esc(r.entry_date)}</td>
      <td>${fmtNum(r.bricks_made)}</td>
      <td>${fmtNum(r.bricks_sold)}</td>
      <td>₹${fmtNum(r.sale_amount)}</td>
      <td>₹${fmtNum(r.rakhad_cost)}</td>
      <td>${fmtNum(r.cement_bags)}</td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" onclick='editPlant(${JSON.stringify(r)})'>✏</button>
        <button type="button" class="btn btn-red btn-sm" onclick="delPlant(${r.id})">✕</button>
      </td>
    </tr>`
    )
    .join("");
}

function editPlant(r) {
  document.getElementById("pId").value = r.id;
  document.getElementById("pDate").value = r.entry_date;
  document.getElementById("pMade").value = r.bricks_made;
  document.getElementById("pLabour").value = r.labour_charge;
  document.getElementById("pRakhad").value = r.rakhad_cost;
  document.getElementById("pSold").value = r.bricks_sold;
  document.getElementById("pSaleAmt").value = r.sale_amount;
  document.getElementById("pBags").value = r.cement_bags;
  document.getElementById("pCementCost").value = r.cement_cost;
  document.getElementById("pOther").value = r.other_expense;
  document.getElementById("pNotes").value = r.notes || "";
  document.getElementById("plantFormTitle").textContent = "✏ Edit Plant Entry (VR Construction)";
  document.getElementById("plantCancelEdit").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetPlantForm() {
  document.getElementById("plantForm").reset();
  document.getElementById("pId").value = "";
  document.getElementById("pDate").value = todayISO();
  document.getElementById("plantFormTitle").textContent = "+ ईंट प्लान्ट एंट्री (VR Construction)";
  document.getElementById("plantCancelEdit").classList.add("hidden");
}

document.getElementById("plantForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("pId").value;
  const payload = {
    id: id ? Number(id) : undefined,
    entry_date: document.getElementById("pDate").value,
    bricks_made: document.getElementById("pMade").value || 0,
    labour_charge: document.getElementById("pLabour").value || 0,
    rakhad_cost: document.getElementById("pRakhad").value || 0,
    bricks_sold: document.getElementById("pSold").value || 0,
    sale_amount: document.getElementById("pSaleAmt").value || 0,
    cement_bags: document.getElementById("pBags").value || 0,
    cement_cost: document.getElementById("pCementCost").value || 0,
    other_expense: document.getElementById("pOther").value || 0,
    notes: document.getElementById("pNotes").value,
  };
  const ok = await mutateOrQueue(id ? "plant_edit" : "plant_add", payload);
  if (ok) resetPlantForm();
});

async function delPlant(id) {
  if (!confirm("Delete this Plant entry?")) return;
  await mutateOrQueue("plant_delete", { id });
}

// ---- LABOUR ----
function toggleAddLabour() {
  document.getElementById("lmId").value = "";
  document.getElementById("labourMasterForm").reset();
  document.getElementById("lmPost").value = "Labour";
  document.getElementById("lmRate").value = "400";
  document.getElementById("addLabourBox").classList.toggle("hidden");
}

document.getElementById("labourMasterForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("lmId").value;
  const payload = {
    id: id ? Number(id) : undefined,
    name: document.getElementById("lmName").value.trim(),
    post: document.getElementById("lmPost").value.trim() || "Labour",
    phone: document.getElementById("lmPhone").value.trim(),
    daily_rate: document.getElementById("lmRate").value || 0,
  };
  const ok = await mutateOrQueue(id ? "labour_edit" : "labour_add", payload);
  if (ok) document.getElementById("addLabourBox").classList.add("hidden");
});

function editLabourMaster(l) {
  document.getElementById("addLabourBox").classList.remove("hidden");
  document.getElementById("lmId").value = l.id;
  document.getElementById("lmName").value = l.name;
  document.getElementById("lmPost").value = l.post || "Labour";
  document.getElementById("lmPhone").value = l.phone || "";
  document.getElementById("lmRate").value = l.daily_rate;
}

function renderLabour() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.labour;
  if (!m) return;
  const q = (document.getElementById("labSearch").value || "").toLowerCase().trim();
  const list = (m.labours || []).filter((l) => !q || (l.name + " " + l.post).toLowerCase().includes(q));
  const box = document.getElementById("labourList");
  box.innerHTML = list
    .map((l) => {
      const st = l.att_status || "";
      return `
      <div class="att-row">
        <div class="att-top">
          <div>
            <strong>${esc(l.name)}</strong>
            <span class="badge b-blue">${esc(l.post)}</span>
            <div style="font-size:11.5px; color:var(--muted);">वेतन: ₹${fmtNum(l.daily_rate)}/दिन &nbsp;|&nbsp; Earned: ₹${fmtNum(l.wage_earned)}</div>
          </div>
          <button type="button" class="btn btn-outline btn-sm" onclick='editLabourMaster(${JSON.stringify(l)})'>✏ Edit</button>
        </div>
        <div class="att-ctrl">
          <button type="button" class="ap-btn ${st === "P" ? "active-P" : ""}" onclick="markAtt(${l.id}, 'P', ${l.daily_rate})">P</button>
          <button type="button" class="ap-btn ${st === "H" ? "active-H" : ""}" onclick="markAtt(${l.id}, 'H', ${l.daily_rate})">H</button>
          <button type="button" class="ap-btn ${st === "A" ? "active-A" : ""}" onclick="markAtt(${l.id}, 'A', ${l.daily_rate})">A</button>
          <input type="number" step="any" min="0" id="adv-${l.id}" value="${Number(l.advance_paid || 0)}" class="fc" style="width:95px;" placeholder="Advance ₹">
          <input type="text" id="note-${l.id}" value="${esc(l.att_notes || "")}" class="fc" style="flex:1; min-width:110px;" placeholder="Note">
          <button type="button" class="btn btn-green btn-sm" onclick="markAtt(${l.id}, '${st || "P"}', ${l.daily_rate})">Save</button>
        </div>
      </div>`;
    })
    .join("");
}

async function markAtt(labourId, status, dailyRate) {
  const attDate = document.getElementById("labDate").value || todayISO();
  const adv = (document.getElementById(`adv-${labourId}`) || {}).value || 0;
  const notes = (document.getElementById(`note-${labourId}`) || {}).value || "";
  await mutateOrQueue("labour_att", {
    labour_id: labourId,
    att_date: attDate,
    status,
    daily_rate: dailyRate,
    advance_paid: adv,
    notes,
  });
}

// ---- DAILY EXPENSE (JCB, Diesel, etc.) ----
function setExpPreset(txt) {
  document.getElementById("eDetail").value = txt;
}

function renderExpenses() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.daily_expense;
  if (!m) return;
  document.getElementById("expKpis").innerHTML = `
    <div class="kpi"><div class="lbl">Recent Total खर्चा</div><div class="val">₹${fmtNum(m.recent_total)}</div></div>
    <div class="kpi blue"><div class="lbl">JCB खर्चा (Recent)</div><div class="val">₹${fmtNum(m.recent_jcb_total)}</div></div>
  `;
  document.getElementById("expTbody").innerHTML = (m.entries || [])
    .map(
      (r) => `<tr>
      <td>${esc(r.exp_date)}</td>
      <td>${esc(r.item_detail)}</td>
      <td>₹${fmtNum(r.amount)}</td>
      <td>${esc(r.payment_mode)}</td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" onclick='editExp(${JSON.stringify(r)})'>✏</button>
        <button type="button" class="btn btn-red btn-sm" onclick="delExp(${r.id})">✕</button>
      </td>
    </tr>`
    )
    .join("");
}

function editExp(r) {
  document.getElementById("eId").value = r.id;
  document.getElementById("eDate").value = r.exp_date;
  document.getElementById("eDetail").value = r.item_detail;
  document.getElementById("eAmt").value = r.amount;
  document.getElementById("eMode").value = r.payment_mode || "Cash";
  document.getElementById("eNotes").value = r.notes || "";
  document.getElementById("expFormTitle").textContent = "✏ Edit Daily Expense";
  document.getElementById("expCancelEdit").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetExpForm() {
  document.getElementById("expForm").reset();
  document.getElementById("eId").value = "";
  document.getElementById("eDate").value = todayISO();
  document.getElementById("expFormTitle").textContent = "+ डेली खर्चा (JCB, डिजल व अन्य)";
  document.getElementById("expCancelEdit").classList.add("hidden");
}

document.getElementById("expForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("eId").value;
  const ok = await mutateOrQueue(id ? "daily_expense_edit" : "daily_expense_add", {
    id: id ? Number(id) : undefined,
    exp_date: document.getElementById("eDate").value,
    item_detail: document.getElementById("eDetail").value.trim(),
    amount: document.getElementById("eAmt").value || 0,
    payment_mode: document.getElementById("eMode").value,
    notes: document.getElementById("eNotes").value,
  });
  if (ok) resetExpForm();
});

async function delExp(id) {
  if (!confirm("Delete this expense?")) return;
  await mutateOrQueue("daily_expense_delete", { id });
}

// ---- TRANSPORT (Pickup, Tractor, JCB) ----
function setTrVehicle(v) {
  document.getElementById("tVehicle").value = v;
}

function calcTrNet() {
  const d = Number(document.getElementById("tDiesel").value || 0);
  const b = Number(document.getElementById("tBhada").value || 0);
  document.getElementById("tNet").value = `₹${fmtNum(b - d)}`;
}

function renderTransport() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.transport;
  if (!m) return;
  document.getElementById("trKpis").innerHTML = `
    <div class="kpi blue"><div class="lbl">कुल भाडा (Bhada)</div><div class="val">₹${fmtNum(m.recent_bhada)}</div></div>
    <div class="kpi"><div class="lbl">डिजल / खर्च</div><div class="val">₹${fmtNum(m.recent_diesel)}</div></div>
    <div class="kpi green"><div class="lbl">शुद्ध बचत (Net)</div><div class="val">₹${fmtNum(m.recent_saving)}</div></div>
  `;
  document.getElementById("trTbody").innerHTML = (m.entries || [])
    .map(
      (r) => `<tr>
      <td>${esc(r.trip_date)}</td>
      <td>${esc(r.vehicle_name)}</td>
      <td>₹${fmtNum(r.bhada_amount)}</td>
      <td>₹${fmtNum(r.diesel_expense)}</td>
      <td><strong>₹${fmtNum(r.net_saving)}</strong></td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" onclick='editTr(${JSON.stringify(r)})'>✏</button>
        <button type="button" class="btn btn-red btn-sm" onclick="delTr(${r.id})">✕</button>
      </td>
    </tr>`
    )
    .join("");
}

function editTr(r) {
  document.getElementById("tId").value = r.id;
  document.getElementById("tDate").value = r.trip_date;
  document.getElementById("tVehicle").value = r.vehicle_name;
  document.getElementById("tNo").value = r.vehicle_no || "";
  document.getElementById("tDiesel").value = r.diesel_expense;
  document.getElementById("tBhada").value = r.bhada_amount;
  document.getElementById("tNotes").value = r.notes || "";
  calcTrNet();
  document.getElementById("trFormTitle").textContent = "✏ Edit Transport Entry";
  document.getElementById("trCancelEdit").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetTrForm() {
  document.getElementById("trForm").reset();
  document.getElementById("tId").value = "";
  document.getElementById("tDate").value = todayISO();
  calcTrNet();
  document.getElementById("trFormTitle").textContent = "+ वाहन एवं गाडी ट्रांसपोर्ट (JCB / Pickup / Tractor)";
  document.getElementById("trCancelEdit").classList.add("hidden");
}

document.getElementById("trForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const id = document.getElementById("tId").value;
  const ok = await mutateOrQueue(id ? "transport_edit" : "transport_add", {
    id: id ? Number(id) : undefined,
    trip_date: document.getElementById("tDate").value,
    vehicle_name: document.getElementById("tVehicle").value.trim(),
    vehicle_no: document.getElementById("tNo").value.trim(),
    diesel_expense: document.getElementById("tDiesel").value || 0,
    bhada_amount: document.getElementById("tBhada").value || 0,
    notes: document.getElementById("tNotes").value,
  });
  if (ok) resetTrForm();
});

async function delTr(id) {
  if (!confirm("Delete this transport entry?")) return;
  await mutateOrQueue("transport_delete", { id });
}

// ---------------------------------------------------------------------------
// PWA INSTALL & BOOTSTRAP
// ---------------------------------------------------------------------------
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredPrompt = e;
  ["installBtnLogin", "installBtnTop"].forEach((id) => {
    const b = document.getElementById(id);
    if (b) {
      b.classList.remove("hidden");
      b.onclick = async () => {
        if (!deferredPrompt) return;
        deferredPrompt.prompt();
        await deferredPrompt.userChoice;
        deferredPrompt = null;
        b.classList.add("hidden");
      };
    }
  });
});

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}

window.addEventListener("DOMContentLoaded", () => {
  extractRtdbFromUrl();
  updateConnectionBanner();
  const saved = sessionStorage.getItem(SS_SESSION);
  if (saved) {
    try {
      appSession = JSON.parse(saved);
      refreshData().then(() => {
        if (currentBundle) showAppShell(currentBundle);
      });
    } catch {
      sessionStorage.removeItem(SS_SESSION);
    }
  }
});
