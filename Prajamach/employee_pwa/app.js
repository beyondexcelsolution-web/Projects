/* ==========================================================================
   Prajamach Global Solution — Field Executive Mobile PWA
   Security & Attendance Upgrades:
     - ALWAYS requires Login on app reopen (NO direct bypass!)
     - Supports Password OR Hardware Fingerprint / Face Biometric Unlock (WebAuthn)
     - Dedicated Check-In & Check-Out Attendance buttons (auto-syncs to ERP)
     - Silent Live GPS STRICTLY for Sales Employees (zero map shown to staff)
     - Zero-Storage Firebase RTDB Relay + Full Offline Queue when Office Laptop is OFF
   ========================================================================== */

const STORAGE_ACTIVE_SESSION = "prajamach_pwa_active_session_v4"; // sessionStorage only (cleared on app close!)
const STORAGE_LOCKED_PROFILE = "prajamach_pwa_locked_profile_v4"; // cached employee/products for biometric/offline unlock
const STORAGE_BIO_CRED = "prajamach_pwa_bio_cred_v4";             // WebAuthn fingerprint credential ID
const STORAGE_QUEUE = "prajamach_pwa_offline_queue_v4";
const STORAGE_CACHE = "prajamach_pwa_expenses_cache_v4";
const STORAGE_ATT_TODAY = "prajamach_pwa_att_today_v4";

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
  return !isLocalFlaskHost() && Boolean(getRtdbUrl());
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
// ZERO-STORAGE FIREBASE RTDB RELAY HELPERS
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
      rtdbFetch(`relay/rpc_res/${reqId}`, "DELETE").catch(() => {});
      return resp;
    }
  }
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

  await rtdbFetch(`relay/queue/${txId}`, "PUT", envelope);
  if (waitAckMs <= 0) return { queued: true, id: txId };

  const start = Date.now();
  while (Date.now() - start < waitAckMs) {
    await new Promise((r) => setTimeout(r, 900));
    const ack = await rtdbFetch(`relay/ack/${txId}`, "GET");
    if (ack && typeof ack === "object") {
      rtdbFetch(`relay/ack/${txId}`, "DELETE").catch(() => {});
      return { synced: true, ...ack };
    }
  }
  return { queued: true, id: txId };
}

// ---------------------------------------------------------------------------
// FINGERPRINT / BIOMETRIC UNLOCK (WEBAUTHN PLATFORM AUTHENTICATOR)
// ---------------------------------------------------------------------------
function b64ToBuf(b64) {
  const bin = atob(b64);
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
  return arr.buffer;
}

function bufToB64(buf) {
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.byteLength; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}

function getBiometricCred() {
  try { return JSON.parse(localStorage.getItem(STORAGE_BIO_CRED) || "null"); }
  catch (_) { return null; }
}

async function setupFingerprintUnlock() {
  if (!currentSession || !currentSession.employee) return;
  if (!window.PublicKeyCredential || !navigator.credentials) {
    alert("Fingerprint / Biometric unlock requires HTTPS on a modern Android/iOS browser.");
    return;
  }
  const btn = document.getElementById("btnEnableBio");
  if (btn) { btn.disabled = true; btn.textContent = "Touch Fingerprint Sensor..."; }
  try {
    const emp = currentSession.employee;
    const challenge = new Uint8Array(32);
    crypto.getRandomValues(challenge);
    const userId = new TextEncoder().encode(emp.id);

    const cred = await navigator.credentials.create({
      publicKey: {
        challenge,
        rp: { name: "Prajamach Global Solution" },
        user: { id: userId, name: emp.emp_code, displayName: emp.full_name },
        pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -257, type: "public-key" }],
        authenticatorSelection: { authenticatorAttachment: "platform", userVerification: "required" },
        timeout: 60000,
      },
    });

    if (cred && cred.rawId) {
      localStorage.setItem(STORAGE_BIO_CRED, JSON.stringify({
        credId: bufToB64(cred.rawId),
        emp_code: emp.emp_code,
        full_name: emp.full_name,
      }));
      localStorage.setItem(STORAGE_LOCKED_PROFILE, JSON.stringify(currentSession));
      const msg = document.getElementById("bioStatusMsg");
      if (msg) msg.textContent = "Fingerprint / Biometric Unlock enabled on this device!";
      showToast("Fingerprint Unlock Enabled!");
    }
  } catch (err) {
    alert("Biometric setup cancelled or not supported on this device: " + (err.message || err));
  } finally {
    if (btn) { btn.disabled = false; btn.innerHTML = "&#128070; Enable Fingerprint / Face Unlock"; }
  }
}

