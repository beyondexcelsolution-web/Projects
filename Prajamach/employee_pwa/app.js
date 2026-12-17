/* ==========================================================================
   Prajamach Global Solution — Field Executive Mobile PWA
   Architecture:
     - Client's Laptop = Main Server (SQLite + Google Drive Backup)
     - Firebase RTDB   = Zero-Storage Temporary Relay / Queue Link ONLY
     - Works seamlessly BOTH when Office Laptop is ON (real-time ~2s sync)
       AND when Office Laptop is OFF (queued safely -> auto-syncs when ON!)
   Features:
     - Silent Live GPS STRICTLY for Sales Employees (zero map shown to staff)
     - Member Office Advance & Available Balance Wallet
     - Spot Sale Bill + Instant WhatsApp / Company SIM SMS Invoice Dispatch
     - Offline Queue + Compressed Receipt Capture
   ========================================================================== */

const STORAGE_SESSION = "prajamach_pwa_session_v3";
const STORAGE_QUEUE = "prajamach_pwa_offline_queue_v3";
const STORAGE_CACHE = "prajamach_pwa_expenses_cache_v3";

let currentSession = null;
let compressedPhotoDataUrl = "";
let deferredInstallPrompt = null;
let liveGps = { lat: null, lng: null, accuracy: 0, label: "" };
let gpsHeartbeatTimer = null;

function getRtdbUrl() {
  const cfg = window.PRAJAMACH_FIREBASE_CONFIG || {};
  const url = (cfg.rtdbUrl || "").trim().replace(/\/+$/, "");
  if (url) return url;
  if (cfg.projectId && cfg.projectId.trim()) {
    return `https://${cfg.projectId.trim()}-default-rtdb.asia-southeast1.firebasedatabase.app`;
  }
  return "";
}

function isLocalFlaskHost() {
  return window.location.pathname.startsWith("/field-app");
}

function useRelayMode() {
  // On GitHub Pages / static mobile hosting, always use Zero-Storage RTDB Relay
  if (!isLocalFlaskHost() && getRtdbUrl()) return true;
  return false;
}

function showToast(msg) {
  const t = document.getElementById("toast");
  if (!t) return;
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2800);
}

function todayISO() {
  const d = new Date();
  const off = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - off).toISOString().slice(0, 10);
}

function nowTimeStr() {
  return new Date().toTimeString().slice(0, 8);
}

function genId(prefix) {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

// ---------------------------------------------------------------------------
// ZERO-STORAGE FIREBASE RTDB RELAY HELPERS (EPHEMERAL LINK ONLY)
// ---------------------------------------------------------------------------
async function rtdbFetch(path, method = "GET", body = null) {
  const base = getRtdbUrl();
  if (!base) throw new Error("Relay link not configured.");
  const url = `${base}/${path.replace(/^\/+/, "")}.json`;
  const opts = { method, headers: { Accept: "application/json" } };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`Relay HTTP ${res.status}`);
  const txt = await res.text();
  return txt ? JSON.parse(txt) : null;
}

async function relayRpcCall(payload, timeoutMs = 14000) {
  const reqId = genId("rpc");
  await rtdbFetch(`relay/rpc_req/${reqId}`, "PUT", { ...payload, _ts: Math.floor(Date.now() / 1000) });

  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    await new Promise((r) => setTimeout(r, 900));
    const resp = await rtdbFetch(`relay/rpc_res/${reqId}`, "GET");
    if (resp && typeof resp === "object") {
      // Immediately clean up temporary response from Firebase!
      rtdbFetch(`relay/rpc_res/${reqId}`, "DELETE").catch(() => {});
      return resp;
    }
  }
  // Clean up unanswered request if laptop is currently OFF
  rtdbFetch(`relay/rpc_req/${reqId}`, "DELETE").catch(() => {});
  throw new Error("OFFICE_OFFLINE");
}

async function relayEnqueue(txType, payload, waitAckMs = 6000) {
  const txId = payload.id || genId("tx");
  const envelope = {
    ...payload,
    id: txId,
    type: txType,
    created_at: new Date().toISOString(),
  };

  // Push to temporary RTDB relay queue
  await rtdbFetch(`relay/queue/${txId}`, "PUT", envelope);

  if (waitAckMs <= 0) {
    return { queued: true, id: txId };
  }

  // Wait briefly to see if Office Laptop is ON and processes it immediately (~2-3s)
  const start = Date.now();
  while (Date.now() - start < waitAckMs) {
    await new Promise((r) => setTimeout(r, 900));
    const ack = await rtdbFetch(`relay/ack/${txId}`, "GET");
    if (ack && typeof ack === "object") {
      // Delete ACK immediately so Firebase stays 100% empty!
      rtdbFetch(`relay/ack/${txId}`, "DELETE").catch(() => {});
      return { synced: true, ...ack };
    }
  }
  // Office Laptop is currently OFF — transaction stays safely in queue until Laptop turns ON!
  return { queued: true, id: txId };
}

function buildLocalSpotInvoice(payload, emp) {
  const prodSel = document.getElementById("sbProd");
  const opt = prodSel && prodSel.options[prodSel.selectedIndex];
  const prodName = opt ? opt.textContent.split(" (")[0] : "Puja Samagri Item";
  const gstRate = opt ? parseFloat(opt.dataset.gst || "0") : 0;
  const qty = Number(payload.items[0]?.quantity || 1);
  const rate = Number(payload.items[0]?.unit_price || 0);
  const base = qty * rate;
  const tax = base * (gstRate / 100);
  const grand = +(base + tax).toFixed(2);
  const paid = payload.paid_amount !== null ? Number(payload.paid_amount) : grand;
  const billNo = `SPOT-${emp.branch_code}-${Date.now().toString().slice(-4)}`;
  const cname = currentSession?.company_name || "Prajamach Global Solution";
  const msg = [
    `*${cname}*`,
    `Branch: ${emp.branch_name}`,
    `Spot Invoice: ${billNo} | Date: ${todayISO()}`,
    `Customer: ${payload.customer_name}`,
    payload.customer_address ? `Address: ${payload.customer_address}` : "",
    `Item: ${prodName} x ${qty} = Rs.${grand.toFixed(2)}`,
    `Paid (${payload.payment_mode}): Rs.${paid.toFixed(2)}`,
    `Sales Exec: ${emp.full_name} (${emp.emp_code})`,
    `Thank you for your business!`,
  ].filter(Boolean).join("\n");
  const digits = String(payload.customer_phone || "").replace(/\D/g, "");
  const phoneIntl = digits.length === 10 ? "91" + digits : digits;
  return {
    bill_no: billNo,
    total_amount: grand,
    whatsapp_status: "Queued (Ready to Send via WhatsApp/SIM)",
    whatsapp_url: `https://wa.me/${phoneIntl}?text=${encodeURIComponent(msg)}`,
    sms_url: `sms:${phoneIntl}?body=${encodeURIComponent(msg)}`,
  };
}