async function unlockWithFingerprint() {
  const bio = getBiometricCred();
  let savedProfile = null;
  try { savedProfile = JSON.parse(localStorage.getItem(STORAGE_LOCKED_PROFILE) || "null"); } catch (_) {}
  if (!bio || !savedProfile || !savedProfile.employee) {
    alert("Please sign in once with your password first.");
    return;
  }

  const btn = document.getElementById("btnBiometricUnlock");
  if (btn) { btn.disabled = true; btn.textContent = "Verifying Fingerprint..."; }
  try {
    const challenge = new Uint8Array(32);
    crypto.getRandomValues(challenge);
    const assertion = await navigator.credentials.get({
      publicKey: {
        challenge,
        allowCredentials: [{ id: b64ToBuf(bio.credId), type: "public-key" }],
        userVerification: "required",
        timeout: 60000,
      },
    });
    if (!assertion) throw new Error("Fingerprint verification failed.");

    // Silently verify GPS for sales employees
    if (savedProfile.employee.is_sales) {
      await captureLiveGps(false).catch(() => {});
      if (liveGps.lat === null || liveGps.lng === null) {
        throw new Error("Please turn ON Device Location/GPS to unlock.");
      }
    }

    currentSession = savedProfile;
    sessionStorage.setItem(STORAGE_ACTIVE_SESSION, JSON.stringify(currentSession));
    enterApp();
    showToast(`Unlocked as ${currentSession.employee.full_name}!`);
  } catch (err) {
    alert(err.message || "Fingerprint unlock cancelled. You can sign in using your password.");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<span style="font-size:18px;">&#128070;</span> Unlock with Fingerprint / Biometric';
    }
  }
}

function updateLoginScreenUI() {
  const bio = getBiometricCred();
  const savedProfile = (() => { try { return JSON.parse(localStorage.getItem(STORAGE_LOCKED_PROFILE) || "null"); } catch (_) { return null; } })();
  const bioBox = document.getElementById("biometricBox");
  const empInput = document.getElementById("loginEmpCode");

  if (bio && savedProfile && savedProfile.employee && window.PublicKeyCredential) {
    if (bioBox) bioBox.style.display = "block";
    const lbl = document.getElementById("bioEmpLabel");
    if (lbl) lbl.textContent = `${bio.full_name} (${bio.emp_code})`;
    if (empInput && !empInput.value) empInput.value = bio.emp_code;
  } else if (bioBox) {
    bioBox.style.display = "none";
  }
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
// PASSWORD LOGIN (REQUIRED EVERY TIME APP OPENS, OR USE FINGERPRINT)
// ---------------------------------------------------------------------------
document.getElementById("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("loginBtn");
  const empCode = document.getElementById("loginEmpCode").value.trim().toUpperCase();
  const password = document.getElementById("loginPassword").value;
  btn.disabled = true;
  btn.textContent = "Signing in...";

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
    // Active session lives ONLY in sessionStorage -> closes cleanly when app is closed!
    sessionStorage.setItem(STORAGE_ACTIVE_SESSION, JSON.stringify(currentSession));
    localStorage.setItem(STORAGE_LOCKED_PROFILE, JSON.stringify(currentSession));
    if (data.expenses) localStorage.setItem(STORAGE_CACHE, JSON.stringify(data.expenses));
    if (data.today_attendance) saveTodayAttendanceLocal(data.today_attendance);

    document.getElementById("loginPassword").value = "";
    enterApp();
    showToast(`Welcome, ${data.employee.full_name}!`);
  } catch (err) {
    if (err.message === "OFFICE_OFFLINE") {
      alert("Office Laptop Server is currently OFF. Please ensure the Office ERP laptop is ON for sign-in, or use Fingerprint Unlock if previously enabled.");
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
  renderAttendanceBar(currentSession.today_attendance || getTodayAttendanceLocal());
  renderProfile(currentSession);
  renderAdvances(currentSession.advances || []);
  updateOfflineBanner();

  const bio = getBiometricCred();
  const bioMsg = document.getElementById("bioStatusMsg");
  if (bioMsg) {
    bioMsg.textContent = bio && bio.emp_code === emp.emp_code ? "Fingerprint / Face Unlock is active on this device." : "";
  }

  syncAndLoad();
  startGpsHeartbeat();
}

// ---------------------------------------------------------------------------
// BASIC ATTENDANCE: CHECK-IN & CHECK-OUT (AUTO-SYNCS TO ERP REGISTER)
// ---------------------------------------------------------------------------
function getTodayAttendanceLocal() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_ATT_TODAY) || "null");
    if (raw && raw.att_date === todayISO()) return raw;
  } catch (_) {}
  return { att_date: todayISO(), check_in_time: "", check_out_time: "" };
}

function saveTodayAttendanceLocal(att) {
  if (!att) return;
  localStorage.setItem(STORAGE_ATT_TODAY, JSON.stringify({
    att_date: att.att_date || todayISO(),
    check_in_time: att.check_in_time || "",
    check_out_time: att.check_out_time || "",
  }));
}