// ---------------------------------------------------------------------------
// LIVE GPS CAPTURE (SILENT FOR SALES EMPLOYEES ONLY)
// ---------------------------------------------------------------------------
async function reverseGeocode(lat, lng) {
  try {
    const res = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lng}`, {
      headers: { Accept: "application/json" },
    });
    if (!res.ok) return "";
    const d = await res.json();
    const a = d.address || {};
    const parts = [a.road || a.neighbourhood || a.suburb, a.city || a.town || a.village || a.state_district, a.state].filter(Boolean);
    return parts.join(", ") || (d.display_name ? d.display_name.split(",").slice(0, 3).join(", ") : "");
  } catch (_) {
    return "";
  }
}

function captureLiveGps(showAlertOnFail = false) {
  return new Promise((resolve, reject) => {
    const statusEl = document.getElementById("gpsLoginStatus");
    const boxEl = document.getElementById("gpsLoginBox");
    if (!("geolocation" in navigator)) {
      reject(new Error("Device location not supported."));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        liveGps.lat = Number(pos.coords.latitude.toFixed(6));
        liveGps.lng = Number(pos.coords.longitude.toFixed(6));
        liveGps.accuracy = Math.round(pos.coords.accuracy || 0);
        const addr = await reverseGeocode(liveGps.lat, liveGps.lng);
        liveGps.label = addr || `GPS: ${liveGps.lat.toFixed(4)}, ${liveGps.lng.toFixed(4)}`;
        // Keep location completely silent on employee screen
        if (boxEl) boxEl.style.display = "none";
        resolve(liveGps);
      },
      (err) => {
        if (boxEl) boxEl.style.display = "flex";
        if (statusEl) statusEl.textContent = "Device Location is OFF. Please turn ON Location to continue.";
        if (showAlertOnFail) alert("Please turn ON Device Location/GPS in your phone settings to continue.");
        reject(err);
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 15000 }
    );
  });
}

async function sendLiveLocationPing(eventType = "LIVE_PING") {
  if (!currentSession || !currentSession.employee || !currentSession.employee.is_sales) return;
  try {
    await captureLiveGps(false);
    if (liveGps.lat === null || liveGps.lng === null) return;
    const emp = currentSession.employee;
    const body = {
      employee_id: emp.id,
      token: emp.token,
      latitude: liveGps.lat,
      longitude: liveGps.lng,
      accuracy: liveGps.accuracy,
      address: liveGps.label,
      event_type: eventType,
    };
    if (useRelayMode()) {
      await relayEnqueue("GPS_PING", body, 0);
    } else {
      await fetch("/api/pwa/ping-location", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    }
  } catch (_) {}
}

function startGpsHeartbeat() {
  if (gpsHeartbeatTimer) clearInterval(gpsHeartbeatTimer);
  if (!currentSession || !currentSession.employee || !currentSession.employee.is_sales) return;
  sendLiveLocationPing("LIVE_PING");
  gpsHeartbeatTimer = setInterval(() => sendLiveLocationPing("LIVE_PING"), 30000);
}

// ---------------------------------------------------------------------------
// PWA SERVICE WORKER & INSTALL PROMPT
// ---------------------------------------------------------------------------
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  });
}

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredInstallPrompt = e;
  document.getElementById("installBanner")?.classList.add("show");
});

document.getElementById("btnInstallApp")?.addEventListener("click", async () => {
  if (!deferredInstallPrompt) return;
  deferredInstallPrompt.prompt();
  await deferredInstallPrompt.userChoice;
  deferredInstallPrompt = null;
  document.getElementById("installBanner")?.classList.remove("show");
});

window.addEventListener("online", () => {
  if (currentSession) flushOfflineQueue();
});

// ---------------------------------------------------------------------------
// AUTHENTICATION (LIVE HANDSHAKE WITH OFFICE LAPTOP SERVER)
// ---------------------------------------------------------------------------
document.getElementById("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("loginBtn");
  const empCode = document.getElementById("loginEmpCode").value.trim().toUpperCase();
  const password = document.getElementById("loginPassword").value;
  btn.disabled = true;
  btn.textContent = "Connecting to Office Server...";

  try {
    if (liveGps.lat === null || liveGps.lng === null) {
      await captureLiveGps(false).catch(() => {});
    }
    const loginPayload = {
      action: "login",
      emp_code: empCode,
      password,
      latitude: liveGps.lat,
      longitude: liveGps.lng,
      accuracy: liveGps.accuracy,
      location_label: liveGps.label,
    };

    let data;
    if (useRelayMode()) {
      data = await relayRpcCall(loginPayload, 14000);
    } else {
      const res = await fetch("/api/pwa/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(loginPayload),
      });
      data = await res.json();
      if (!res.ok) throw new Error(data.error || "Login failed");
    }

    if (!data || !data.ok) throw new Error((data && data.error) || "Login failed");

    currentSession = data;
    localStorage.setItem(STORAGE_SESSION, JSON.stringify(currentSession));
    if (data.expenses) localStorage.setItem(STORAGE_CACHE, JSON.stringify(data.expenses));
    enterApp();
    showToast(`Signed in! Attendance marked at ${data.employee.check_in_time || nowTimeStr()}`);
  } catch (err) {
    if (err.message === "OFFICE_OFFLINE") {
      alert("Office Laptop Server is currently OFF or offline. Please make sure the Office ERP laptop is ON for first-time sign-in.");
    } else {
      alert(err.message || "Could not sign in. Please check Employee ID, password & GPS.");
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Sign In";
  }
});

function enterApp() {
  document.getElementById("loginView").classList.add("hidden");
  document.getElementById("appView").classList.remove("hidden");
  document.getElementById("btnRefresh").style.display = "inline-flex";

  const emp = currentSession.employee;
  document.getElementById("hdrTitle").textContent = emp.full_name;
  document.getElementById("hdrSub").textContent = `${emp.emp_code} • ${emp.branch_code} (${emp.branch_name})`;
  document.getElementById("expDate").value = todayISO();

  populateCategories(currentSession.categories || []);
  populateSpotProducts(currentSession.products || []);
  updateWalletUI(currentSession.wallet || {});
  renderProfile(currentSession);
  renderAdvances(currentSession.advances || []);
  updateOfflineBanner();
  syncAndLoad();
  startGpsHeartbeat();
}

function updateWalletUI(w) {
  document.getElementById("walReceived").innerHTML = `&#8377;${Number(w.received_from_office || 0).toFixed(0)}`;
  document.getElementById("walSpent").innerHTML = `&#8377;${Number(w.total_expenses || 0).toFixed(0)}`;
  const bal = Number(w.balance_available || 0);
  const balEl = document.getElementById("walBalance");
  balEl.innerHTML = `&#8377;${bal.toFixed(0)}`;
  balEl.style.color = bal >= 0 ? "#059669" : "#dc2626";
}