function renderAttendanceBar(att) {
  const a = att || getTodayAttendanceLocal();
  const statusEl = document.getElementById("attStatusText");
  const badgeEl = document.getElementById("attBadge");
  const btnIn = document.getElementById("btnCheckIn");
  const btnOut = document.getElementById("btnCheckOut");
  if (!statusEl || !badgeEl) return;

  if (a.check_in_time && a.check_out_time) {
    statusEl.textContent = `In: ${a.check_in_time}  |  Out: ${a.check_out_time}`;
    badgeEl.textContent = "Completed";
    badgeEl.className = "pill pill-Approved";
    if (btnIn) btnIn.disabled = true;
    if (btnOut) btnOut.disabled = true;
  } else if (a.check_in_time) {
    statusEl.textContent = `Checked In at ${a.check_in_time}`;
    badgeEl.textContent = "Checked In";
    badgeEl.className = "pill pill-Paid";
    if (btnIn) btnIn.disabled = true;
    if (btnOut) btnOut.disabled = false;
  } else {
    statusEl.textContent = "Tap Check-In to mark today's attendance";
    badgeEl.textContent = "Not Punched";
    badgeEl.className = "pill pill-Pending";
    if (btnIn) btnIn.disabled = false;
    if (btnOut) btnOut.disabled = true;
  }
}