function renderAdvances(advances) {
  const advEl = document.getElementById("advancesList");
  if (!advEl) return;
  advEl.innerHTML = (advances || []).length
    ? advances.map((a) => `<div style="padding:6px 0; border-bottom:1px solid #e2e8f0; display:flex; justify-content:space-between;"><span>${a.advance_date} &middot; ${a.payment_mode}</span><strong style="color:#1d4ed8;">+ &#8377;${Number(a.amount).toFixed(2)}</strong></div>`).join("")
    : "No office advances recorded yet.";
}

function populateCategories(cats) {
  const sel = document.getElementById("expCategory");
  if (!sel || !cats.length) return;
  sel.innerHTML = cats.map((c) => `<option value="${c.id}" data-name="${c.name}">${c.name}</option>`).join("");
}

function populateSpotProducts(prods) {
  const sel = document.getElementById("sbProd");
  if (!sel || !prods.length) return;
  sel.innerHTML = prods
    .map((p) => `<option value="${p.id}" data-rate="${p.sale_price}" data-gst="${p.gst_rate}">${p.name} (&#8377;${p.sale_price}/${p.unit_short} | Stock: ${p.avail_qty ?? 0})</option>`)
    .join("");
  document.getElementById("sbRate").value = prods[0].sale_price;
  recalcSpotTotal();
}

function recalcSpotTotal() {
  const sel = document.getElementById("sbProd");
  const opt = sel && sel.options[sel.selectedIndex];
  if (!opt) return;
  const rateEl = document.getElementById("sbRate");
  if (!rateEl.dataset.userEdited || rateEl.dataset.lastProd !== sel.value) {
    rateEl.value = opt.dataset.rate || 0;
    rateEl.dataset.lastProd = sel.value;
    rateEl.dataset.userEdited = "";
  }
  const qty = parseFloat(document.getElementById("sbQty").value) || 0;
  const rate = parseFloat(rateEl.value) || 0;
  const gst = parseFloat(opt.dataset.gst) || 0;
  const base = qty * rate;
  const grand = base + (base * gst) / 100;
  document.getElementById("sbGrandTotal").innerHTML = `&#8377;${grand.toFixed(2)}`;
}

document.getElementById("sbRate")?.addEventListener("input", (e) => {
  e.target.dataset.userEdited = "1";
});

function renderProfile(extra = {}) {
  const emp = currentSession.employee;
  document.getElementById("profileInfo").innerHTML = `
    <div><strong>Name:</strong> ${emp.full_name} (<code>${emp.emp_code}</code>)</div>
    <div><strong>Branch:</strong> ${emp.branch_code} &mdash; ${emp.branch_name}</div>
    <div><strong>Company SIM:</strong> ${emp.assigned_sim_number || "Company Official SIM"}</div>
    <div><strong>Today Check-In:</strong> ${emp.check_in_time || "-"}</div>
    <div><strong>Monthly Base Salary:</strong> &#8377;${Number(emp.base_salary || 0).toLocaleString()}</div>
    <div><strong>Sales Incentive Rate:</strong> ${emp.incentive_percent || 0}% on Sales</div>
    ${extra.month_sales !== undefined ? `<div><strong>This Month Sales:</strong> &#8377;${Number(extra.month_sales).toFixed(2)} &nbsp;|&nbsp; <strong style="color:#059669;">Est. Incentive: &#8377;${Number(extra.est_incentive || 0).toFixed(2)}</strong></div>` : ""}
  `;
}

function switchTab(tabId, btnEl) {
  ["tabAdd", "tabSpotBill", "tabHistory", "tabProfile"].forEach((id) => {
    document.getElementById(id).classList.toggle("hidden", id !== tabId);
  });
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
  if (btnEl) btnEl.classList.add("active");
  sendLiveLocationPing("APP_ACCESS");
  if (tabId === "tabHistory" || tabId === "tabProfile") syncAndLoad();
}

function logoutEmployee() {
  if (!confirm("Logout from Field App?")) return;
  if (gpsHeartbeatTimer) { clearInterval(gpsHeartbeatTimer); gpsHeartbeatTimer = null; }
  localStorage.removeItem(STORAGE_SESSION);
  currentSession = null;
  document.getElementById("appView").classList.add("hidden");
  document.getElementById("loginView").classList.remove("hidden");
  document.getElementById("btnRefresh").style.display = "none";
  document.getElementById("hdrTitle").textContent = "Prajamach Global Solution";
  document.getElementById("hdrSub").textContent = "Field Sales & Expense App";
  captureLiveGps(false).catch(() => {});
}

async function punchCheckOut() {
  try {
    await captureLiveGps(false).catch(() => {});
    const emp = currentSession.employee;
    const payload = {
      id: genId("chk"),
      employee_id: emp.id,
      token: emp.token,
      att_date: todayISO(),
      check_out_time: nowTimeStr(),
      latitude: liveGps.lat,
      longitude: liveGps.lng,
      accuracy: liveGps.accuracy,
      address: liveGps.label,
    };
    if (useRelayMode()) {
      const r = await relayEnqueue("CHECKOUT", payload, 5000);
      showToast(r.synced ? `Checked out at ${r.check_out_time || payload.check_out_time}!` : "Check-out queued (will sync when Office Laptop is ON)!");
    } else {
      const res = await fetch("/api/pwa/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const d = await res.json();
      if (d.ok) showToast(`Checked out at ${d.check_out_time}!`);
    }
  } catch (_) {
    const q = getOfflineQueue();
    q.push({ _txType: "CHECKOUT", employee_id: currentSession.employee.id, token: currentSession.employee.token, att_date: todayISO(), check_out_time: nowTimeStr() });
    setOfflineQueue(q);
    showToast("Check-out saved offline!");
  }
}

// ---------------------------------------------------------------------------
// PHOTO COMPRESSION
// ---------------------------------------------------------------------------
document.getElementById("expPhoto").addEventListener("change", (e) => {
  const file = e.target.files[0];
  const preview = document.getElementById("photoPreview");
  if (!file) { compressedPhotoDataUrl = ""; preview.style.display = "none"; return; }
  const reader = new FileReader();
  reader.onload = (ev) => {
    const img = new Image();
    img.onload = () => {
      const maxDim = 900;
      let w = img.width, h = img.height;
      if (w > maxDim || h > maxDim) {
        const s = maxDim / Math.max(w, h);
        w = Math.round(w * s); h = Math.round(h * s);
      }
      const c = document.createElement("canvas");
      c.width = w; c.height = h;
      c.getContext("2d").drawImage(img, 0, 0, w, h);
      compressedPhotoDataUrl = c.toDataURL("image/jpeg", 0.65);
      preview.src = compressedPhotoDataUrl;
      preview.style.display = "block";
    };
    img.src = ev.target.result;
  };
  reader.readAsDataURL(file);
});

// ---------------------------------------------------------------------------
// OFFLINE QUEUE (WORKS WHEN PHONE HAS NO NET OR OFFICE LAPTOP IS OFF)
// ---------------------------------------------------------------------------
function getOfflineQueue() {
  try { return JSON.parse(localStorage.getItem(STORAGE_QUEUE) || "[]"); }
  catch (_) { return []; }
}
function setOfflineQueue(arr) {
  localStorage.setItem(STORAGE_QUEUE, JSON.stringify(arr));
  updateOfflineBanner();
}
function updateOfflineBanner() {
  const q = getOfflineQueue();
  const b = document.getElementById("offlineBanner");
  if (!b) return;
  if (q.length > 0) {
    document.getElementById("offlineText").textContent = `${q.length} offline entry(s) waiting to upload`;
    b.classList.add("show");
  } else {
    b.classList.remove("show");
  }
}

async function flushOfflineQueue() {
  const q = getOfflineQueue();
  if (!q.length) return;
  const remaining = [];
  let synced = 0;
  for (const item of q) {
    const txType = item._txType || "EXPENSE";
    try {
      if (useRelayMode()) {
        await relayEnqueue(txType, item, 0);
        synced++;
      } else {
        const endpoint = txType === "SPOT_SALE" ? "/api/pwa/spot-sale" : (txType === "CHECKOUT" ? "/api/pwa/checkout" : "/api/pwa/expenses");
        const r = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(item),
        });
        if (r.ok) synced++;
        else remaining.push(item);
      }
    } catch (_) {
      remaining.push(item);
    }
  }
  setOfflineQueue(remaining);
  if (synced > 0) showToast(`Uploaded ${synced} queued entry(s)!`);
}

// ---------------------------------------------------------------------------
// SUBMIT EXPENSE (SILENT LIVE GPS FOR SALES + QUEUE IF OFFICE LAPTOP IS OFF)
// ---------------------------------------------------------------------------
document.getElementById("expenseForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("submitExpBtn");
  btn.disabled = true;
  btn.textContent = "Submitting...";

  const emp = currentSession.employee;
  if (emp.is_sales) {
    try {
      await captureLiveGps(false);
    } catch (_) {
      btn.disabled = false;
      btn.textContent = "Submit Expense to Branch";
      alert("Please turn ON Device Location/GPS to submit expense.");
      return;
    }
  }
  const catSel = document.getElementById("expCategory");
  const catOpt = catSel.options[catSel.selectedIndex];
  const locInput = document.getElementById("expLocation").value.trim();

  const payload = {
    _txType: "EXPENSE",
    id: genId("exp"),
    branch_id: emp.branch_id,
    employee_id: emp.id,
    token: emp.token,
    category_id: catSel.value,
    category_name: catOpt ? catOpt.textContent : "Field Expense",
    expense_date: document.getElementById("expDate").value || todayISO(),
    amount: parseFloat(document.getElementById("expAmount").value),
    payment_mode: document.getElementById("expMode").value,
    location: locInput || (emp.is_sales ? liveGps.label : "") || "Field Location",
    latitude: emp.is_sales ? liveGps.lat : null,
    longitude: emp.is_sales ? liveGps.lng : null,
    accuracy: emp.is_sales ? liveGps.accuracy : 0,
    description: document.getElementById("expDesc").value.trim(),
    receipt_data: compressedPhotoDataUrl,
  };

  try {
    if (useRelayMode()) {
      const r = await relayEnqueue("EXPENSE", payload, 6000);
      if (r.synced && r.ok) {
        if (r.wallet) updateWalletUI(r.wallet);
        showToast(`Saved to Office Laptop! (${r.expense_no || "Synced"})`);
      } else if (r.synced && !r.ok) {
        throw new Error(r.error || "Rejected by Office Server");
      } else {
        // Queued cleanly in RTDB waiting for Office Laptop to turn ON
        const cached = JSON.parse(localStorage.getItem(STORAGE_CACHE) || "[]");
        cached.unshift({ ...payload, status: "Queued" });
        localStorage.setItem(STORAGE_CACHE, JSON.stringify(cached));
        showToast("Queued! Will auto-sync when Office Laptop turns ON.");
      }
    } else {
      const res = await fetch("/api/pwa/expenses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const d = await res.json();
      if (!res.ok || !d.ok) throw new Error(d.error || "Failed");
      if (d.wallet) updateWalletUI(d.wallet);
      showToast("Expense submitted to your Branch!");
    }
  } catch (err) {
    // Phone completely offline -> keep in phone localStorage queue
    const q = getOfflineQueue();
    q.push(payload);
    setOfflineQueue(q);
    showToast("Saved on phone! Will auto-sync when internet returns.");
  } finally {
    btn.disabled = false;
    btn.textContent = "Submit Expense to Branch";
    e.target.reset();
    document.getElementById("expDate").value = todayISO();
    compressedPhotoDataUrl = "";
    document.getElementById("photoPreview").style.display = "none";
    syncAndLoad();
  }
});

// ---------------------------------------------------------------------------
// SPOT SALE BILL (WORKS EVEN WHEN OFFICE LAPTOP IS OFF -> QUEUES + INSTANT WA/SMS)
// ---------------------------------------------------------------------------
document.getElementById("spotSaleForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("submitSpotBtn");
  btn.disabled = true;
  btn.textContent = "Generating Spot Invoice...";

  const emp = currentSession.employee;
  if (emp.is_sales) await captureLiveGps(false).catch(() => {});
  const paidVal = document.getElementById("sbPaid").value;

  const payload = {
    _txType: "SPOT_SALE",
    id: genId("sal"),
    employee_id: emp.id,
    token: emp.token,
    bill_date: todayISO(),
    customer_name: document.getElementById("sbCustName").value.trim(),
    customer_phone: document.getElementById("sbCustPhone").value.trim(),
    customer_address: document.getElementById("sbCustAddr").value.trim(),
    payment_mode: document.getElementById("sbPayMode").value,
    paid_amount: paidVal !== "" ? parseFloat(paidVal) : null,
    latitude: emp.is_sales ? liveGps.lat : null,
    longitude: emp.is_sales ? liveGps.lng : null,
    accuracy: emp.is_sales ? liveGps.accuracy : 0,
    items: [
      {
        product_id: document.getElementById("sbProd").value,
        quantity: parseFloat(document.getElementById("sbQty").value),
        unit_price: parseFloat(document.getElementById("sbRate").value),
      },
    ],
  };

  let d = null;
  try {
    if (useRelayMode()) {
      const r = await relayEnqueue("SPOT_SALE", payload, 6500);
      if (r.synced && r.ok) {
        d = r;
        showToast(`Spot Bill ${d.bill_no} saved to Office Laptop!`);
      } else if (r.synced && !r.ok) {
        throw new Error(r.error || "Spot sale rejected");
      } else {
        d = buildLocalSpotInvoice(payload, emp);
        showToast("Spot Bill queued! Send WhatsApp/SMS now — syncs when Laptop is ON.");
      }
    } else {
      const res = await fetch("/api/pwa/spot-sale", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      d = await res.json();
      if (!res.ok || !d.ok) throw new Error(d.error || "Spot sale failed");
      showToast(`Spot Bill ${d.bill_no} created!`);
    }
  } catch (err) {
    // Completely offline on phone -> queue locally & still let salesperson send WA/SMS invoice!
    const q = getOfflineQueue();
    q.push(payload);
    setOfflineQueue(q);
    d = buildLocalSpotInvoice(payload, emp);
    showToast("Saved offline! Bill ready to share via WhatsApp/SMS.");
  } finally {
    if (d) {
      document.getElementById("spotSuccessInfo").innerHTML = `
        <div><strong>Bill No:</strong> ${d.bill_no} &nbsp;|&nbsp; <strong>Total:</strong> &#8377;${Number(d.total_amount).toFixed(2)}</div>
        <div style="margin-top:4px;"><strong>Dispatch Status:</strong> ${d.whatsapp_status}</div>
      `;
      document.getElementById("spotWaLink").href = d.whatsapp_url || "#";
      document.getElementById("spotSmsLink").href = d.sms_url || "#";
      document.getElementById("spotSuccessCard").classList.remove("hidden");
      e.target.reset();
      recalcSpotTotal();
    }
    btn.disabled = false;
    btn.textContent = "Generate Spot Bill & Send Invoice";
  }
});

// ---------------------------------------------------------------------------
// LOAD HISTORY, WALLET & ADVANCES (FROM OFFICE LAPTOP OR LOCAL CACHE)
// ---------------------------------------------------------------------------
async function syncAndLoad() {
  if (!currentSession) return;
  await flushOfflineQueue();
  const emp = currentSession.employee;
  let expenses = [];
  try {
    let data = null;
    if (useRelayMode()) {
      data = await relayRpcCall({ action: "refresh", employee_id: emp.id, token: emp.token }, 6500);
    } else {
      const res = await fetch(`/api/pwa/expenses?employee_id=${encodeURIComponent(emp.id)}&token=${encodeURIComponent(emp.token)}`);
      data = await res.json();
    }
    if (data && data.ok) {
      expenses = data.expenses || [];
      if (data.wallet) {
        currentSession.wallet = data.wallet;
        updateWalletUI(data.wallet);
      }
      if (data.categories && data.categories.length) {
        currentSession.categories = data.categories;
        populateCategories(data.categories);
      }
      if (data.products && data.products.length) {
        currentSession.products = data.products;
        populateSpotProducts(data.products);
      }
      if (data.advances) {
        currentSession.advances = data.advances;
        renderAdvances(data.advances);
      }
      renderProfile(data);
      localStorage.setItem(STORAGE_SESSION, JSON.stringify(currentSession));
      localStorage.setItem(STORAGE_CACHE, JSON.stringify(expenses));
    }
  } catch (_) {
    try { expenses = JSON.parse(localStorage.getItem(STORAGE_CACHE) || "[]"); } catch (__) {}
  }
  renderExpenses(expenses);
}

function renderExpenses(onlineExpenses) {
  const queued = getOfflineQueue()
    .filter((q) => (q._txType || "EXPENSE") === "EXPENSE")
    .map((q) => ({ ...q, status: "Queued" }));
  const all = [...queued, ...onlineExpenses];
  let pAmt = 0, aAmt = 0, paidAmt = 0;
  all.forEach((x) => {
    const a = Number(x.amount || 0);
    if (x.status === "Pending" || x.status === "Queued") pAmt += a;
    else if (x.status === "Approved") aAmt += a;
    else if (x.status === "Paid") paidAmt += a;
  });
  document.getElementById("sumPending").innerHTML = `&#8377;${pAmt.toFixed(0)}`;
  document.getElementById("sumApproved").innerHTML = `&#8377;${aAmt.toFixed(0)}`;
  document.getElementById("sumPaid").innerHTML = `&#8377;${paidAmt.toFixed(0)}`;

  const listEl = document.getElementById("expenseList");
  if (!all.length) {
    listEl.innerHTML = `<div class="card" style="text-align:center; color:#64748b;">No expenses submitted yet.</div>`;
    return;
  }
  listEl.innerHTML = all.map((ex) => `
    <div class="exp-item">
      <div class="exp-top">
        <div>
          <strong>${ex.category_name || "Expense"}</strong>
          <div class="exp-meta">${ex.expense_date} &middot; ${ex.payment_mode || "Cash"}</div>
        </div>
        <div style="text-align:right;">
          <div class="exp-amt">&#8377;${Number(ex.amount || 0).toFixed(2)}</div>
          <span class="pill pill-${ex.status}">${ex.status}</span>
        </div>
      </div>
      ${ex.description ? `<div style="margin-top:6px; font-size:13px; color:#334155;">${ex.description}</div>` : ""}
      ${ex.review_remarks ? `<div style="margin-top:4px; font-size:12px; color:#0284c7;">Admin Remark: ${ex.review_remarks}</div>` : ""}
    </div>
  `).join("");
}

// Boot
(function boot() {
  try {
    const urlEmp = new URLSearchParams(window.location.search).get("emp");
    if (urlEmp) {
      const inp = document.getElementById("loginEmpCode");
      if (inp) inp.value = urlEmp.trim().toUpperCase();
    }
  } catch (_) {}

  captureLiveGps(false).catch(() => {});
  try {
    const saved = localStorage.getItem(STORAGE_SESSION);
    if (saved) {
      currentSession = JSON.parse(saved);
      if (currentSession && currentSession.employee) enterApp();
    }
  } catch (_) {}
})();