async function punchCheckIn() {
  const emp = currentSession.employee;
  const btn = document.getElementById("btnCheckIn");
  if (btn) { btn.disabled = true; btn.textContent = "Punching In..."; }
  try {
    if (emp.is_sales) {
      await captureLiveGps(false).catch(() => {});
      if (liveGps.lat === null || liveGps.lng === null) {
        alert("Please turn ON Device Location/GPS to Check-In.");
        if (btn) { btn.disabled = false; btn.innerHTML = "&#9989; Check-In"; }
        return;
      }
    }
    const payload = {
      _txType: "CHECKIN",
      id: genId("cin"),
      employee_id: emp.id,
      token: emp.token,
      att_date: todayISO(),
      check_in_time: nowTimeStr(),
      latitude: emp.is_sales ? liveGps.lat : null,
      longitude: emp.is_sales ? liveGps.lng : null,
      accuracy: emp.is_sales ? liveGps.accuracy : 0,
      address: emp.is_sales ? liveGps.label : "Office / App Check-In",
    };

    let cinTime = payload.check_in_time;
    try {
      if (useRelayMode()) {
        const r = await relayEnqueue("CHECKIN", payload, 5000);
        if (r.synced && r.check_in_time) cinTime = r.check_in_time;
        showToast(r.synced ? `Checked In at ${cinTime}!` : `Checked In at ${cinTime} (queued for Office Laptop)!`);
      } else {
        const res = await fetch("/api/pwa/checkin", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const d = await res.json();
        if (d.check_in_time) cinTime = d.check_in_time;
        showToast(`Checked In at ${cinTime}!`);
      }
    } catch (_) {
      const q = getOfflineQueue();
      q.push(payload);
      setOfflineQueue(q);
      showToast(`Checked In at ${cinTime} (saved offline)!`);
    }

    const att = getTodayAttendanceLocal();
    att.check_in_time = cinTime;
    saveTodayAttendanceLocal(att);
    currentSession.today_attendance = att;
    renderAttendanceBar(att);
  } finally {
    if (btn) btn.innerHTML = "&#9989; Check-In";
  }
}

async function punchCheckOut() {
  const emp = currentSession.employee;
  const btn = document.getElementById("btnCheckOut");
  if (btn) { btn.disabled = true; btn.textContent = "Punching Out..."; }
  try {
    if (emp.is_sales) await captureLiveGps(false).catch(() => {});
    const payload = {
      _txType: "CHECKOUT",
      id: genId("cout"),
      employee_id: emp.id,
      token: emp.token,
      att_date: todayISO(),
      check_out_time: nowTimeStr(),
      latitude: emp.is_sales ? liveGps.lat : null,
      longitude: emp.is_sales ? liveGps.lng : null,
      accuracy: emp.is_sales ? liveGps.accuracy : 0,
      address: emp.is_sales ? liveGps.label : "",
    };

    let coutTime = payload.check_out_time;
    try {
      if (useRelayMode()) {
        const r = await relayEnqueue("CHECKOUT", payload, 5000);
        if (r.synced && r.check_out_time) coutTime = r.check_out_time;
        showToast(r.synced ? `Checked Out at ${coutTime}!` : `Checked Out at ${coutTime} (queued)!`);
      } else {
        const res = await fetch("/api/pwa/checkout", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const d = await res.json();
        if (d.check_out_time) coutTime = d.check_out_time;
        showToast(`Checked Out at ${coutTime}!`);
      }
    } catch (_) {
      const q = getOfflineQueue();
      q.push(payload);
      setOfflineQueue(q);
      showToast(`Checked Out at ${coutTime} (saved offline)!`);
    }

    const att = getTodayAttendanceLocal();
    att.check_out_time = coutTime;
    saveTodayAttendanceLocal(att);
    currentSession.today_attendance = att;
    renderAttendanceBar(att);
  } finally {
    if (btn) btn.innerHTML = "&#128682; Check-Out";
  }
}

// ---------------------------------------------------------------------------
// WALLET, PRODUCTS, PROFILE & NAVIGATION
// ---------------------------------------------------------------------------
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
    <div><strong>Staff Type:</strong> ${emp.staff_type || "Staff"}</div>
    <div><strong>Company SIM:</strong> ${emp.assigned_sim_number || "Company Official SIM"}</div>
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
  if (!confirm("Lock / Logout from Field App?")) return;
  if (gpsHeartbeatTimer) { clearInterval(gpsHeartbeatTimer); gpsHeartbeatTimer = null; }
  sessionStorage.removeItem(STORAGE_ACTIVE_SESSION);
  currentSession = null;
  document.getElementById("appView").classList.add("hidden");
  document.getElementById("loginView").classList.remove("hidden");
  document.getElementById("btnRefresh").style.display = "none";
  document.getElementById("hdrTitle").textContent = "Prajamach Global Solution";
  document.getElementById("hdrSub").textContent = "Staff Field & Attendance App";
  updateLoginScreenUI();
  captureLiveGps(false).catch(() => {});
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
// OFFLINE QUEUE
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
        const endpoint =
          txType === "SPOT_SALE" ? "/api/pwa/spot-sale" :
          txType === "CHECKIN" ? "/api/pwa/checkin" :
          txType === "CHECKOUT" ? "/api/pwa/checkout" : "/api/pwa/expenses";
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
// SUBMIT EXPENSE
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
  } catch (_) {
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
// SPOT SALE BILL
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
        showToast("Spot Bill queued! Send WhatsApp/SMS now.");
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
  } catch (_) {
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
// SYNC & LOAD HISTORY, WALLET, ADVANCES & ATTENDANCE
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
      if (data.wallet) { currentSession.wallet = data.wallet; updateWalletUI(data.wallet); }
      if (data.categories && data.categories.length) { currentSession.categories = data.categories; populateCategories(data.categories); }
      if (data.products && data.products.length) { currentSession.products = data.products; populateSpotProducts(data.products); }
      if (data.advances) { currentSession.advances = data.advances; renderAdvances(data.advances); }
      if (data.today_attendance) {
        saveTodayAttendanceLocal(data.today_attendance);
        currentSession.today_attendance = data.today_attendance;
        renderAttendanceBar(data.today_attendance);
      }
      renderProfile(data);
      sessionStorage.setItem(STORAGE_ACTIVE_SESSION, JSON.stringify(currentSession));
      localStorage.setItem(STORAGE_LOCKED_PROFILE, JSON.stringify(currentSession));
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

// Boot: ALWAYS show Login/Fingerprint Lock Screen on fresh open (NEVER bypass directly!)
(function boot() {
  // Clean up any legacy v2/v3 auto-login keys from older PWA versions
  ["prajamach_pwa_session_v2", "prajamach_pwa_session_v3"].forEach((k) => localStorage.removeItem(k));

  let urlEmp = "";
  try {
    urlEmp = (new URLSearchParams(window.location.search).get("emp") || "").trim().toUpperCase();
  } catch (_) {}

  if (urlEmp) {
    // Opening a specific employee's Share Login link (?emp=...) ALWAYS starts fresh from Login Screen!
    const inp = document.getElementById("loginEmpCode");
    if (inp) inp.value = urlEmp;
    sessionStorage.removeItem(STORAGE_ACTIVE_SESSION);
    try {
      const prev = JSON.parse(localStorage.getItem(STORAGE_LOCKED_PROFILE) || "null");
      if (!prev || !prev.employee || prev.employee.emp_code !== urlEmp) {
        localStorage.removeItem(STORAGE_LOCKED_PROFILE);
        localStorage.removeItem(STORAGE_BIO_CRED);
        localStorage.removeItem(STORAGE_CACHE);
        localStorage.removeItem(STORAGE_ATT_TODAY);
      }
    } catch (_) {}
  }

  updateLoginScreenUI();
  captureLiveGps(false).catch(() => {});

  // Only stay unlocked during the CURRENT active tab session (closing/reopening app always locks!)
  if (!urlEmp) {
    try {
      const active = sessionStorage.getItem(STORAGE_ACTIVE_SESSION);
      if (active) {
        currentSession = JSON.parse(active);
        if (currentSession && currentSession.employee) enterApp();
      }
    } catch (_) {}
  }
})();
