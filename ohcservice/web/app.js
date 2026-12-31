import {
  IS_TEST_MODE,
  DEFAULT_OFFICE,
  fetchUsersAndOfficeFresh,
  subscribeAllCollections,
  saveOfficeConfig,
  saveUser,
  deleteUserCompletely,
  saveAttendanceRecord,
  saveHoliday,
  removeHoliday,
  saveLeaveRequest,
  saveSalaryAdvance,
  saveMissedPunch,
  clearAllDataExceptAdmin,
  clearAttendanceLogsOnly
} from "./firebase-db.js";
import {
  statusLabel,
  fmtMinutes,
  fmtDistance,
  exportAttendanceExcel,
  exportAttendancePdf,
  exportSalaryAdvanceExcel,
  exportSalaryAdvancePdf
} from "./exporters.js";

// ─── Constants & State ──────────────────────────────────────────────────────
const APP_VERSION = "3.0.0-PWA";
const TRIAL_DAYS = 30;
const VALID_KEYS = new Set(["ATTENDPRO-FULL-2026", "ATTENDPRO-PRO-UNLIMITED", "AP-2026-LICENSE-MASTER"]);
const LS_PREFIX = IS_TEST_MODE ? "ohc_test_" : "ohc_";
const ASSET_BASE = IS_TEST_MODE ? "../" : "./";

const state = {
  office: { ...DEFAULT_OFFICE },
  users: [],
  attendance: [],
  holidays: [],
  leaves: [],
  advances: [],
  missed: [],

  currentUserId: localStorage.getItem(`${LS_PREFIX}logged_user_id`) || null,
  activeScreen: "dashboard",
  inspectUserId: null,
  drawerOpen: false,

  selectedMonth: currentYearMonth(),
  selectedDailyDate: todayDate(),
  rollCallFilter: "ALL",
  wfhTab: "PENDING",
  leaveTab: "ALL",
  teamSearch: "",
  teamRoleFilter: "ALL",
  empDetailDate: null,
  empDetailFilter: "ALL",
  analyticsDept: null,

  // GPS live state
  gps: null,
  gpsError: null,
  gpsLoading: false,

  // PWA install prompt
  deferredInstallPrompt: null,
  loginLoading: false,
  loginError: null,
  booted: false
};

let unsubFirestore = null;
let clockInterval = null;

// ─── Utility Functions ──────────────────────────────────────────────────────
function todayDate() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function currentYearMonth() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}
function currentHHmm() {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
function shiftMonth(ym, delta) {
  const [y, m] = ym.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}
function shiftDate(dateStr, deltaDays) {
  const [y, m, d] = dateStr.split("-").map(Number);
  const dt = new Date(y, m - 1, d + deltaDays);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
}
function formatMonthLabel(ym) {
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("en-US", { month: "long", year: "numeric" });
}
function dayOfWeekName(dateStr) {
  const [y, m, d] = dateStr.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", { weekday: "long" });
}
function parseMins(hhmm) {
  if (!hhmm || !hhmm.includes(":")) return null;
  const [h, m] = hhmm.split(":").map(Number);
  return Number.isNaN(h) || Number.isNaN(m) ? null : h * 60 + m;
}
function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
function initialsOf(name) {
  return String(name || "U").trim().split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase() || "").join("") || "U";
}
function haversineMeters(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}
function getDeviceId() {
  let id = localStorage.getItem(`${LS_PREFIX}pwa_device_id`);
  if (!id) {
    id = (IS_TEST_MODE ? "TEST-" : "PWA-") + (crypto.randomUUID ? crypto.randomUUID().slice(0, 10) : Math.random().toString(36).slice(2, 12)).toUpperCase();
    localStorage.setItem(`${LS_PREFIX}pwa_device_id`, id);
  }
  return id;
}

// ─── 30-Day Demo Trial License Engine ───────────────────────────────────────
function getTrialStatus() {
  const isLicensed = IS_TEST_MODE || localStorage.getItem(`${LS_PREFIX}full_licensed`) === "1" || state.office.isFullLicensed === true;
  const now = Date.now();
  let startMs = Number(localStorage.getItem(`${LS_PREFIX}trial_start_ms`) || state.office.trialStartMs || 0);
  if (!startMs) {
    startMs = now;
    localStorage.setItem(`${LS_PREFIX}trial_start_ms`, String(startMs));
  }
  const prevMax = Number(localStorage.getItem(`${LS_PREFIX}trial_max_ms`) || 0);
  const effectiveNow = Math.max(now, prevMax, startMs);
  localStorage.setItem(`${LS_PREFIX}trial_max_ms`, String(effectiveNow));

  const expiryMs = startMs + TRIAL_DAYS * 86400000;
  const remainingMs = Math.max(0, expiryMs - effectiveNow);
  const daysRemaining = remainingMs <= 0 ? 0 : Math.min(TRIAL_DAYS, Math.ceil(remainingMs / 86400000));
  const fmt = (ms) => new Date(ms).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });

  return {
    isLicensed,
    isExpired: !isLicensed && remainingMs <= 0,
    daysRemaining,
    startLabel: fmt(startMs),
    expiryLabel: fmt(expiryMs),
    refCode: getDeviceId()
  };
}

function activateLicenseKey(rawKey) {
  const k = String(rawKey || "").trim().toUpperCase();
  if (VALID_KEYS.has(k)) {
    localStorage.setItem(`${LS_PREFIX}full_licensed`, "1");
    saveOfficeConfig({ ...state.office, isFullLicensed: true }).catch(() => {});
    showToast("Full Licensed Version activated permanently!");
    render();
    return true;
  }
  showToast("Invalid license key. Contact your software provider.", true);
  return false;
}

// ─── Pure White Toast Notification ──────────────────────────────────────────
function showToast(message, isError = false) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  root.innerHTML = "";
  const el = document.createElement("div");
  el.className = `toast-card${isError ? " error" : ""}`;
  el.innerHTML = `
    <div class="row" style="gap:9px;flex:1">
      <span style="font-size:18px;color:${isError ? "var(--red)" : "var(--green)"}">${isError ? "⚠" : "✔"}</span>
      <span>${esc(message)}</span>
    </div>
    <button class="toast-ok">OK</button>
  `;
  el.querySelector(".toast-ok").onclick = () => el.remove();
  root.appendChild(el);
  setTimeout(() => { if (el.parentNode) el.remove(); }, 4200);
}

// ─── Native WebAuthn Biometrics (iPhone Face ID / Touch ID + Android Fingerprint) ───
async function verifyDeviceBiometric(user) {
  if (!window.PublicKeyCredential) {
    throw new Error("Biometric authentication is not supported on this browser. Open in Safari (iPhone) or Chrome (Android).");
  }
  const available = await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable().catch(() => false);
  if (!available) {
    throw new Error("No Fingerprint / Face ID set up on this device. Enable Phone Lock / Face ID in Settings, or ask Admin to disable Fingerprint requirement.");
  }

  const credKey = `${LS_PREFIX}webauthn_cred_${user.id}`;
  const storedCredB64 = localStorage.getItem(credKey);
  const challenge = crypto.getRandomValues(new Uint8Array(32));

  if (!storedCredB64) {
    // First-time hardware Face ID / Fingerprint enrollment on this employee's phone!
    const cred = await navigator.credentials.create({
      publicKey: {
        challenge,
        rp: { name: state.office.companyName || "AttendPro", id: window.location.hostname },
        user: {
          id: new TextEncoder().encode(user.id),
          name: user.email || user.employeeCode,
          displayName: user.fullName
        },
        pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -257, type: "public-key" }],
        authenticatorSelection: {
          authenticatorAttachment: "platform",
          userVerification: "required"
        },
        timeout: 45000
      }
    });
    if (!cred) throw new Error("Biometric setup cancelled.");
    const rawId = btoa(String.fromCharCode(...new Uint8Array(cred.rawId)));
    localStorage.setItem(credKey, rawId);
    return true;
  } else {
    // Verify existing hardware Face ID / Fingerprint on this exact phone!
    const rawBytes = Uint8Array.from(atob(storedCredB64), (c) => c.charCodeAt(0));
    try {
      const assertion = await navigator.credentials.get({
        publicKey: {
          challenge,
          rpId: window.location.hostname,
          allowCredentials: [{ id: rawBytes, type: "public-key", transports: ["internal"] }],
          userVerification: "required",
          timeout: 45000
        }
      });
      if (!assertion) throw new Error("Biometric verification cancelled.");
      return true;
    } catch (err) {
      if (err?.name === "NotAllowedError") {
        throw new Error("Face ID / Fingerprint was cancelled or did not match. Please try again.");
      }
      localStorage.removeItem(credKey);
      throw new Error("Biometric key reset on this browser. Tap again to re-verify Face ID / Fingerprint.");
    }
  }
}

// ─── Native Browser GPS (Works on iPhone Safari & Android Chrome over HTTPS) ──
function fetchLiveGps(onCaptured) {
  if (!navigator.geolocation) {
    state.gpsError = "GPS is not supported on this browser.";
    render();
    return;
  }
  state.gpsLoading = true;
  state.gpsError = null;
  render();

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      state.gps = {
        latitude: pos.coords.latitude,
        longitude: pos.coords.longitude,
        accuracy: pos.coords.accuracy
      };
      state.gpsLoading = false;
      state.gpsError = null;
      if (onCaptured) onCaptured(state.gps);
      render();
    },
    (err) => {
      state.gpsLoading = false;
      state.gpsError =
        err.code === 1
          ? "Location permission denied. Please allow Location access in Safari/Chrome settings."
          : "Unable to get GPS fix. Turn ON phone Location and tap Refresh GPS.";
      render();
    },
    { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 }
  );
}

// ─── Data Helpers & Aggregations ────────────────────────────────────────────
function getCurrentUser() {
  return state.users.find((u) => u.id === state.currentUserId && u.isActive !== false) || null;
}
function usersMap() {
  const m = {};
  state.users.forEach((u) => { m[u.id] = u; });
  return m;
}
function statusPillHtml(status, compact = false) {
  const map = {
    PRESENT_OFFICE: ["pill-green", "var(--green)", compact ? "Office" : "Present (Office)"],
    PRESENT_WFH: ["pill-blue", "var(--blue)", compact ? "WFH" : "Present (WFH)"],
    WFH_PENDING: ["pill-amber", "var(--amber)", compact ? "Pending" : "WFH Pending"],
    HALF_DAY: ["pill-teal", "var(--primary)", "Half Day"],
    ON_LEAVE: ["pill-purple", "var(--purple)", compact ? "Leave" : "On Leave"],
    WFH_REJECTED: ["pill-red", "var(--red)", compact ? "Rejected" : "WFH Rejected"],
    ABSENT: ["pill-red", "var(--red)", "Absent"]
  };
  const [cls, dot, lbl] = map[status] || map.ABSENT;
  return `<span class="pill ${cls}"><span class="pill-dot" style="background:${dot}"></span>${lbl}</span>`;
}
function reqBadgeHtml(status) {
  const cls = status === "APPROVED" ? "pill-green" : status === "PAID" ? "pill-blue" : status === "REJECTED" ? "pill-red" : "pill-amber";
  return `<span class="pill ${cls}">${esc(status || "PENDING")}</span>`;
}
function computeLate(inHHmm, shiftStart, graceMins) {
  const i = parseMins(inHHmm);
  const s = parseMins(shiftStart || "09:30");
  if (i === null || s === null) return { isLate: false, lateMinutes: 0 };
  const diff = i - s;
  return diff > (graceMins ?? 15) ? { isLate: true, lateMinutes: diff } : { isLate: false, lateMinutes: 0 };
}
function nextEmployeeCode() {
  const nums = state.users.map((u) => {
    const m = String(u.employeeCode || "").match(/(\d+)$/);
    return m ? Number(m[1]) : 0;
  });
  const next = Math.max(100, ...nums) + 1;
  return `EMP${String(next).padStart(3, "0")}`;
}

function getDailyOverview(dateStr = todayDate()) {
  const activeUsers = state.users.filter((u) => u.isActive !== false);
  const byUser = {};
  state.attendance.filter((r) => r.date === dateStr).forEach((r) => { byUser[r.userId] = r; });

  let office = 0, wfh = 0, wfhPend = 0, half = 0, leave = 0, absent = 0, late = 0;
  activeUsers.forEach((u) => {
    const r = byUser[u.id];
    switch (r?.status) {
      case "PRESENT_OFFICE": office++; if (r.isLate) late++; break;
      case "PRESENT_WFH": wfh++; if (r.isLate) late++; break;
      case "WFH_PENDING": wfhPend++; break;
      case "HALF_DAY": half++; if (r.isLate) late++; break;
      case "ON_LEAVE": leave++; break;
      default: absent++; break;
    }
  });
  const totalPresent = office + wfh + half;
  const rate = activeUsers.length ? Math.round((totalPresent / activeUsers.length) * 100) : 0;
  const holiday = state.holidays.find((h) => h.date === dateStr);

  return {
    date: dateStr,
    totalActive: activeUsers.length,
    office, wfh, wfhPend, half, leave, absent, late, totalPresent, rate,
    pendingLeaves: state.leaves.filter((l) => l.status === "PENDING").length,
    pendingAdvances: state.advances.filter((a) => a.status === "PENDING").length,
    pendingMissed: state.missed.filter((m) => m.status === "PENDING").length,
    todayHolidayName: holiday ? holiday.name : null,
    byUser
  };
}

function getEmployeeMonthlyReport(userId, ym) {
  const user = state.users.find((u) => u.id === userId);
  if (!user) return null;
  const manager = state.users.find((u) => u.id === user.managerId);
  const recs = state.attendance
    .filter((r) => r.userId === userId && (r.date || "").startsWith(ym))
    .sort((a, b) => (b.date || "").localeCompare(a.date || ""));

  const office = recs.filter((r) => r.status === "PRESENT_OFFICE").length;
  const wfh = recs.filter((r) => r.status === "PRESENT_WFH").length;
  const wfhPend = recs.filter((r) => r.status === "WFH_PENDING").length;
  const half = recs.filter((r) => r.status === "HALF_DAY").length;
  const leave = recs.filter((r) => r.status === "ON_LEAVE").length;
  const late = recs.filter((r) => r.isLate).length;
  const totalMins = recs.reduce((s, r) => s + Number(r.workingMinutes || 0), 0);

  const [yr, mo] = ym.split("-").map(Number);
  const now = new Date();
  const maxDay = (yr === now.getFullYear() && mo === now.getMonth() + 1) ? now.getDate() : new Date(yr, mo, 0).getDate();
  let workingDays = 0;
  for (let d = 1; d <= maxDay; d++) {
    if (new Date(yr, mo - 1, d).getDay() !== 0) workingDays++;
  }
  workingDays = Math.max(1, workingDays, recs.length);
  const presentDays = office + wfh + half;
  const absent = Math.max(0, workingDays - (presentDays + leave + wfhPend));
  const rate = Math.min(100, Math.round(((office + wfh + half * 0.5) / workingDays) * 100));
  const avgMins = presentDays > 0 ? Math.round(totalMins / presentDays) : 0;

  return {
    user,
    managerName: manager?.fullName || "Admin",
    yearMonth: ym,
    workingDays, office, wfh, wfhPend, half, leave, absent, late, presentDays, rate,
    totalHours: Math.floor(totalMins / 60),
    avgHoursLabel: fmtMinutes(avgMins),
    records: recs
  };
}

function getLast7WorkingDaysTrend() {
  const activeCount = Math.max(1, state.users.filter((u) => u.isActive !== false).length);
  const pts = [];
  let offset = 0;
  while (pts.length < 7 && offset < 14) {
    const dt = new Date();
    dt.setDate(dt.getDate() - offset);
    offset++;
    if (dt.getDay() === 0) continue;
    const dStr = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
    const recs = state.attendance.filter((r) => r.date === dStr);
    const office = recs.filter((r) => r.status === "PRESENT_OFFICE" || r.status === "HALF_DAY").length;
    const wfh = recs.filter((r) => r.status === "PRESENT_WFH").length;
    pts.push({
      date: dStr,
      day: dt.toLocaleDateString("en-US", { weekday: "short" }),
      office, wfh, total: activeCount
    });
  }
  return pts.reverse();
}

// ─── SVG Donut Chart & Bar Chart Renderers ──────────────────────────────────
function renderDonutSvg(slices, centerVal, centerLbl) {
  const total = Math.max(1, slices.reduce((s, x) => s + x.value, 0));
  const r = 52;
  const circ = 2 * Math.PI * r;
  let offset = 0;
  const arcs = slices
    .filter((s) => s.value > 0)
    .map((s) => {
      const len = (s.value / total) * circ;
      const seg = `<circle cx="70" cy="70" r="${r}" fill="none" stroke="${s.color}" stroke-width="18" stroke-dasharray="${Math.max(2, len - 2)} ${circ}" stroke-dashoffset="${-offset}" transform="rotate(-90 70 70)"/>`;
      offset += len;
      return seg;
    })
    .join("");

  const legend = slices
    .map((s) => {
      const pct = Math.round((s.value / total) * 100);
      return `<div class="legend-row">
        <span class="legend-left"><span class="legend-sq" style="background:${s.color}"></span>${esc(s.label)}</span>
        <span class="bold">${s.value} (${pct}%)</span>
      </div>`;
    })
    .join("");

  return `
    <div class="donut-wrap">
      <svg width="140" height="140" viewBox="0 0 140 140">
        <circle cx="70" cy="70" r="${r}" fill="none" stroke="#EAF2F8" stroke-width="18"/>
        ${arcs}
        <text x="70" y="68" text-anchor="middle" font-size="22" font-weight="800" fill="#0F172A">${esc(centerVal)}</text>
        <text x="70" y="85" text-anchor="middle" font-size="11" font-weight="600" fill="#64748B">${esc(centerLbl)}</text>
      </svg>
      <div class="donut-legend">${legend}</div>
    </div>
  `;
}

// ─── WhatsApp Share Helper (Shares Direct HTTPS PWA Link + Credentials!) ───
function shareEmployeeOnWhatsApp(emp) {
  const appUrl = window.location.origin + window.location.pathname;
  const company = state.office.companyName || "AttendPro";
  const msg =
    `*Welcome to ${company} Attendance App!*\n\n` +
    `Your login credentials are ready:\n` +
    `• *Name:* ${emp.fullName}\n` +
    `• *Employee ID:* ${emp.employeeCode}\n` +
    `• *Role:* ${emp.role}\n` +
    `• *Department:* ${emp.department}\n` +
    `• *Login Email:* ${emp.email}\n` +
    `• *Password:* ${emp.password}\n` +
    `• *Shift:* ${emp.shiftStart || "09:30"} - ${emp.shiftEnd || "18:30"}\n\n` +
    `*Open App (Works on iPhone & Android — No APK needed):*\n` +
    `${appUrl}\n\n` +
    `1. Open the link in Chrome (Android) or Safari (iPhone)\n` +
    `2. Sign in with your Employee ID / Email & Password\n` +
    `3. Tap "Add to Home Screen" to use it like an app!`;

  const digits = String(emp.phone || "").replace(/\D/g, "");
  const waPhone = digits.length === 10 ? `91${digits}` : digits.length >= 11 ? digits : "";
  const url = waPhone
    ? `https://wa.me/${waPhone}?text=${encodeURIComponent(msg)}`
    : `https://wa.me/?text=${encodeURIComponent(msg)}`;
  window.open(url, "_blank");
  showToast(`Opening WhatsApp for ${emp.fullName}...`);
}

// ─── Authentication ─────────────────────────────────────────────────────────
async function handleLogin(identifier, password) {
  state.loginLoading = true;
  state.loginError = null;
  render();

  try {
    const { office, users } = await fetchUsersAndOfficeFresh();
    state.office = office;
    state.users = users;

    const cleanId = identifier.trim().toLowerCase();
    const cleanCode = cleanId.replace(/[-\s]/g, "");
    const cleanPwd = password.trim();
    const phoneDigits = cleanId.replace(/\D/g, "").slice(-10);

    const matched = users.find((u) => {
      const uEmail = String(u.email || "").trim().toLowerCase();
      const uCode = String(u.employeeCode || "").trim().toLowerCase();
      const uCodeNoDash = uCode.replace(/[-\s]/g, "");
      const uPhone = String(u.phone || "").replace(/\D/g, "").slice(-10);
      const idOk =
        uEmail === cleanId ||
        uCode === cleanId ||
        (cleanCode && uCodeNoDash === cleanCode) ||
        (phoneDigits.length === 10 && uPhone === phoneDigits);
      return idOk && String(u.password || "").trim() === cleanPwd;
    });

    if (!matched) {
      state.loginLoading = false;
      state.loginError = "Invalid Employee ID / Email or Password.";
      render();
      return;
    }
    if (matched.isActive === false) {
      state.loginLoading = false;
      state.loginError = "Account is deactivated. Contact Admin.";
      render();
      return;
    }

    // 1-Employee-1-Phone Device Lock
    const devId = getDeviceId();
    if (office.enforceDeviceLock !== false && matched.role === "EMPLOYEE") {
      if (!matched.registeredDeviceId) {
        await saveUser({ ...matched, registeredDeviceId: devId });
      } else if (matched.registeredDeviceId !== devId) {
        state.loginLoading = false;
        state.loginError = "This account is locked to another phone. Ask Admin to reset Device Lock.";
        render();
        return;
      }
    }

    state.currentUserId = matched.id;
    localStorage.setItem(`${LS_PREFIX}logged_user_id`, matched.id);
    state.activeScreen = matched.role === "ADMIN" ? "dashboard" : "checkin";
    state.inspectUserId = null;
    state.loginLoading = false;
    state.loginError = null;
    startRealtimeSync();
    if (matched.role !== "ADMIN") fetchLiveGps();
    render();
  } catch (e) {
    state.loginLoading = false;
    state.loginError = "Cannot connect to server. Check your internet connection.";
    render();
  }
}

function handleLogout() {
  localStorage.removeItem(`${LS_PREFIX}logged_user_id`);
  state.currentUserId = null;
  state.inspectUserId = null;
  state.drawerOpen = false;
  if (unsubFirestore) { unsubFirestore(); unsubFirestore = null; }
  render();
}

function startRealtimeSync() {
  if (unsubFirestore) unsubFirestore();
  unsubFirestore = subscribeAllCollections({
    onOffice: (o) => { state.office = o; render(); },
    onUsers: (u) => { state.users = u; render(); },
    onAttendance: (a) => { state.attendance = a; render(); },
    onHolidays: (h) => { state.holidays = h.sort((x, y) => (x.date || "").localeCompare(y.date || "")); render(); },
    onLeaves: (l) => { state.leaves = l.sort((x, y) => (y.createdAt || 0) - (x.createdAt || 0)); render(); },
    onAdvances: (a) => { state.advances = a.sort((x, y) => (y.createdAt || 0) - (x.createdAt || 0)); render(); },
    onMissed: (m) => { state.missed = m.sort((x, y) => (y.createdAt || 0) - (x.createdAt || 0)); render(); }
  });
}

// ─── Modals Helper ──────────────────────────────────────────────────────────
function closeModal() {
  document.getElementById("modal-root").innerHTML = "";
}
function openModal(innerHtml, onMount) {
  const root = document.getElementById("modal-root");
  root.innerHTML = `<div class="modal-backdrop" id="modal-bg"><div class="modal-card">${innerHtml}</div></div>`;
  document.getElementById("modal-bg").addEventListener("click", (e) => {
    if (e.target.id === "modal-bg") closeModal();
  });
  if (onMount) onMount(root);
}

// ─── Screen Renderers ───────────────────────────────────────────────────────
function renderTrialExpired(trial) {
  return `
    <div class="app-shell" style="padding:24px;justify-content:center">
      <div class="card danger center stack" style="padding:26px">
        <div style="font-size:44px">🔒</div>
        <h2 style="margin:0;color:var(--red)">30-Day Demo Period Ended</h2>
        <p class="sec small" style="margin:0">Your 30-day evaluation of ${esc(state.office.companyName)} has automatically locked. All your cloud data is safe.</p>
        <div class="card" style="text-align:left">
          <div class="row-between small"><span class="muted">Started:</span><b>${trial.startLabel}</b></div>
          <div class="row-between small"><span class="muted">Expired:</span><b>${trial.expiryLabel}</b></div>
          <div class="row-between small"><span class="muted">Device Ref:</span><b>${trial.refCode}</b></div>
        </div>
        <div class="field" style="text-align:left">
          <label>Enter Full License Activation Key</label>
          <input id="lock-key-input" class="input" placeholder="ATTENDPRO-XXXX-XXXX" />
        </div>
        <button id="btn-unlock-license" class="btn btn-primary btn-full">Activate Full License</button>
      </div>
    </div>
  `;
}

function renderLogin(trial) {
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
  const isStandalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone;

  return `
    <div class="app-shell" style="padding-bottom:24px">
      <div class="login-hero">
        <div class="row" style="gap:12px">
          <img src="${ASSET_BASE}icon-192.png" alt="AttendPro" style="width:48px;height:48px;border-radius:12px;border:2px solid rgba(255,255,255,0.35)" />
          <div>
            <div style="font-size:22px;font-weight:800">${esc((state.office.companyName || "AttendPro").toUpperCase())}</div>
            <div style="font-size:12px;opacity:0.92">${IS_TEST_MODE ? "🧪 ISOLATED TEST SANDBOX (Client Data Separate)" : "Smart Attendance Portal (iPhone & Android)"}</div>
          </div>
        </div>
        <div style="margin-top:12px;font-size:12px;opacity:0.92">${IS_TEST_MODE ? "Test Login: admin@test.com / admin123 • Safe to test anything!" : "GPS Office Attendance, Face ID / Fingerprint Check-In & WFH Portal"}</div>
        <div style="margin-top:10px">
          <span class="pill" style="background:rgba(255,255,255,0.2);color:#FFF;border:1px solid rgba(255,255,255,0.35)">
            ${trial.isLicensed ? "Full Licensed Edition • Active" : `30-Day Demo Edition • ${trial.daysRemaining} days left`}
          </span>
        </div>
      </div>

      <div class="page-body">
        <form id="login-form" class="card stack">
          <div>
            <div style="font-size:19px;font-weight:800">Staff Sign In</div>
            <div class="sec small">Enter the Employee ID / Email and Password shared by your Admin.</div>
          </div>

          <div class="field">
            <label>Employee ID, Email or Phone</label>
            <input id="login-id" class="input" type="text" autocomplete="username" placeholder="e.g., EMP003 or name@gmail.com" required />
          </div>

          <div class="field">
            <label>Password</label>
            <input id="login-pwd" class="input" type="password" autocomplete="current-password" placeholder="Enter your password" required />
          </div>

          ${state.loginError ? `<div class="card danger small bold" style="padding:10px;color:var(--red)">${esc(state.loginError)}</div>` : ""}

          <button type="submit" class="btn btn-primary btn-full" ${state.loginLoading ? "disabled" : ""}>
            ${state.loginLoading ? "Signing In..." : "Sign In"}
          </button>
        </form>

        ${!isStandalone ? `
          <div class="card teal stack" style="gap:8px">
            <div class="bold" style="color:var(--primary-dark)">📲 Install ${esc(state.office.companyName || "AttendPro")} on Your Phone</div>
            ${state.deferredInstallPrompt
              ? `<div class="small sec">Install directly to your Home Screen — works like a native app without Play Store or APK!</div>
                 <button id="btn-pwa-install" class="btn btn-primary btn-sm">Install App Now</button>`
              : isIOS
                ? `<div class="small sec"><b>iPhone (Safari):</b> Tap the <b>Share (⬆️)</b> button at the bottom → tap <b>"Add to Home Screen"</b> → <b>Add</b>.</div>`
                : `<div class="small sec"><b>Android (Chrome):</b> Tap the <b>⋮ Menu</b> at top-right → tap <b>"Add to Home Screen" / "Install App"</b>.</div>`
            }
          </div>
        ` : ""}

        <div class="center muted small">Need your Employee ID or Password?<br/>Please contact your ${esc(state.office.companyName)} Admin.</div>
      </div>
    </div>
  `;
}

function renderAdminDashboard(user, trial) {
  const ov = getDailyOverview(todayDate());
  const activeUsers = state.users.filter((u) => u.isActive !== false);
  const filteredRoll = activeUsers.filter((u) => {
    const r = ov.byUser[u.id];
    if (state.rollCallFilter === "PRESENT") return ["PRESENT_OFFICE", "PRESENT_WFH", "HALF_DAY"].includes(r?.status);
    if (state.rollCallFilter === "ABSENT") return !r || r.status === "ABSENT" || r.status === "WFH_REJECTED";
    if (state.rollCallFilter === "LEAVE") return r?.status === "ON_LEAVE";
    return true;
  });

  const trend = getLast7WorkingDaysTrend();
  const maxTrend = Math.max(1, ...trend.map((p) => p.total));

  const donutHtml = renderDonutSvg([
    { label: "Office Present", value: ov.office, color: "#16A34A" },
    { label: "WFH Approved", value: ov.wfh, color: "#0284C7" },
    { label: "WFH Pending", value: ov.wfhPend, color: "#F59E0B" },
    { label: "On Leave", value: ov.leave, color: "#DB2777" },
    { label: "Absent", value: ov.absent, color: "#DC2626" }
  ], `${ov.rate}%`, "Present");

  const barsHtml = trend.map((p) => {
    const offH = Math.round((p.office / maxTrend) * 90);
    const wfhH = Math.round((p.wfh / maxTrend) * 90);
    return `
      <div class="bar-col">
        <span class="bar-num">${p.office + p.wfh}</span>
        <div class="bar-track">
          ${wfhH ? `<div style="height:${wfhH}px;background:var(--blue)"></div>` : ""}
          ${offH ? `<div style="height:${offH}px;background:var(--green)"></div>` : ""}
        </div>
        <span class="bar-label">${p.day}</span>
      </div>
    `;
  }).join("");

  return `
    <div class="row-between">
      <div class="small bold sec">Welcome, ${esc(user.fullName)} • ${ov.date}</div>
      <span class="pill pill-green"><span class="pill-dot" style="background:var(--green)"></span>Live Cloud</span>
    </div>

    ${!trial.isLicensed ? `
      <div class="card ${trial.daysRemaining <= 5 ? "danger" : "teal"} clickable row-between" data-nav="settings" style="padding:11px 14px">
        <div>
          <div class="bold small" style="color:${trial.daysRemaining <= 5 ? "var(--red)" : "var(--primary-dark)"}">30-Day Demo Trial • ${trial.daysRemaining} Days Left</div>
          <div class="xs sec">Auto-locks on ${trial.expiryLabel} • Tap to activate license</div>
        </div>
        <span class="pill" style="background:#FFF;color:var(--primary)">Activate</span>
      </div>
    ` : ""}

    ${ov.wfhPend > 0 ? `
      <div class="card amber clickable row" data-nav="approvals">
        <span style="font-size:24px">🔔</span>
        <div class="flex-1">
          <div class="bold">${ov.wfhPend} Work From Home Request${ov.wfhPend > 1 ? "s" : ""} Pending</div>
          <div class="xs sec">Tap here to Approve or Reject WFH attendance</div>
        </div>
      </div>
    ` : ""}

    <!-- OHC 8-Card KPI Grid -->
    <div class="kpi-grid">
      <div class="kpi-card" data-nav="team">
        <div class="kpi-value" style="color:var(--text)">${ov.totalActive}</div>
        <div class="kpi-label">👥 Total Employees</div>
        <div class="kpi-sub">Employees & QR</div>
      </div>
      <div class="kpi-card" data-roll="PRESENT">
        <div class="kpi-value" style="color:var(--green)">${ov.totalPresent}</div>
        <div class="kpi-label">✅ Present Today</div>
        <div class="kpi-sub">${ov.office} Office • ${ov.wfh} WFH</div>
      </div>
      <div class="kpi-card" data-roll="ABSENT">
        <div class="kpi-value" style="color:var(--red)">${ov.absent}</div>
        <div class="kpi-label">❌ Absent Today</div>
        <div class="kpi-sub">Tap to filter table</div>
      </div>
      <div class="kpi-card" data-roll="LEAVE">
        <div class="kpi-value" style="color:var(--magenta)">${ov.leave}</div>
        <div class="kpi-label">📝 On Leave Today</div>
        <div class="kpi-sub">Approved leaves</div>
      </div>
      <div class="kpi-card" data-nav="leaves">
        <div class="kpi-value" style="color:var(--amber)">${ov.pendingLeaves}</div>
        <div class="kpi-label">⏳ Leave Pending</div>
        <div class="kpi-sub">Tap to review</div>
      </div>
      <div class="kpi-card" data-nav="advances">
        <div class="kpi-value" style="color:var(--secondary)">${ov.pendingAdvances}</div>
        <div class="kpi-label">💰 Advance Pending</div>
        <div class="kpi-sub">Salary advance</div>
      </div>
      <div class="kpi-card" data-nav="missed">
        <div class="kpi-value" style="color:var(--red)">${ov.pendingMissed}</div>
        <div class="kpi-label">⚠️ Missed Punch</div>
        <div class="kpi-sub">Pending fixes</div>
      </div>
      <div class="kpi-card" data-nav="holidays">
        <div class="kpi-value" style="color:var(--text)">${ov.todayHolidayName ? "Yes" : "No"}</div>
        <div class="kpi-label">🎉 Today Holiday?</div>
        <div class="kpi-sub">${esc(ov.todayHolidayName || "Manage holidays")}</div>
      </div>
    </div>

    <!-- Today's Summary Table -->
    <div class="card" style="padding:0;overflow:hidden">
      <div class="row-between" style="padding:13px 14px">
        <div class="bold">📊 Today's Summary — ${ov.date}</div>
        <div class="row" style="gap:10px">
          ${state.rollCallFilter !== "ALL" ? `<button class="btn btn-xs btn-outline-red" data-roll="ALL">Show All</button>` : ""}
          <button class="btn btn-xs btn-outline-primary" data-nav="daily">Edit Daily →</button>
        </div>
      </div>
      <div class="table-wrap" style="border:none;border-radius:0">
        <table class="ohc-table">
          <thead><tr><th>ID</th><th>Name</th><th>IN</th><th>OUT</th><th>Status</th></tr></thead>
          <tbody>
            ${filteredRoll.length ? filteredRoll.map((u) => {
              const r = ov.byUser[u.id];
              return `<tr class="clickable-row" data-inspect="${u.id}">
                <td class="bold">${esc(u.employeeCode)}</td>
                <td class="bold" style="color:var(--primary-dark)">${esc(u.fullName)}</td>
                <td>${esc(r?.checkInTime || "-")}</td>
                <td>${esc(r?.checkOutTime || "-")}</td>
                <td>${statusPillHtml(r?.status || "ABSENT", true)}</td>
              </tr>`;
            }).join("") : `<tr><td colspan="5" class="center muted" style="padding:18px">No staff match this filter.</td></tr>`}
          </tbody>
        </table>
      </div>
    </div>

    <!-- Visual Donut Chart -->
    <div class="card">
      <div class="row-between" style="margin-bottom:12px">
        <div class="bold">Today's Visual Breakdown</div>
        <button class="btn btn-xs btn-outline-primary" data-nav="analytics">Reports →</button>
      </div>
      ${donutHtml}
    </div>

    <!-- 7-Day Trend Bar Chart -->
    <div class="card">
      <div class="bold" style="margin-bottom:6px">7-Day Attendance Trend</div>
      <div class="bar-chart">${barsHtml}</div>
      <div class="row" style="justify-content:center;gap:14px;margin-top:8px;font-size:11px;color:var(--text-muted)">
        <span><span class="legend-sq" style="background:var(--green)"></span> Office</span>
        <span><span class="legend-sq" style="background:var(--blue)"></span> WFH</span>
      </div>
    </div>

    <!-- Quick Controls -->
    <div class="grid-3">
      <div class="card clickable center" data-nav="daily" style="padding:12px 6px"><div style="font-size:20px">✏️</div><div class="xs bold" style="margin-top:4px">Daily Edit</div></div>
      <div class="card clickable center" data-nav="settings" style="padding:12px 6px"><div style="font-size:20px">📍</div><div class="xs bold" style="margin-top:4px">Office GPS</div></div>
      <div class="card clickable center" data-nav="approvals" style="padding:12px 6px"><div style="font-size:20px">🏠</div><div class="xs bold" style="margin-top:4px">WFH Queue</div></div>
      <div class="card clickable center" data-nav="holidays" style="padding:12px 6px"><div style="font-size:20px">🎉</div><div class="xs bold" style="margin-top:4px">Holidays</div></div>
      <div class="card clickable center" id="btn-open-export-center" style="padding:12px 6px"><div style="font-size:20px">📥</div><div class="xs bold" style="margin-top:4px">Excel / PDF</div></div>
      <div class="card clickable center" data-nav="team" style="padding:12px 6px"><div style="font-size:20px">➕</div><div class="xs bold" style="margin-top:4px">Add Staff</div></div>
    </div>
  `;
}

function renderEmployeeHome(user) {
  const today = todayDate();
  const todayRec = state.attendance.find((r) => r.userId === user.id && r.date === today);
  const rep = getEmployeeMonthlyReport(user.id, state.selectedMonth);
  const dist = state.gps
    ? haversineMeters(state.gps.latitude, state.gps.longitude, Number(state.office.latitude), Number(state.office.longitude))
    : null;
  const radius = Number(state.office.radiusMeters || 100);
  const isInside = dist !== null && dist <= radius;
  const alreadyPresent = todayRec && ["PRESENT_OFFICE", "PRESENT_WFH", "HALF_DAY"].includes(todayRec.status);
  const checkedOut = !!todayRec?.checkOutTime;
  const pendingWfh = user.role !== "EMPLOYEE" ? getWfhForUser(user).filter((x) => x.rec.status === "WFH_PENDING").length : 0;

  return `
    ${pendingWfh > 0 ? `
      <div class="card amber clickable row" data-nav="approvals">
        <span style="font-size:22px">🔔</span>
        <div class="flex-1">
          <div class="bold">${pendingWfh} Team WFH Request${pendingWfh > 1 ? "s" : ""} Pending</div>
          <div class="xs sec">Tap to approve or reject</div>
        </div>
      </div>
    ` : ""}

    <div class="card stack">
      <div class="row-between">
        <div>
          <div class="xs muted">${new Date().toLocaleDateString("en-US", { weekday: "long", day: "2-digit", month: "short", year: "numeric" })}</div>
          <div id="live-clock" style="font-size:26px;font-weight:800;color:var(--primary-dark)">${new Date().toLocaleTimeString("en-US")}</div>
        </div>
        ${todayRec ? statusPillHtml(todayRec.status) : `<span class="pill pill-gray">Not Marked</span>`}
      </div>

      <div class="grid-2" style="background:var(--surface-alt);padding:10px;border-radius:12px;text-align:center">
        <div><div class="xs muted">Shift</div><div class="bold small">${esc(user.shiftStart || "09:30")} - ${esc(user.shiftEnd || "18:30")}</div></div>
        <div><div class="xs muted">In / Out / Hrs</div><div class="bold small">${esc(todayRec?.checkInTime || "--")} → ${esc(todayRec?.checkOutTime || "--")} (${fmtMinutes(todayRec?.workingMinutes)})</div></div>
      </div>

      ${todayRec?.status === "WFH_PENDING" ? `<div class="card amber small"><b>⏳ WFH Pending Approval:</b> Waiting for Manager approval. Reason: ${esc(todayRec.wfhReason)}</div>` : ""}
      ${todayRec?.status === "PRESENT_WFH" ? `<div class="card blue small"><b>✅ WFH Approved</b> by ${esc(todayRec.approvedByName || "Manager")}. ${esc(todayRec.approvalRemark || "")}</div>` : ""}
      ${todayRec?.status === "WFH_REJECTED" ? `<div class="card danger small"><b>❌ WFH Rejected</b> by ${esc(todayRec.approvedByName || "Manager")}. ${esc(todayRec.approvalRemark || "")}</div>` : ""}
    </div>

    <!-- Live GPS & Face ID / Fingerprint Verification Card -->
    <div class="card ${isInside ? "green" : ""}">
      <div class="row-between" style="margin-bottom:10px">
        <div class="bold">📍 Live GPS Office Verification</div>
        <button id="btn-refresh-gps" class="btn btn-xs btn-outline-primary" ${state.gpsLoading ? "disabled" : ""}>
          ${state.gpsLoading ? "Locating..." : "↻ Refresh GPS"}
        </button>
      </div>

      <div class="row" style="gap:14px">
        <div class="radar-circle" style="background:${isInside ? "var(--green-bg)" : "var(--amber-bg)"};border:2px solid ${isInside ? "var(--green)" : "var(--amber)"}">
          ${isInside ? "📍" : "📡"}
        </div>
        <div class="flex-1">
          <div class="bold">${esc(state.office.officeName)}</div>
          <div class="xs sec">Allowed Zone: within ${Math.round(radius)} m</div>
          ${dist !== null
            ? `<div class="bold small" style="margin-top:4px;color:${isInside ? "var(--green)" : "var(--amber)"}">
                ${isInside ? `Verified Inside Office (${fmtDistance(dist)} away)` : `Outside Office Zone (${fmtDistance(dist)} away)`}
               </div>
               <div class="xs muted">GPS: ${state.gps.latitude.toFixed(5)}, ${state.gps.longitude.toFixed(5)} (±${Math.round(state.gps.accuracy)}m)</div>`
            : `<div class="small" style="margin-top:4px;color:${state.gpsError ? "var(--red)" : "var(--text-muted)"}">${esc(state.gpsError || "Tap Refresh GPS to check your office distance.")}</div>`
          }
        </div>
      </div>

      <div class="stack" style="margin-top:14px">
        ${state.office.requireFingerprint !== false && !checkedOut ? `
          <div class="card teal xs bold" style="padding:8px 10px;color:var(--primary-dark)">
            🔐 Face ID / Fingerprint + Office GPS verification active
          </div>
        ` : ""}

        ${alreadyPresent && !checkedOut ? `
          <button id="btn-checkout" class="btn btn-primary btn-full">
            ${state.office.requireFingerprint !== false ? "🔐 Verify Face ID / Fingerprint & Check-Out" : "Mark Check-Out Now"}
          </button>
        ` : alreadyPresent && checkedOut ? `
          <div class="card green center bold small" style="color:var(--green)">✅ Shift Completed • Total Logged: ${fmtMinutes(todayRec.workingMinutes)}</div>
        ` : `
          <button id="btn-office-checkin" class="btn btn-green btn-full" ${!isInside ? "disabled" : ""}>
            ${isInside
              ? (state.office.requireFingerprint !== false ? "🔐 Scan Face ID / Fingerprint & Mark Present" : "✅ Mark Present (In Office)")
              : "Reach Office Zone to Mark Present"}
          </button>
          <button id="btn-wfh-request" class="btn btn-outline-blue btn-full" ${todayRec?.status === "WFH_PENDING" ? "disabled" : ""}>
            ${todayRec?.status === "WFH_PENDING" ? "⏳ WFH Pending Manager Review" : "🏠 Working From Home? Request Approval"}
          </button>
        `}
      </div>
    </div>

    <!-- Self Service Quick Actions -->
    <div class="grid-3">
      <div class="card clickable center" data-nav="leaves" style="padding:12px 6px"><div style="font-size:20px">📝</div><div class="xs bold" style="margin-top:4px">Apply Leave</div></div>
      <div class="card clickable center" data-nav="advances" style="padding:12px 6px"><div style="font-size:20px">💰</div><div class="xs bold" style="margin-top:4px">Advance</div></div>
      <div class="card clickable center" data-nav="missed" style="padding:12px 6px"><div style="font-size:20px">⚠️</div><div class="xs bold" style="margin-top:4px">Missed Punch</div></div>
    </div>

    ${rep ? `
      <div class="card clickable" data-inspect="${user.id}">
        <div class="row-between" style="margin-bottom:10px">
          <div class="bold">My Monthly Summary (${formatMonthLabel(rep.yearMonth)})</div>
          <span class="small bold" style="color:var(--primary)">Charts →</span>
        </div>
        <div class="grid-2" style="gap:8px;text-align:center">
          <div class="card teal" style="padding:8px"><div class="bold" style="font-size:18px;color:var(--primary-dark)">${rep.rate}%</div><div class="xs">Rate</div></div>
          <div class="card green" style="padding:8px"><div class="bold" style="font-size:18px;color:var(--green)">${rep.office}d / ${rep.wfh}d</div><div class="xs">Office / WFH</div></div>
        </div>
      </div>
    ` : ""}
  `;
}

function renderTeamScreen(user) {
  const isAdmin = user.role === "ADMIN";
  const baseList = isAdmin ? state.users : state.users.filter((u) => u.managerId === user.id);
  const q = state.teamSearch.trim().toLowerCase();
  const filtered = baseList.filter((u) => {
    const roleOk = state.teamRoleFilter === "ALL" || u.role === state.teamRoleFilter;
    const qOk = !q ||
      (u.fullName || "").toLowerCase().includes(q) ||
      (u.employeeCode || "").toLowerCase().includes(q) ||
      (u.department || "").toLowerCase().includes(q) ||
      (u.email || "").toLowerCase().includes(q);
    return roleOk && qOk;
  });

  const today = todayDate();
  const todayMap = {};
  state.attendance.filter((r) => r.date === today).forEach((r) => { todayMap[r.userId] = r; });
  const uMap = usersMap();

  return `
    <div class="row-between">
      <div>
        <div style="font-size:19px;font-weight:800">${isAdmin ? "Employees & QR Directory" : "My Direct Reports"}</div>
        <div class="xs sec">${filtered.length} staff • Tap anyone for attendance report</div>
      </div>
      ${isAdmin ? `<button id="btn-add-staff" class="btn btn-primary btn-sm">➕ Add Staff</button>` : ""}
    </div>

    <input id="team-search-input" class="input" value="${esc(state.teamSearch)}" placeholder="Search name, ID, department, email..." />

    ${isAdmin ? `
      <div class="row-wrap">
        ${["ALL", "EMPLOYEE", "MANAGER", "ADMIN"].map((r) => `<button class="chip ${state.teamRoleFilter === r ? "active" : ""}" data-team-role="${r}">${r === "ALL" ? "All" : r}</button>`).join("")}
      </div>
    ` : ""}

    <div class="stack">
      ${filtered.length ? filtered.map((u) => {
        const rec = todayMap[u.id];
        const mgr = uMap[u.managerId]?.fullName || "Admin";
        return `
          <div class="card stack" style="gap:10px;border-color:${u.isActive === false ? "var(--red-border)" : "var(--border)"}">
            <div class="row-between clickable" data-inspect="${u.id}">
              <div class="row flex-1">
                <div class="avatar">${initialsOf(u.fullName)}</div>
                <div class="flex-1">
                  <div class="row" style="gap:6px;flex-wrap:wrap">
                    <span class="bold">${esc(u.fullName)}</span>
                    <span class="pill pill-teal">${esc(u.role)}</span>
                    ${u.isActive === false ? `<span class="pill pill-red">Inactive</span>` : ""}
                  </div>
                  <div class="xs sec">${esc(u.designation)} • ${esc(u.department)}</div>
                  <div class="xs muted">${esc(u.employeeCode)} • ${esc(u.email)} • Mgr: ${esc(mgr)}</div>
                </div>
              </div>
              ${statusPillHtml(rec?.status || "ABSENT", true)}
            </div>

            <div class="row-between" style="background:var(--surface-alt);padding:8px 10px;border-radius:10px;flex-wrap:wrap;gap:6px">
              <span class="xs bold" style="color:var(--primary-dark)">Shift: ${esc(u.shiftStart || "09:30")}-${esc(u.shiftEnd || "18:30")} ${u.registeredDeviceId ? "• 🔒 Bound" : ""}</span>
              <div class="row" style="gap:6px;flex-wrap:wrap">
                ${isAdmin ? `<button class="btn btn-xs btn-green" data-wa-user="${u.id}">WhatsApp</button>` : ""}
                <button class="btn btn-xs btn-blue" data-qr-user="${u.id}">QR ID</button>
                ${isAdmin && u.registeredDeviceId ? `<button class="btn btn-xs btn-amber" data-reset-dev="${u.id}">Unlock Phone</button>` : ""}
                ${isAdmin ? `<button class="btn btn-xs btn-outline-primary" data-edit-user="${u.id}">Edit</button>` : ""}
                ${isAdmin && u.id !== user.id ? `<button class="btn btn-xs btn-outline-red" data-del-user="${u.id}">Delete</button>` : ""}
              </div>
            </div>
          </div>
        `;
      }).join("") : `<div class="card center muted">No employees found. Tap "+ Add Staff" to add your team!</div>`}
    </div>
  `;
}

function renderDailyAttendance(user) {
  const activeUsers = state.users.filter((u) => u.isActive !== false);
  const byUser = {};
  state.attendance.filter((r) => r.date === state.selectedDailyDate).forEach((r) => { byUser[r.userId] = r; });

  return `
    <div>
      <div style="font-size:19px;font-weight:800">Daily Attendance Sheet</div>
      <div class="xs sec">View daily punch table & correct missed punches</div>
    </div>

    <div class="card row-between" style="padding:10px 12px">
      <button id="btn-day-prev" class="btn btn-xs btn-outline-primary">◀ Prev</button>
      <div class="center">
        <div class="bold">${state.selectedDailyDate}</div>
        <div class="xs" style="color:var(--primary)">${dayOfWeekName(state.selectedDailyDate)}</div>
      </div>
      <button id="btn-day-next" class="btn btn-xs btn-outline-primary">Next ▶</button>
    </div>

    <div class="table-wrap">
      <table class="ohc-table">
        <thead><tr><th>ID</th><th>Name</th><th>IN</th><th>OUT</th><th>Hours</th><th>Status</th><th>Location</th></tr></thead>
        <tbody>
          ${activeUsers.map((u) => {
            const r = byUser[u.id];
            return `<tr class="clickable-row" data-inspect="${u.id}">
              <td class="bold">${esc(u.employeeCode)}</td>
              <td class="bold" style="color:var(--primary-dark)">${esc(u.fullName)}</td>
              <td>${esc(r?.checkInTime || "-")}</td>
              <td>${esc(r?.checkOutTime || "-")}</td>
              <td>${fmtMinutes(r?.workingMinutes)}</td>
              <td>${statusPillHtml(r?.status || "ABSENT", true)}</td>
              <td class="xs">${r?.distanceMeters != null ? fmtDistance(r.distanceMeters) + (r.biometricVerified ? " • Bio✓" : "") : esc(r?.workMode || "-")}</td>
            </tr>`;
          }).join("")}
        </tbody>
      </table>
    </div>

    ${user.role === "ADMIN" && activeUsers.length ? `
      <form id="admin-missed-form" class="card warm stack">
        <div class="bold" style="color:var(--primary-dark)">➕ ADMIN ONLY — ADD / CORRECT MISSED PUNCH</div>
        <div class="field">
          <label>Employee</label>
          <select id="mp-emp" class="input">
            ${activeUsers.map((u) => `<option value="${u.id}">${esc(u.employeeCode)} - ${esc(u.fullName)}</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label>Status</label>
          <select id="mp-status" class="input">
            <option value="PRESENT_OFFICE">Present (Office)</option>
            <option value="PRESENT_WFH">Present (WFH)</option>
            <option value="HALF_DAY">Half Day</option>
            <option value="ON_LEAVE">On Leave</option>
            <option value="ABSENT">Absent</option>
          </select>
        </div>
        <div class="grid-2">
          <div class="field"><label>IN Time (HH:mm)</label><input id="mp-in" class="input" value="09:05" /></div>
          <div class="field"><label>OUT Time (HH:mm)</label><input id="mp-out" class="input" value="18:00" /></div>
        </div>
        <div class="field"><label>Note</label><input id="mp-note" class="input" placeholder="Missed Punch Correction By Admin" /></div>
        <button type="submit" class="btn btn-amber btn-full">SAVE ATTENDANCE CORRECTION</button>
      </form>
    ` : ""}
  `;
}

function renderAnalyticsScreen() {
  const activeUsers = state.users.filter((u) => u.isActive !== false);
  const allReports = activeUsers.map((u) => getEmployeeMonthlyReport(u.id, state.selectedMonth)).filter(Boolean);
  const filtered = state.analyticsDept ? allReports.filter((r) => r.user.department === state.analyticsDept) : allReports;

  const totOff = filtered.reduce((s, r) => s + r.office, 0);
  const totWfh = filtered.reduce((s, r) => s + r.wfh, 0);
  const totHalf = filtered.reduce((s, r) => s + r.half, 0);
  const totPend = filtered.reduce((s, r) => s + r.wfhPend, 0);
  const totAbs = filtered.reduce((s, r) => s + r.absent, 0);
  const avgRate = filtered.length ? Math.round(filtered.reduce((s, r) => s + r.rate, 0) / filtered.length) : 0;

  const depts = [...new Set(activeUsers.map((u) => u.department || "General"))];
  const deptStats = depts.map((dept) => {
    const members = allReports.filter((r) => r.user.department === dept);
    const rate = members.length ? Math.round(members.reduce((s, r) => s + r.rate, 0) / members.length) : 0;
    return { dept, count: members.length, rate };
  }).sort((a, b) => b.rate - a.rate);

  const defaultFrom = `${state.selectedMonth}-01`;
  const defaultTo = todayDate().startsWith(state.selectedMonth) ? todayDate() : `${state.selectedMonth}-28`;

  return `
    <div class="row-between">
      <div>
        <div style="font-size:19px;font-weight:800">Monthly / From-To Reports</div>
        <div class="xs sec">Category-wise & Date-Range Excel / PDF Exports</div>
      </div>
      <button id="btn-open-export-center" class="btn btn-primary btn-sm">📥 Categories</button>
    </div>

    <div class="card row-between" style="padding:10px 12px">
      <button id="btn-mon-prev" class="btn btn-xs btn-outline-primary">◀ Prev</button>
      <div class="bold">${formatMonthLabel(state.selectedMonth)}</div>
      <button id="btn-mon-next" class="btn btn-xs btn-outline-primary">Next ▶</button>
    </div>

    <div class="grid-2">
      <button id="btn-dl-mon-excel" class="btn btn-purple btn-sm">📊 Monthly Excel</button>
      <button id="btn-dl-adv-excel" class="btn btn-blue btn-sm">💰 Advance Excel</button>
    </div>

    <!-- FROM-TO + EMPLOYEE WISE (Matches OHC Screenshot) -->
    <div class="card warm stack">
      <div class="bold">⭐ FROM-TO + EMPLOYEE WISE EXPORT</div>
      <div class="grid-2">
        <div class="field"><label>From Date</label><input id="ft-from" type="date" class="input" value="${defaultFrom}" /></div>
        <div class="field"><label>To Date</label><input id="ft-to" type="date" class="input" value="${defaultTo}" /></div>
      </div>
      <div class="field">
        <label>Select Employee</label>
        <select id="ft-emp" class="input">
          <option value="">ALL EMPLOYEES</option>
          ${state.users.map((u) => `<option value="${u.id}">${esc(u.employeeCode)} - ${esc(u.fullName)}</option>`).join("")}
        </select>
      </div>
      <div class="field">
        <label>Search (Optional)</label>
        <input id="ft-search" class="input" placeholder="Name or EMP code" />
      </div>
      <div class="grid-2">
        <button id="btn-ft-excel" class="btn btn-green btn-sm">📥 From-To Excel</button>
        <button id="btn-ft-pdf" class="btn btn-red btn-sm">📄 From-To PDF</button>
      </div>
      <div class="row-between">
        <button id="btn-dl-mon-pdf" class="btn btn-xs btn-outline-red">Monthly PDF</button>
        <button id="btn-dl-adv-pdf" class="btn btn-xs btn-outline-primary">Salary Advance PDF</button>
      </div>
    </div>

    <div class="card">
      <div class="bold" style="margin-bottom:10px">${state.analyticsDept ? esc(state.analyticsDept) : "Company"} Monthly Distribution</div>
      ${renderDonutSvg([
        { label: "Office", value: totOff, color: "#16A34A" },
        { label: "WFH", value: totWfh, color: "#0284C7" },
        { label: "Half Day", value: totHalf, color: "#0891B2" },
        { label: "Pending", value: totPend, color: "#F59E0B" },
        { label: "Absent", value: totAbs, color: "#DC2626" }
      ], `${avgRate}%`, "Avg Rate")}
    </div>

    ${deptStats.length ? `
      <div class="card stack">
        <div class="row-between">
          <div class="bold">Department Performance</div>
          ${state.analyticsDept ? `<button class="btn btn-xs btn-outline-red" data-dept-filter="">Clear Filter</button>` : `<span class="xs muted">Tap to filter</span>`}
        </div>
        ${deptStats.map((d) => `
          <div class="clickable" data-dept-filter="${esc(d.dept)}">
            <div class="row-between small" style="margin-bottom:4px">
              <span class="bold">${esc(d.dept)} (${d.count})</span>
              <span class="bold" style="color:var(--primary)">${d.rate}%</span>
            </div>
            <div class="prog-track"><div class="prog-fill" style="width:${d.rate}%;background:${d.rate >= 80 ? "var(--green)" : "var(--blue)"}"></div></div>
          </div>
        `).join("")}
      </div>
    ` : ""}

    <div class="bold">Employee Attendance Summary (${filtered.length})</div>
    ${filtered.sort((a, b) => b.rate - a.rate).map((r) => `
      <div class="card clickable stack" data-inspect="${r.user.id}" style="gap:8px">
        <div class="row-between">
          <div class="row">
            <div class="avatar">${initialsOf(r.user.fullName)}</div>
            <div>
              <div class="bold">${esc(r.user.fullName)}</div>
              <div class="xs sec">${esc(r.user.employeeCode)} • ${esc(r.user.department)}</div>
            </div>
          </div>
          <div class="bold" style="font-size:17px;color:${r.rate >= 85 ? "var(--green)" : r.rate >= 70 ? "var(--blue)" : "var(--red)"}">${r.rate}% ›</div>
        </div>
        <div class="prog-track"><div class="prog-fill" style="width:${r.rate}%;background:${r.rate >= 85 ? "var(--green)" : r.rate >= 70 ? "var(--blue)" : "var(--red)"}"></div></div>
        <div class="row-wrap" style="justify-content:space-between">
          <span class="pill pill-green">Office: ${r.office}d</span>
          <span class="pill pill-blue">WFH: ${r.wfh}d</span>
          <span class="pill pill-amber">Late: ${r.late}d</span>
          <span class="pill pill-teal">Avg: ${r.avgHoursLabel}</span>
        </div>
      </div>
    `).join("")}
  `;
}

function renderEmployeeDetail(viewer, targetUserId) {
  const rep = getEmployeeMonthlyReport(targetUserId, state.selectedMonth);
  if (!rep) return `<div class="card">Employee not found.</div>`;

  const [yr, mo] = rep.yearMonth.split("-").map(Number);
  const daysInMonth = new Date(yr, mo, 0).getDate();
  const firstOffset = (new Date(yr, mo - 1, 1).getDay() + 6) % 7; // Mon=0
  const recMap = {};
  rep.records.forEach((r) => { recMap[r.date] = r; });

  const selDate = state.empDetailDate || rep.records[0]?.date || todayDate();
  const selRec = recMap[selDate];

  const cells = [];
  for (let i = 0; i < firstOffset; i++) cells.push(`<div></div>`);
  for (let d = 1; d <= daysInMonth; d++) {
    const ds = `${yr}-${String(mo).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
    const rec = recMap[ds];
    const dotColor = rec
      ? ({ PRESENT_OFFICE: "#16A34A", PRESENT_WFH: "#0284C7", WFH_PENDING: "#F59E0B", HALF_DAY: "#0891B2", ON_LEAVE: "#7C3AED" }[rec.status] || "#DC2626")
      : "transparent";
    const bg = rec
      ? ({ PRESENT_OFFICE: "#ECFDF5", PRESENT_WFH: "#E0F2FE", WFH_PENDING: "#FEF9E7", HALF_DAY: "#ECFEFF", ON_LEAVE: "#F5F3FF" }[rec.status] || "#FEF2F2")
      : "#FFFFFF";
    cells.push(`
      <div class="cal-cell ${selDate === ds ? "selected" : ""}" style="background:${bg}" data-cal-date="${ds}">
        <span>${d}</span>
        <span class="cal-dot" style="background:${dotColor}"></span>
      </div>
    `);
  }

  return `
    <div class="row-between">
      <div class="row">
        ${state.inspectUserId ? `<button id="btn-back-detail" class="btn btn-xs btn-outline-primary">← Back</button>` : ""}
        <div>
          <div class="bold" style="font-size:17px">Employee Attendance Profile</div>
          <div class="xs sec">Complete metrics, calendar & logs</div>
        </div>
      </div>
      ${viewer.role === "ADMIN" ? `<button id="btn-admin-override" data-override-date="${selDate}" class="btn btn-xs btn-primary">✏️ Mark/Edit</button>` : ""}
    </div>

    <div class="card stack" style="gap:8px">
      <div class="row">
        <div class="avatar" style="width:52px;height:52px;font-size:17px">${initialsOf(rep.user.fullName)}</div>
        <div>
          <div class="bold" style="font-size:16px">${esc(rep.user.fullName)} <span class="pill pill-teal">${esc(rep.user.role)}</span></div>
          <div class="small sec">${esc(rep.user.designation)} • ${esc(rep.user.department)}</div>
          <div class="xs muted">${esc(rep.user.employeeCode)} • ${esc(rep.user.email)} • Mgr: ${esc(rep.managerName)}</div>
        </div>
      </div>
    </div>

    <div class="card row-between" style="padding:10px 12px">
      <button id="btn-mon-prev" class="btn btn-xs btn-outline-primary">◀ Prev</button>
      <div class="bold">${formatMonthLabel(rep.yearMonth)}</div>
      <button id="btn-mon-next" class="btn btn-xs btn-outline-primary">Next ▶</button>
    </div>

    <div class="grid-2">
      <button id="btn-emp-excel" data-emp-id="${rep.user.id}" class="btn btn-green btn-sm">📥 Export Excel</button>
      <button id="btn-emp-pdf" data-emp-id="${rep.user.id}" class="btn btn-red btn-sm">📄 Export PDF</button>
    </div>

    <div class="card stack">
      <div class="bold">Attendance Visual Breakdown</div>
      ${renderDonutSvg([
        { label: "Office", value: rep.office, color: "#16A34A" },
        { label: "WFH", value: rep.wfh, color: "#0284C7" },
        { label: "Half Day", value: rep.half, color: "#0891B2" },
        { label: "Leave", value: rep.leave, color: "#7C3AED" },
        { label: "Absent", value: rep.absent, color: "#DC2626" }
      ], `${rep.rate}%`, "Rate")}
      <div class="grid-2" style="text-align:center">
        <div class="card green" style="padding:8px"><div class="bold">${rep.presentDays}d</div><div class="xs">Present</div></div>
        <div class="card teal" style="padding:8px"><div class="bold">${rep.avgHoursLabel} (${rep.totalHours}h total)</div><div class="xs">Avg / Total Hrs</div></div>
      </div>
    </div>

    <div class="card stack">
      <div class="row-between"><div class="bold">Monthly Calendar</div><span class="xs muted">Tap day to inspect</span></div>
      <div class="cal-grid">
        ${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => `<div class="cal-head">${d}</div>`).join("")}
        ${cells.join("")}
      </div>
      <div class="card" style="background:var(--surface-alt);padding:12px">
        <div class="row-between" style="margin-bottom:6px">
          <span class="bold small">Date: ${selDate}</span>
          ${selRec ? statusPillHtml(selRec.status, true) : `<span class="pill pill-gray">No Record</span>`}
        </div>
        ${selRec ? `
          <div class="xs sec">In: <b>${esc(selRec.checkInTime || "--")}</b> → Out: <b>${esc(selRec.checkOutTime || "--")}</b> (${fmtMinutes(selRec.workingMinutes)})</div>
          ${selRec.distanceMeters != null ? `<div class="xs sec">Distance: <b>${fmtDistance(selRec.distanceMeters)}</b> ${selRec.biometricVerified ? "• Bio Verified✓" : ""}</div>` : ""}
          ${selRec.wfhReason ? `<div class="xs sec">WFH Reason: ${esc(selRec.wfhReason)}</div>` : ""}
          ${selRec.approvedByName ? `<div class="xs muted">By ${esc(selRec.approvedByName)}: ${esc(selRec.approvalRemark || "")}</div>` : ""}
        ` : `<div class="xs muted">No attendance entry on this date.</div>`}
      </div>
    </div>

    <div class="bold">Daily Logs (${rep.records.length})</div>
    ${rep.records.map((r) => `
      <div class="card row-between clickable" data-cal-date="${r.date}">
        <div>
          <div class="bold small">${r.date} ${r.isLate ? `<span class="pill pill-amber">Late +${r.lateMinutes}m</span>` : ""}</div>
          <div class="xs sec">In: ${esc(r.checkInTime || "--")} | Out: ${esc(r.checkOutTime || "--")} | ${fmtMinutes(r.workingMinutes)}</div>
          ${r.wfhReason ? `<div class="xs muted">WFH: ${esc(r.wfhReason)}</div>` : ""}
        </div>
        ${statusPillHtml(r.status, true)}
      </div>
    `).join("")}
  `;
}

function renderHolidaysScreen(user) {
  const isAdmin = user.role === "ADMIN";
  return `
    <div>
      <div style="font-size:19px;font-weight:800">🎉 Holiday List</div>
      <div class="xs sec">Company holidays & Sunday weekly offs (${state.holidays.length})</div>
    </div>

    ${isAdmin ? `
      <form id="holiday-form" class="card warm stack">
        <div class="field"><label>Holiday Date</label><input id="hol-date" type="date" class="input" value="${todayDate()}" required /></div>
        <div class="field"><label>Holiday Name</label><input id="hol-name" class="input" placeholder="Pongal / Diwali / Independence Day" required /></div>
        <button type="submit" class="btn btn-amber btn-full">➕ ADD HOLIDAY</button>
        <button type="button" id="btn-add-sundays" class="btn btn-blue btn-full">📅 ADD ALL SUNDAYS OF THIS MONTH</button>
      </form>
    ` : ""}

    <div class="table-wrap">
      <table class="ohc-table">
        <thead><tr><th>Date</th><th>Day</th><th>Holiday</th>${isAdmin ? "<th>Delete</th>" : ""}</tr></thead>
        <tbody>
          ${state.holidays.length ? state.holidays.map((h) => `
            <tr>
              <td class="bold">${esc(h.date)}</td>
              <td>${dayOfWeekName(h.date)}</td>
              <td class="bold" style="color:var(--primary-dark)">🎉 ${esc(h.name)}</td>
              ${isAdmin ? `<td><button class="btn btn-xs btn-red" data-del-hol="${h.id}">DELETE</button></td>` : ""}
            </tr>
          `).join("") : `<tr><td colspan="${isAdmin ? 4 : 3}" class="center muted" style="padding:18px">No holidays added yet.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

function getWfhForUser(user) {
  const uMap = usersMap();
  return state.attendance
    .filter((r) => r.workMode === "WFH" || ["WFH_PENDING", "PRESENT_WFH", "WFH_REJECTED"].includes(r.status))
    .map((rec) => ({ rec, emp: uMap[rec.userId] }))
    .filter((x) => x.emp && (user.role === "ADMIN" || x.emp.managerId === user.id))
    .sort((a, b) => (a.rec.status === "WFH_PENDING" ? -1 : 1) || (b.rec.date || "").localeCompare(a.rec.date || ""));
}

function renderApprovalsScreen(user) {
  const all = getWfhForUser(user);
  const list = all.filter((x) =>
    state.wfhTab === "PENDING" ? x.rec.status === "WFH_PENDING"
      : state.wfhTab === "APPROVED" ? x.rec.status === "PRESENT_WFH"
        : x.rec.status === "WFH_REJECTED"
  );

  return `
    <div>
      <div style="font-size:19px;font-weight:800">🏠 WFH Approval Center</div>
      <div class="xs sec">Approve or reject employee Work From Home requests</div>
    </div>
    <div class="row-wrap">
      <button class="chip ${state.wfhTab === "PENDING" ? "active" : ""}" data-wfh-tab="PENDING">Pending (${all.filter((x) => x.rec.status === "WFH_PENDING").length})</button>
      <button class="chip ${state.wfhTab === "APPROVED" ? "active" : ""}" data-wfh-tab="APPROVED">Approved (${all.filter((x) => x.rec.status === "PRESENT_WFH").length})</button>
      <button class="chip ${state.wfhTab === "REJECTED" ? "active" : ""}" data-wfh-tab="REJECTED">Rejected (${all.filter((x) => x.rec.status === "WFH_REJECTED").length})</button>
    </div>
    ${list.length ? list.map(({ rec, emp }) => `
      <div class="card stack ${rec.status === "WFH_PENDING" ? "amber" : ""}">
        <div class="row-between clickable" data-inspect="${emp.id}">
          <div class="row">
            <div class="avatar">${initialsOf(emp.fullName)}</div>
            <div>
              <div class="bold">${esc(emp.fullName)}</div>
              <div class="xs sec">${esc(emp.employeeCode)} • ${esc(emp.department)}</div>
            </div>
          </div>
          ${statusPillHtml(rec.status, true)}
        </div>
        <div class="small"><b>Date:</b> ${rec.date} (${esc(rec.checkInTime || "--")}) • Dist: ${fmtDistance(rec.distanceMeters)}</div>
        <div class="small sec"><b>Reason:</b> ${esc(rec.wfhReason || "-")}</div>
        ${rec.approvedByName ? `<div class="xs muted">Decision by ${esc(rec.approvedByName)}: ${esc(rec.approvalRemark || "")}</div>` : ""}
        ${rec.status === "WFH_PENDING" || user.role === "ADMIN" ? `
          <div class="grid-2">
            <button class="btn btn-sm btn-outline-red" data-wfh-decide="${rec.id}" data-approve="0">✕ Reject</button>
            <button class="btn btn-sm btn-green" data-wfh-decide="${rec.id}" data-approve="1">✓ Approve Present</button>
          </div>
        ` : ""}
      </div>
    `).join("") : `<div class="card center muted">No WFH requests in this tab.</div>`}
  `;
}

function renderLeavesScreen(user) {
  const uMap = usersMap();
  const canApprove = user.role === "ADMIN" || user.role === "MANAGER";
  const all = state.leaves
    .map((req) => ({ req, emp: uMap[req.userId] }))
    .filter((x) => x.emp && (user.role === "ADMIN" || x.emp.id === user.id || x.emp.managerId === user.id));
  const list = state.leaveTab === "ALL" ? all : all.filter((x) => x.req.status === state.leaveTab);

  return `
    <div class="row-between">
      <div><div style="font-size:19px;font-weight:800">📝 Leave Requests</div><div class="xs sec">Apply & manage leaves</div></div>
      <button id="btn-apply-leave" class="btn btn-primary btn-sm">➕ Apply Leave</button>
    </div>
    <div class="row-wrap">
      <button class="chip ${state.leaveTab === "ALL" ? "active" : ""}" data-lv-tab="ALL">All (${all.length})</button>
      <button class="chip ${state.leaveTab === "PENDING" ? "active" : ""}" data-lv-tab="PENDING">Pending (${all.filter((x) => x.req.status === "PENDING").length})</button>
      <button class="chip ${state.leaveTab === "APPROVED" ? "active" : ""}" data-lv-tab="APPROVED">Approved</button>
    </div>
    ${list.length ? list.map(({ req, emp }) => `
      <div class="card stack ${req.status === "PENDING" ? "amber" : ""}">
        <div class="row-between">
          <div>
            <div class="bold">${esc(emp.fullName)} (${esc(emp.employeeCode)})</div>
            <div class="xs" style="color:var(--primary)">${esc(req.leaveType)} • ${req.fromDate} to ${req.toDate}</div>
          </div>
          ${reqBadgeHtml(req.status)}
        </div>
        <div class="small sec">Reason: ${esc(req.reason)}</div>
        ${req.reviewedByName ? `<div class="xs muted">Reviewed by ${esc(req.reviewedByName)}: ${esc(req.reviewRemark || "")}</div>` : ""}
        ${canApprove && req.status === "PENDING" ? `
          <div class="grid-2">
            <button class="btn btn-sm btn-outline-red" data-lv-decide="${req.id}" data-approve="0">Reject</button>
            <button class="btn btn-sm btn-green" data-lv-decide="${req.id}" data-approve="1">Approve</button>
          </div>
        ` : ""}
      </div>
    `).join("") : `<div class="card center muted">No leave requests yet.</div>`}
  `;
}

function renderAdvancesScreen(user) {
  const uMap = usersMap();
  const isAdmin = user.role === "ADMIN";
  const all = state.advances
    .map((req) => ({ req, emp: uMap[req.userId] }))
    .filter((x) => x.emp && (isAdmin || x.emp.id === user.id || x.emp.managerId === user.id));
  const totalApproved = all.filter((x) => ["APPROVED", "PAID"].includes(x.req.status)).reduce((s, x) => s + Number(x.req.amount || 0), 0);

  return `
    <div class="row-between">
      <div><div style="font-size:19px;font-weight:800">💰 Salary Advance</div><div class="xs bold" style="color:var(--secondary)">Approved Total: ₹${Math.round(totalApproved)}</div></div>
      <button id="btn-req-advance" class="btn btn-primary btn-sm">➕ Request</button>
    </div>
    ${isAdmin ? `
      <div class="grid-2">
        <button id="btn-dl-adv-excel" class="btn btn-green btn-sm">📥 Advance Excel</button>
        <button id="btn-dl-adv-pdf" class="btn btn-red btn-sm">📄 Advance PDF</button>
      </div>
    ` : ""}
    ${all.length ? all.map(({ req, emp }) => `
      <div class="card stack ${req.status === "PENDING" ? "amber" : ""}">
        <div class="row-between">
          <div>
            <div class="bold">${esc(emp.fullName)} (${esc(emp.employeeCode)})</div>
            <div class="bold" style="color:var(--secondary)">₹${Math.round(Number(req.amount || 0))} • ${req.requestDate}</div>
          </div>
          ${reqBadgeHtml(req.status)}
        </div>
        <div class="small sec">Reason: ${esc(req.reason)}</div>
        ${isAdmin && req.status === "PENDING" ? `
          <div class="grid-2">
            <button class="btn btn-sm btn-outline-red" data-adv-decide="${req.id}" data-st="REJECTED">Reject</button>
            <button class="btn btn-sm btn-green" data-adv-decide="${req.id}" data-st="APPROVED">Approve</button>
          </div>
        ` : isAdmin && req.status === "APPROVED" ? `
          <button class="btn btn-sm btn-blue btn-full" data-adv-decide="${req.id}" data-st="PAID">Mark as Paid</button>
        ` : ""}
      </div>
    `).join("") : `<div class="card center muted">No salary advance requests yet.</div>`}
  `;
}

function renderMissedScreen(user) {
  const uMap = usersMap();
  const canApprove = user.role === "ADMIN" || user.role === "MANAGER";
  const all = state.missed
    .map((req) => ({ req, emp: uMap[req.userId] }))
    .filter((x) => x.emp && (user.role === "ADMIN" || x.emp.id === user.id || x.emp.managerId === user.id));

  return `
    <div class="row-between">
      <div><div style="font-size:19px;font-weight:800">⚠️ Missed Punch Requests</div><div class="xs sec">Approving auto-updates attendance</div></div>
      <button id="btn-report-missed" class="btn btn-primary btn-sm">➕ Report</button>
    </div>
    ${all.length ? all.map(({ req, emp }) => `
      <div class="card stack ${req.status === "PENDING" ? "amber" : ""}">
        <div class="row-between">
          <div>
            <div class="bold">${esc(emp.fullName)} (${esc(emp.employeeCode)})</div>
            <div class="xs bold" style="color:var(--primary)">${req.date} • IN ${esc(req.requestedInTime)} → OUT ${esc(req.requestedOutTime)}</div>
          </div>
          ${reqBadgeHtml(req.status)}
        </div>
        <div class="small sec">Reason: ${esc(req.reason)}</div>
        ${canApprove && req.status === "PENDING" ? `
          <div class="grid-2">
            <button class="btn btn-sm btn-outline-red" data-mp-decide="${req.id}" data-approve="0">Reject</button>
            <button class="btn btn-sm btn-green" data-mp-decide="${req.id}" data-approve="1">Approve & Fix</button>
          </div>
        ` : ""}
      </div>
    `).join("") : `<div class="card center muted">No missed punch requests pending.</div>`}
  `;
}

function renderSettingsScreen(user, trial) {
  const isAdmin = user.role === "ADMIN";
  const o = state.office;

  return `
    <div class="card row-between">
      <div class="row">
        <div class="avatar" style="width:48px;height:48px">${initialsOf(user.fullName)}</div>
        <div>
          <div class="bold">${esc(user.fullName)}</div>
          <div class="xs bold" style="color:var(--primary)">${esc(user.role)} • ${esc(user.department)}</div>
          <div class="xs muted">${esc(user.employeeCode)} • ${esc(user.email)}</div>
        </div>
      </div>
      <button id="btn-logout-settings" class="btn btn-xs btn-outline-red">Sign Out</button>
    </div>

    <!-- License & App Info -->
    <div class="card ${trial.isLicensed ? "green" : "teal"} stack">
      <div class="row-between">
        <div class="bold">🔑 App License & Version</div>
        <span class="pill ${trial.isLicensed ? "pill-green" : "pill-teal"}">${trial.isLicensed ? "Full License" : `${trial.daysRemaining}d Left`}</span>
      </div>
      <div class="xs sec">PWA Version: <b>v${APP_VERSION}</b> (Auto-Updates Live on Refresh)</div>
      ${trial.isLicensed
        ? `<div class="xs bold" style="color:var(--green)">Full Licensed Version is permanently active.</div>`
        : `<div class="xs sec">Demo Ends: <b>${trial.expiryLabel}</b> • Ref: <b>${trial.refCode}</b></div>
           ${isAdmin ? `<button id="btn-open-activate" class="btn btn-sm btn-outline-primary">Enter Full License Key</button>` : ""}`
      }
      <button id="btn-force-refresh" class="btn btn-xs btn-outline-blue">↻ Check & Reload Latest Version</button>
    </div>

    <!-- Office GPS & Policy -->
    ${isAdmin ? `
      <form id="office-settings-form" class="card stack">
        <div class="bold" style="font-size:16px">📍 Office GPS Geofence & Security Policy</div>
        <div class="field"><label>Company Name</label><input id="set-company" class="input" value="${esc(o.companyName)}" /></div>
        <div class="field"><label>Office Name</label><input id="set-office" class="input" value="${esc(o.officeName)}" /></div>
        <div class="field"><label>Office Address</label><input id="set-addr" class="input" value="${esc(o.officeAddress || "")}" /></div>

        <button type="button" id="btn-capture-office-gps" class="btn btn-outline-green btn-full">
          📍 Set My Current Phone GPS as Office Location
        </button>

        <div class="grid-2">
          <div class="field"><label>Office Latitude</label><input id="set-lat" class="input" value="${o.latitude}" /></div>
          <div class="field"><label>Office Longitude</label><input id="set-lng" class="input" value="${o.longitude}" /></div>
        </div>
        <div class="field">
          <label>Allowed Check-In Radius: <b id="rad-val">${Math.round(o.radiusMeters || 100)}</b> meters</label>
          <input id="set-radius" type="range" min="30" max="500" step="10" value="${Math.round(o.radiusMeters || 100)}" style="width:100%" />
        </div>
        <div class="grid-3">
          <div class="field"><label>Shift Start</label><input id="set-start" class="input" value="${esc(o.shiftStartTime || "09:30")}" /></div>
          <div class="field"><label>Shift End</label><input id="set-end" class="input" value="${esc(o.shiftEndTime || "18:30")}" /></div>
          <div class="field"><label>Grace (m)</label><input id="set-grace" type="number" class="input" value="${o.lateGraceMinutes ?? 15}" /></div>
        </div>

        <div class="switch-row">
          <div><div class="bold small">Require Face ID / Fingerprint</div><div class="xs muted">Hardware biometric check on Check-In & Out</div></div>
          <label class="switch"><input id="set-fp" type="checkbox" ${o.requireFingerprint !== false ? "checked" : ""} /><span class="slider-toggle"></span></label>
        </div>
        <div class="switch-row">
          <div><div class="bold small">1-Employee-1-Phone Device Lock</div><div class="xs muted">Bind each employee account to their own phone</div></div>
          <label class="switch"><input id="set-devlock" type="checkbox" ${o.enforceDeviceLock !== false ? "checked" : ""} /><span class="slider-toggle"></span></label>
        </div>
        <div class="switch-row">
          <div><div class="bold small">Require Reason for WFH</div><div class="xs muted">Mandatory note for manager approval</div></div>
          <label class="switch"><input id="set-wfhreq" type="checkbox" ${o.requireWfhReason !== false ? "checked" : ""} /><span class="slider-toggle"></span></label>
        </div>

        <button type="submit" class="btn btn-primary btn-full">💾 Save Office & Policy Settings</button>
      </form>

      <!-- Clean Database Management -->
      <div class="card danger stack">
        <div class="bold" style="color:var(--red)">🗑 Database Management</div>
        <div class="row-between">
          <div class="flex-1"><div class="bold small">Clear All Data (Keep Admin)</div><div class="xs sec">Removes all staff & logs from cloud</div></div>
          <button id="btn-clear-all-data" class="btn btn-xs btn-red">Clear All</button>
        </div>
        <div class="divider"></div>
        <div class="row-between">
          <div class="flex-1"><div class="bold small">Clear Attendance Logs Only</div><div class="xs sec">Keep staff list, wipe attendance history</div></div>
          <button id="btn-clear-logs" class="btn btn-xs btn-outline-amber">Clear Logs</button>
        </div>
      </div>
    ` : `
      <div class="card stack">
        <div class="bold">🏢 Company Office Info</div>
        <div class="row-between small"><span class="muted">Office:</span><b>${esc(o.officeName)}</b></div>
        <div class="row-between small"><span class="muted">Coordinates:</span><b>${Number(o.latitude).toFixed(5)}, ${Number(o.longitude).toFixed(5)}</b></div>
        <div class="row-between small"><span class="muted">Allowed Radius:</span><b>${Math.round(o.radiusMeters || 100)} meters</b></div>
        <div class="row-between small"><span class="muted">Shift:</span><b>${esc(o.shiftStartTime)} - ${esc(o.shiftEndTime)}</b></div>
      </div>
    `}
  `;
}

// ─── Main Shell & Render ────────────────────────────────────────────────────
function render() {
  const root = document.getElementById("app");
  if (!root || !state.booted) return;

  const trial = getTrialStatus();
  if (trial.isExpired) {
    root.innerHTML = renderTrialExpired(trial);
    bindLockEvents();
    return;
  }

  const user = getCurrentUser();
  if (!user) {
    root.innerHTML = renderLogin(trial);
    bindLoginEvents();
    return;
  }

  const ov = getDailyOverview(todayDate());
  const wfhBadge = user.role === "EMPLOYEE" ? 0 : getWfhForUser(user).filter((x) => x.rec.status === "WFH_PENDING").length;

  const drawerItems = user.role === "ADMIN"
    ? [
        { id: "dashboard", label: "📊 Dashboard" },
        { id: "team", label: "👥 Employees & QR" },
        { id: "daily", label: "✏️ Daily Attendance (Edit)" },
        { id: "analytics", label: "📅 Monthly / From-To" },
        { id: "holidays", label: "🎉 Holidays" },
        { id: "approvals", label: "🏠 WFH Approvals", badge: wfhBadge },
        { id: "leaves", label: "📝 Leave Requests", badge: ov.pendingLeaves },
        { id: "advances", label: "💰 Salary Advance", badge: ov.pendingAdvances },
        { id: "missed", label: "⚠️ Missed Punch", badge: ov.pendingMissed },
        { id: "settings", label: "⚙️ Settings & GPS" }
      ]
    : user.role === "MANAGER"
      ? [
          { id: "checkin", label: "📍 Check-In / WFH" },
          { id: "approvals", label: "🏠 WFH Approvals", badge: wfhBadge },
          { id: "team", label: "👥 My Team & QR" },
          { id: "leaves", label: "📝 Leave Requests", badge: ov.pendingLeaves },
          { id: "missed", label: "⚠️ Missed Punch", badge: ov.pendingMissed },
          { id: "advances", label: "💰 Salary Advance" },
          { id: "holidays", label: "🎉 Holiday List" },
          { id: "settings", label: "👤 Profile & App" }
        ]
      : [
          { id: "checkin", label: "📍 Check-In / WFH" },
          { id: "myreport", label: "📊 My Attendance Report" },
          { id: "leaves", label: "📝 Apply Leave" },
          { id: "advances", label: "💰 Salary Advance" },
          { id: "missed", label: "⚠️ Missed Punch" },
          { id: "holidays", label: "🎉 Holiday List" },
          { id: "settings", label: "👤 My Profile" }
        ];

  const bottomTabs = user.role === "ADMIN"
    ? [
        { id: "dashboard", icon: "📊", label: "Dashboard" },
        { id: "daily", icon: "✏️", label: "Daily" },
        { id: "approvals", icon: "🏠", label: "WFH", badge: wfhBadge },
        { id: "analytics", icon: "📅", label: "Reports" },
        { id: "team", icon: "👥", label: "Staff" }
      ]
    : user.role === "MANAGER"
      ? [
          { id: "checkin", icon: "📍", label: "Check-In" },
          { id: "approvals", icon: "🏠", label: "WFH", badge: wfhBadge },
          { id: "team", icon: "👥", label: "Team" },
          { id: "leaves", icon: "📝", label: "Leaves" }
        ]
      : [
          { id: "checkin", icon: "📍", label: "Check-In" },
          { id: "myreport", icon: "📊", label: "Report" },
          { id: "leaves", icon: "📝", label: "Leaves" },
          { id: "holidays", icon: "🎉", label: "Holidays" }
        ];

  let bodyHtml = "";
  if (state.inspectUserId) {
    bodyHtml = renderEmployeeDetail(user, state.inspectUserId);
  } else {
    switch (state.activeScreen) {
      case "dashboard": bodyHtml = renderAdminDashboard(user, trial); break;
      case "checkin": bodyHtml = renderEmployeeHome(user); break;
      case "myreport": bodyHtml = renderEmployeeDetail(user, user.id); break;
      case "team": bodyHtml = renderTeamScreen(user); break;
      case "daily": bodyHtml = renderDailyAttendance(user); break;
      case "analytics": bodyHtml = renderAnalyticsScreen(); break;
      case "holidays": bodyHtml = renderHolidaysScreen(user); break;
      case "approvals": bodyHtml = renderApprovalsScreen(user); break;
      case "leaves": bodyHtml = renderLeavesScreen(user); break;
      case "advances": bodyHtml = renderAdvancesScreen(user); break;
      case "missed": bodyHtml = renderMissedScreen(user); break;
      case "settings": bodyHtml = renderSettingsScreen(user, trial); break;
      default: bodyHtml = user.role === "ADMIN" ? renderAdminDashboard(user, trial) : renderEmployeeHome(user);
    }
  }

  root.innerHTML = `
    <div class="drawer-backdrop ${state.drawerOpen ? "open" : ""}" id="drawer-bg"></div>
    <aside class="drawer-panel ${state.drawerOpen ? "open" : ""}">
      <div class="drawer-header">
        <div style="font-size:17px;font-weight:800">${esc((state.office.companyName || "AttendPro").toUpperCase())}</div>
        <div style="font-size:11px;opacity:0.9">${esc(user.role)} Dashboard • ${esc(user.fullName)}</div>
      </div>
      ${drawerItems.map((it) => `
        <button class="drawer-item ${state.activeScreen === it.id && !state.inspectUserId ? "active" : ""}" data-nav="${it.id}">
          <span>${it.label}</span>
          ${it.badge > 0 ? `<span class="drawer-badge">${it.badge}</span>` : ""}
        </button>
      `).join("")}
      <div class="divider" style="margin:10px 0"></div>
      <button id="btn-drawer-logout" class="btn btn-red btn-full">🚪 LOGOUT</button>
      <div class="xs muted center" style="margin-top:12px">© ${esc(state.office.companyName || "AttendPro")} • v${APP_VERSION}</div>
    </aside>

    <div class="app-shell">
      <header class="top-sticky">
        <div class="menu-strip">
          <button id="btn-open-drawer" class="btn-menu">☰ MENU</button>
          <div class="top-user-chip">
            ${IS_TEST_MODE ? `<span class="pill pill-amber">🧪 TEST</span>` : ""}
            <span>${esc(user.fullName)}</span>
          </div>
        </div>
        <div class="ohc-banner">
          <h1>${esc((state.office.companyName || "AttendPro").toUpperCase())} - ${esc(user.role)}</h1>
          <p>${user.role === "ADMIN" ? "Admin Control Dashboard • GPS & Biometric Attendance" : "Smart GPS & Biometric Attendance Portal"}</p>
        </div>
      </header>

      <main class="page-body">${bodyHtml}</main>

      <nav class="bottom-nav">
        ${bottomTabs.map((t) => `
          <button class="bnav-btn ${state.activeScreen === t.id && !state.inspectUserId ? "active" : ""}" data-nav="${t.id}">
            ${t.badge > 0 ? `<span class="bnav-badge">${t.badge}</span>` : ""}
            <span class="bnav-icon">${t.icon}</span>
            <span>${t.label}</span>
          </button>
        `).join("")}
      </nav>
    </div>
  `;

  bindAppEvents(user);
}

// ─── Event Binding ──────────────────────────────────────────────────────────
function bindLockEvents() {
  document.getElementById("btn-unlock-license")?.addEventListener("click", () => {
    const val = document.getElementById("lock-key-input")?.value || "";
    activateLicenseKey(val);
  });
}

function bindLoginEvents() {
  document.getElementById("login-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("login-id").value;
    const pwd = document.getElementById("login-pwd").value;
    handleLogin(id, pwd);
  });
  document.getElementById("btn-pwa-install")?.addEventListener("click", async () => {
    if (!state.deferredInstallPrompt) return;
    state.deferredInstallPrompt.prompt();
    await state.deferredInstallPrompt.userChoice;
    state.deferredInstallPrompt = null;
    render();
  });
}

function bindAppEvents(user) {
  // Live clock updater on Check-In screen
  if (clockInterval) clearInterval(clockInterval);
  if (document.getElementById("live-clock")) {
    clockInterval = setInterval(() => {
      const el = document.getElementById("live-clock");
      if (el) el.textContent = new Date().toLocaleTimeString("en-US");
    }, 1000);
  }

  document.getElementById("btn-open-drawer")?.addEventListener("click", () => { state.drawerOpen = true; render(); });
  document.getElementById("drawer-bg")?.addEventListener("click", () => { state.drawerOpen = false; render(); });
  document.getElementById("btn-drawer-logout")?.addEventListener("click", handleLogout);
  document.getElementById("btn-logout-settings")?.addEventListener("click", handleLogout);

  document.querySelectorAll("[data-nav]").forEach((el) => {
    el.addEventListener("click", () => {
      state.activeScreen = el.getAttribute("data-nav");
      state.inspectUserId = null;
      state.drawerOpen = false;
      render();
    });
  });

  document.querySelectorAll("[data-inspect]").forEach((el) => {
    el.addEventListener("click", () => {
      state.inspectUserId = el.getAttribute("data-inspect");
      state.empDetailDate = null;
      render();
    });
  });

  document.getElementById("btn-back-detail")?.addEventListener("click", () => {
    state.inspectUserId = null;
    render();
  });

  document.querySelectorAll("[data-roll]").forEach((el) => {
    el.addEventListener("click", () => {
      const v = el.getAttribute("data-roll");
      state.rollCallFilter = state.rollCallFilter === v && v !== "ALL" ? "ALL" : v;
      render();
    });
  });

  // GPS & Check-In / Check-Out / WFH
  document.getElementById("btn-refresh-gps")?.addEventListener("click", () => fetchLiveGps());

  document.getElementById("btn-office-checkin")?.addEventListener("click", async () => {
    if (!state.gps) { fetchLiveGps(); return; }
    const dist = haversineMeters(state.gps.latitude, state.gps.longitude, Number(state.office.latitude), Number(state.office.longitude));
    if (dist > Number(state.office.radiusMeters || 100)) {
      showToast(`Outside office zone (${fmtDistance(dist)} away).`, true);
      return;
    }
    let bioOk = false;
    if (state.office.requireFingerprint !== false) {
      try {
        bioOk = await verifyDeviceBiometric(user);
      } catch (err) {
        showToast(err.message || "Biometric verification failed.", true);
        return;
      }
    }
    const today = todayDate();
    const nowTime = currentHHmm();
    const { isLate, lateMinutes } = computeLate(nowTime, user.shiftStart || state.office.shiftStartTime, state.office.lateGraceMinutes);
    await saveAttendanceRecord({
      id: `att_${user.id}_${today}`,
      userId: user.id,
      date: today,
      status: "PRESENT_OFFICE",
      workMode: "OFFICE",
      checkInTime: nowTime,
      checkOutTime: null,
      workingMinutes: 0,
      isLate,
      lateMinutes,
      checkInLat: state.gps.latitude,
      checkInLng: state.gps.longitude,
      distanceMeters: dist,
      biometricVerified: bioOk
    });
    showToast(bioOk ? "Biometric & Office GPS Verified! Marked Present." : "Marked Present (Office)!");
  });

  document.getElementById("btn-checkout")?.addEventListener("click", async () => {
    if (state.office.requireFingerprint !== false) {
      try {
        await verifyDeviceBiometric(user);
      } catch (err) {
        showToast(err.message || "Biometric verification cancelled.", true);
        return;
      }
    }
    const today = todayDate();
    const rec = state.attendance.find((r) => r.userId === user.id && r.date === today);
    if (!rec) return;
    const outTime = currentHHmm();
    const workMins = Math.max(1, (parseMins(outTime) || 0) - (parseMins(rec.checkInTime) || 0));
    await saveAttendanceRecord({ ...rec, checkOutTime: outTime, workingMinutes: workMins });
    showToast(`Checked out at ${outTime} (${fmtMinutes(workMins)})!`);
  });

  document.getElementById("btn-wfh-request")?.addEventListener("click", () => {
    openModal(`
      <div class="stack">
        <div class="bold" style="font-size:17px">🏠 Request Work From Home (WFH)</div>
        <div class="small sec">Your attendance will mark Present (WFH) once your Manager or Admin approves.</div>
        <div class="field"><label>Reason for WFH *</label><textarea id="wfh-reason-in" class="input" placeholder="Working on report from home..."></textarea></div>
        <div class="grid-2">
          <button id="m-cancel" class="btn btn-outline-primary">Cancel</button>
          <button id="m-submit-wfh" class="btn btn-blue">Submit Request</button>
        </div>
      </div>
    `, () => {
      document.getElementById("m-cancel").onclick = closeModal;
      document.getElementById("m-submit-wfh").onclick = async () => {
        const reason = document.getElementById("wfh-reason-in").value.trim();
        if (state.office.requireWfhReason !== false && reason.length < 4) {
          showToast("Please enter a valid WFH reason.", true);
          return;
        }
        const today = todayDate();
        const nowTime = currentHHmm();
        const dist = state.gps ? haversineMeters(state.gps.latitude, state.gps.longitude, Number(state.office.latitude), Number(state.office.longitude)) : null;
        const { isLate, lateMinutes } = computeLate(nowTime, user.shiftStart || state.office.shiftStartTime, state.office.lateGraceMinutes);
        await saveAttendanceRecord({
          id: `att_${user.id}_${today}`,
          userId: user.id,
          date: today,
          status: "WFH_PENDING",
          workMode: "WFH",
          checkInTime: nowTime,
          workingMinutes: 0,
          isLate, lateMinutes,
          checkInLat: state.gps?.latitude ?? null,
          checkInLng: state.gps?.longitude ?? null,
          distanceMeters: dist,
          wfhReason: reason
        });
        closeModal();
        showToast("WFH request sent to Manager for approval!");
      };
    });
  });

  // Team Search, Filter, Add/Edit/Delete, QR, WhatsApp, Device Unlock
  const searchEl = document.getElementById("team-search-input");
  if (searchEl) {
    searchEl.addEventListener("input", (e) => {
      state.teamSearch = e.target.value;
      render();
      const el = document.getElementById("team-search-input");
      if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
    });
  }
  document.querySelectorAll("[data-team-role]").forEach((el) => {
    el.addEventListener("click", () => { state.teamRoleFilter = el.getAttribute("data-team-role"); render(); });
  });
  document.getElementById("btn-add-staff")?.addEventListener("click", () => openUserEditorModal(null));
  document.querySelectorAll("[data-edit-user]").forEach((el) => {
    el.addEventListener("click", () => {
      const target = state.users.find((u) => u.id === el.getAttribute("data-edit-user"));
      if (target) openUserEditorModal(target);
    });
  });
  document.querySelectorAll("[data-wa-user]").forEach((el) => {
    el.addEventListener("click", () => {
      const target = state.users.find((u) => u.id === el.getAttribute("data-wa-user"));
      if (target) shareEmployeeOnWhatsApp(target);
    });
  });
  document.querySelectorAll("[data-qr-user]").forEach((el) => {
    el.addEventListener("click", () => {
      const target = state.users.find((u) => u.id === el.getAttribute("data-qr-user"));
      if (target) openQrModal(target);
    });
  });
  document.querySelectorAll("[data-reset-dev]").forEach((el) => {
    el.addEventListener("click", async () => {
      const target = state.users.find((u) => u.id === el.getAttribute("data-reset-dev"));
      if (!target) return;
      await saveUser({ ...target, registeredDeviceId: null });
      showToast(`Phone lock reset for ${target.fullName}!`);
    });
  });
  document.querySelectorAll("[data-del-user]").forEach((el) => {
    el.addEventListener("click", async () => {
      const target = state.users.find((u) => u.id === el.getAttribute("data-del-user"));
      if (!target) return;
      if (!confirm(`Permanently delete ${target.fullName} (${target.employeeCode}) and all their records?`)) return;
      await deleteUserCompletely(target.id);
      showToast(`${target.fullName} permanently deleted!`);
    });
  });

  // Daily Attendance Date & Admin Correction
  document.getElementById("btn-day-prev")?.addEventListener("click", () => { state.selectedDailyDate = shiftDate(state.selectedDailyDate, -1); render(); });
  document.getElementById("btn-day-next")?.addEventListener("click", () => { state.selectedDailyDate = shiftDate(state.selectedDailyDate, 1); render(); });
  document.getElementById("admin-missed-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const uid = document.getElementById("mp-emp").value;
    const status = document.getElementById("mp-status").value;
    const inT = document.getElementById("mp-in").value.trim();
    const outT = document.getElementById("mp-out").value.trim();
    const note = document.getElementById("mp-note").value.trim() || "Missed Punch Correction By Admin";
    await saveAdminOverride(user, uid, state.selectedDailyDate, status, inT, outT, note);
    showToast(`Attendance saved for ${state.selectedDailyDate}!`);
  });

  // Month Switcher + Exports + Calendar
  document.getElementById("btn-mon-prev")?.addEventListener("click", () => { state.selectedMonth = shiftMonth(state.selectedMonth, -1); render(); });
  document.getElementById("btn-mon-next")?.addEventListener("click", () => { state.selectedMonth = shiftMonth(state.selectedMonth, 1); render(); });
  document.getElementById("btn-open-export-center")?.addEventListener("click", () => openExportCenterModal());
  document.querySelectorAll("[data-dept-filter]").forEach((el) => {
    el.addEventListener("click", () => {
      const d = el.getAttribute("data-dept-filter");
      state.analyticsDept = !d || state.analyticsDept === d ? null : d;
      render();
    });
  });
  document.querySelectorAll("[data-cal-date]").forEach((el) => {
    el.addEventListener("click", () => { state.empDetailDate = el.getAttribute("data-cal-date"); render(); });
  });
  document.getElementById("btn-admin-override")?.addEventListener("click", (e) => {
    const dt = e.currentTarget.getAttribute("data-override-date") || todayDate();
    openAdminOverrideModal(user, state.inspectUserId || user.id, dt);
  });

  // Direct Export Buttons
  const safeExport = (fn, okMsg) => {
    try { fn(); showToast(okMsg); } catch (err) { showToast(err?.message || "Export failed.", true); }
  };
  document.getElementById("btn-dl-mon-excel")?.addEventListener("click", () => safeExport(() => {
    const recs = state.attendance.filter((r) => (r.date || "").startsWith(state.selectedMonth));
    exportAttendanceExcel({ title: `Monthly Report ${state.selectedMonth}`, fileName: `AttendPro_Monthly_${state.selectedMonth}`, records: recs, usersMap: usersMap() });
  }, "Downloaded Monthly Excel (.xlsx)!"));
  document.getElementById("btn-dl-mon-pdf")?.addEventListener("click", () => safeExport(() => {
    const recs = state.attendance.filter((r) => (r.date || "").startsWith(state.selectedMonth));
    exportAttendancePdf({ companyName: state.office.companyName, title: `Monthly Attendance Report`, subtitle: state.selectedMonth, fileName: `AttendPro_Monthly_${state.selectedMonth}`, records: recs, usersMap: usersMap() });
  }, "Downloaded Monthly PDF!"));
  document.getElementById("btn-dl-adv-excel")?.addEventListener("click", () => safeExport(() => {
    exportSalaryAdvanceExcel({ companyName: state.office.companyName, yearMonth: state.selectedMonth, advances: state.advances, usersMap: usersMap() });
  }, "Downloaded Salary Advance Excel!"));
  document.getElementById("btn-dl-adv-pdf")?.addEventListener("click", () => safeExport(() => {
    exportSalaryAdvancePdf({ companyName: state.office.companyName, yearMonth: state.selectedMonth, advances: state.advances, usersMap: usersMap() });
  }, "Downloaded Salary Advance PDF!"));
  const handleFromTo = (isPdf) => safeExport(() => {
    const f = document.getElementById("ft-from").value;
    const t = document.getElementById("ft-to").value;
    const empId = document.getElementById("ft-emp").value;
    const q = document.getElementById("ft-search").value.trim().toLowerCase();
    const uMap = usersMap();
    const recs = state.attendance.filter((r) => {
      if (r.date < f || r.date > t) return false;
      if (empId && r.userId !== empId) return false;
      if (q) {
        const u = uMap[r.userId] || {};
        if (!(u.fullName || "").toLowerCase().includes(q) && !(u.employeeCode || "").toLowerCase().includes(q)) return false;
      }
      return true;
    });
    const fn = `AttendPro_FromTo_${f}_to_${t}`;
    if (isPdf) {
      exportAttendancePdf({ companyName: state.office.companyName, title: `Attendance (${f} to ${t})`, subtitle: empId ? uMap[empId]?.fullName : "Filtered Staff", fileName: fn, records: recs, usersMap: uMap });
    } else {
      exportAttendanceExcel({ title: `From-To ${f} to ${t}`, fileName: fn, records: recs, usersMap: uMap });
    }
  }, `Downloaded From-To ${isPdf ? "PDF" : "Excel"}!`);
  document.getElementById("btn-ft-excel")?.addEventListener("click", () => handleFromTo(false));
  document.getElementById("btn-ft-pdf")?.addEventListener("click", () => handleFromTo(true));
  document.getElementById("btn-emp-excel")?.addEventListener("click", (e) => {
    const uid = e.currentTarget.getAttribute("data-emp-id");
    safeExport(() => {
      const u = usersMap()[uid];
      const recs = state.attendance.filter((r) => r.userId === uid && (r.date || "").startsWith(state.selectedMonth));
      exportAttendanceExcel({ title: u?.fullName, fileName: `AttendPro_${u?.employeeCode || "Emp"}_${state.selectedMonth}`, records: recs, usersMap: usersMap() });
    }, "Downloaded Employee Excel!");
  });
  document.getElementById("btn-emp-pdf")?.addEventListener("click", (e) => {
    const uid = e.currentTarget.getAttribute("data-emp-id");
    safeExport(() => {
      const u = usersMap()[uid];
      const recs = state.attendance.filter((r) => r.userId === uid && (r.date || "").startsWith(state.selectedMonth));
      exportAttendancePdf({ companyName: state.office.companyName, title: `Attendance: ${u?.fullName}`, subtitle: `${u?.employeeCode} • ${state.selectedMonth}`, fileName: `AttendPro_${u?.employeeCode || "Emp"}_${state.selectedMonth}`, records: recs, usersMap: usersMap() });
    }, "Downloaded Employee PDF!");
  });

  // Holidays
  document.getElementById("holiday-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const dt = document.getElementById("hol-date").value;
    const nm = document.getElementById("hol-name").value.trim();
    if (!dt || !nm) return;
    await saveHoliday(dt, nm);
    showToast(`Holiday "${nm}" added!`);
  });
  document.getElementById("btn-add-sundays")?.addEventListener("click", async () => {
    const [yr, mo] = state.selectedMonth.split("-").map(Number);
    const maxDay = new Date(yr, mo, 0).getDate();
    let count = 0;
    for (let d = 1; d <= maxDay; d++) {
      if (new Date(yr, mo - 1, d).getDay() === 0) {
        const ds = `${yr}-${String(mo).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
        await saveHoliday(ds, "Sunday Weekly Off");
        count++;
      }
    }
    showToast(`Added all ${count} Sundays for ${formatMonthLabel(state.selectedMonth)}!`);
  });
  document.querySelectorAll("[data-del-hol]").forEach((el) => {
    el.addEventListener("click", async () => {
      await removeHoliday(el.getAttribute("data-del-hol"));
      showToast("Holiday removed.");
    });
  });

  // WFH Decisions
  document.querySelectorAll("[data-wfh-tab]").forEach((el) => {
    el.addEventListener("click", () => { state.wfhTab = el.getAttribute("data-wfh-tab"); render(); });
  });
  document.querySelectorAll("[data-wfh-decide]").forEach((el) => {
    el.addEventListener("click", async () => {
      const rec = state.attendance.find((r) => r.id === el.getAttribute("data-wfh-decide"));
      const approve = el.getAttribute("data-approve") === "1";
      if (!rec) return;
      const remark = prompt(approve ? "Approval remark (optional):" : "Rejection reason (optional):", approve ? "Approved" : "Rejected");
      if (remark === null) return;
      await saveAttendanceRecord({
        ...rec,
        status: approve ? "PRESENT_WFH" : "WFH_REJECTED",
        approvedByUserId: user.id,
        approvedByName: user.fullName,
        approvalRemark: remark || (approve ? "Approved" : "Rejected"),
        approvalTime: currentHHmm()
      });
      showToast(approve ? "WFH Approved! Employee marked Present." : "WFH Request Rejected.");
    });
  });

  // Leaves
  document.querySelectorAll("[data-lv-tab]").forEach((el) => {
    el.addEventListener("click", () => { state.leaveTab = el.getAttribute("data-lv-tab"); render(); });
  });
  document.getElementById("btn-apply-leave")?.addEventListener("click", () => {
    openModal(`
      <form id="lv-modal-form" class="stack">
        <div class="bold" style="font-size:17px">📝 Apply for Leave</div>
        <div class="grid-2">
          <div class="field"><label>From Date</label><input id="lv-from" type="date" class="input" value="${todayDate()}" required /></div>
          <div class="field"><label>To Date</label><input id="lv-to" type="date" class="input" value="${todayDate()}" required /></div>
        </div>
        <div class="field"><label>Leave Type</label>
          <select id="lv-type" class="input"><option>Casual Leave</option><option>Sick Leave</option><option>Earned Leave</option><option>Emergency</option></select>
        </div>
        <div class="field"><label>Reason *</label><textarea id="lv-reason" class="input" required></textarea></div>
        <div class="grid-2"><button type="button" id="m-cancel" class="btn btn-outline-primary">Cancel</button><button type="submit" class="btn btn-primary">Submit</button></div>
      </form>
    `, () => {
      document.getElementById("m-cancel").onclick = closeModal;
      document.getElementById("lv-modal-form").onsubmit = async (e) => {
        e.preventDefault();
        await saveLeaveRequest({
          userId: user.id,
          fromDate: document.getElementById("lv-from").value,
          toDate: document.getElementById("lv-to").value,
          leaveType: document.getElementById("lv-type").value,
          reason: document.getElementById("lv-reason").value.trim(),
          status: "PENDING"
        });
        closeModal();
        showToast("Leave request submitted!");
      };
    });
  });
  document.querySelectorAll("[data-lv-decide]").forEach((el) => {
    el.addEventListener("click", async () => {
      const req = state.leaves.find((r) => r.id === el.getAttribute("data-lv-decide"));
      const approve = el.getAttribute("data-approve") === "1";
      if (!req) return;
      await saveLeaveRequest({ ...req, status: approve ? "APPROVED" : "REJECTED", reviewedByName: user.fullName, reviewRemark: approve ? "Approved" : "Rejected" });
      if (approve) {
        let cur = req.fromDate;
        for (let i = 0; i < 31 && cur <= req.toDate; i++) {
          await saveAttendanceRecord({
            id: `att_${req.userId}_${cur}`,
            userId: req.userId,
            date: cur,
            status: "ON_LEAVE",
            workMode: "LEAVE",
            approvedByUserId: user.id,
            approvedByName: user.fullName,
            approvalRemark: req.leaveType
          });
          cur = shiftDate(cur, 1);
        }
      }
      showToast(approve ? "Leave approved & marked on sheet!" : "Leave rejected.");
    });
  });

  // Salary Advances
  document.getElementById("btn-req-advance")?.addEventListener("click", () => {
    openModal(`
      <form id="adv-modal-form" class="stack">
        <div class="bold" style="font-size:17px">💰 Request Salary Advance</div>
        <div class="field"><label>Amount (₹) *</label><input id="adv-amt" type="number" class="input" min="1" required /></div>
        <div class="field"><label>Reason *</label><textarea id="adv-reason" class="input" required></textarea></div>
        <div class="grid-2"><button type="button" id="m-cancel" class="btn btn-outline-primary">Cancel</button><button type="submit" class="btn btn-primary">Submit</button></div>
      </form>
    `, () => {
      document.getElementById("m-cancel").onclick = closeModal;
      document.getElementById("adv-modal-form").onsubmit = async (e) => {
        e.preventDefault();
        await saveSalaryAdvance({
          userId: user.id,
          amount: Number(document.getElementById("adv-amt").value),
          requestDate: todayDate(),
          reason: document.getElementById("adv-reason").value.trim(),
          status: "PENDING"
        });
        closeModal();
        showToast("Salary advance request submitted!");
      };
    });
  });
  document.querySelectorAll("[data-adv-decide]").forEach((el) => {
    el.addEventListener("click", async () => {
      const req = state.advances.find((r) => r.id === el.getAttribute("data-adv-decide"));
      const st = el.getAttribute("data-st");
      if (!req) return;
      await saveSalaryAdvance({ ...req, status: st, reviewedByName: user.fullName, reviewRemark: `Marked ${st}` });
      showToast(`Salary advance updated to ${st}!`);
    });
  });

  // Missed Punch
  document.getElementById("btn-report-missed")?.addEventListener("click", () => {
    openModal(`
      <form id="mp-modal-form" class="stack">
        <div class="bold" style="font-size:17px">⚠️ Report Missed Punch</div>
        <div class="field"><label>Date</label><input id="mp-m-date" type="date" class="input" value="${todayDate()}" required /></div>
        <div class="grid-2">
          <div class="field"><label>IN (HH:mm)</label><input id="mp-m-in" class="input" value="09:30" required /></div>
          <div class="field"><label>OUT (HH:mm)</label><input id="mp-m-out" class="input" value="18:30" required /></div>
        </div>
        <div class="field"><label>Reason *</label><textarea id="mp-m-reason" class="input" required></textarea></div>
        <div class="grid-2"><button type="button" id="m-cancel" class="btn btn-outline-primary">Cancel</button><button type="submit" class="btn btn-primary">Submit</button></div>
      </form>
    `, () => {
      document.getElementById("m-cancel").onclick = closeModal;
      document.getElementById("mp-modal-form").onsubmit = async (e) => {
        e.preventDefault();
        await saveMissedPunch({
          userId: user.id,
          date: document.getElementById("mp-m-date").value,
          requestedInTime: document.getElementById("mp-m-in").value.trim(),
          requestedOutTime: document.getElementById("mp-m-out").value.trim(),
          reason: document.getElementById("mp-m-reason").value.trim(),
          status: "PENDING"
        });
        closeModal();
        showToast("Missed punch request sent!");
      };
    });
  });
  document.querySelectorAll("[data-mp-decide]").forEach((el) => {
    el.addEventListener("click", async () => {
      const req = state.missed.find((r) => r.id === el.getAttribute("data-mp-decide"));
      const approve = el.getAttribute("data-approve") === "1";
      if (!req) return;
      await saveMissedPunch({ ...req, status: approve ? "APPROVED" : "REJECTED", reviewedByName: user.fullName, reviewRemark: approve ? "Approved & corrected" : "Rejected" });
      if (approve) {
        await saveAdminOverride(user, req.userId, req.date, "PRESENT_OFFICE", req.requestedInTime, req.requestedOutTime, "Missed Punch Approved");
      }
      showToast(approve ? "Missed punch approved & attendance updated!" : "Missed punch rejected.");
    });
  });

  // Settings
  document.getElementById("set-radius")?.addEventListener("input", (e) => {
    const lbl = document.getElementById("rad-val");
    if (lbl) lbl.textContent = e.target.value;
  });
  document.getElementById("btn-capture-office-gps")?.addEventListener("click", () => {
    fetchLiveGps((pos) => {
      state.office = {
        ...state.office,
        latitude: Number(pos.latitude.toFixed(6)),
        longitude: Number(pos.longitude.toFixed(6))
      };
      showToast("Current phone GPS captured! Tap Save Settings.");
    });
  });
  document.getElementById("office-settings-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await saveOfficeConfig({
      ...state.office,
      companyName: document.getElementById("set-company").value.trim() || "AttendPro",
      officeName: document.getElementById("set-office").value.trim() || "Head Office",
      officeAddress: document.getElementById("set-addr").value.trim(),
      latitude: Number(document.getElementById("set-lat").value) || state.office.latitude,
      longitude: Number(document.getElementById("set-lng").value) || state.office.longitude,
      radiusMeters: Number(document.getElementById("set-radius").value) || 100,
      shiftStartTime: document.getElementById("set-start").value.trim() || "09:30",
      shiftEndTime: document.getElementById("set-end").value.trim() || "18:30",
      lateGraceMinutes: Number(document.getElementById("set-grace").value) || 15,
      requireFingerprint: document.getElementById("set-fp").checked,
      enforceDeviceLock: document.getElementById("set-devlock").checked,
      requireWfhReason: document.getElementById("set-wfhreq").checked
    });
    showToast("Office GPS & Security Settings saved live!");
  });
  document.getElementById("btn-open-activate")?.addEventListener("click", () => {
    const key = prompt("Enter Full License Activation Key:");
    if (key) activateLicenseKey(key);
  });
  document.getElementById("btn-force-refresh")?.addEventListener("click", async () => {
    if ("caches" in window) {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
    }
    window.location.reload(true);
  });
  document.getElementById("btn-clear-all-data")?.addEventListener("click", async () => {
    if (!confirm(`Clear ALL employees (except ${user.email}), attendance, holidays, leaves & advances from cloud?`)) return;
    const cnt = await clearAllDataExceptAdmin(user.id);
    showToast(`Cleared ${cnt} records! Ready for fresh entries.`);
  });
  document.getElementById("btn-clear-logs")?.addEventListener("click", async () => {
    if (!confirm("Clear all attendance & missed punch logs while keeping your staff directory?")) return;
    const cnt = await clearAttendanceLogsOnly();
    showToast(`Cleared ${cnt} attendance records!`);
  });
}

// ─── Modals (Add/Edit User, QR Card, Export Center, Admin Override) ─────────
function openUserEditorModal(existing) {
  const managers = state.users.filter((u) => u.role === "ADMIN" || u.role === "MANAGER");
  openModal(`
    <form id="user-ed-form" class="stack">
      <div class="bold" style="font-size:17px">${existing ? `Edit ${esc(existing.fullName)}` : "Add New Employee / Manager"}</div>
      <div class="field"><label>Full Name *</label><input id="ue-name" class="input" value="${esc(existing?.fullName || "")}" required /></div>
      <div class="grid-2">
        <div class="field"><label>Emp Code *</label><input id="ue-code" class="input" value="${esc(existing?.employeeCode || nextEmployeeCode())}" required /></div>
        <div class="field"><label>Department *</label><input id="ue-dept" class="input" value="${esc(existing?.department || "Operations")}" required /></div>
      </div>
      <div class="field"><label>Designation</label><input id="ue-desig" class="input" value="${esc(existing?.designation || "Staff")}" /></div>
      <div class="field"><label>Email / Login ID *</label><input id="ue-email" class="input" value="${esc(existing?.email || "")}" required /></div>
      <div class="grid-2">
        <div class="field"><label>Password *</label><input id="ue-pwd" class="input" value="${esc(existing?.password || "emp123")}" required /></div>
        <div class="field"><label>Phone (WhatsApp)</label><input id="ue-phone" class="input" value="${esc(existing?.phone || "+91 ")}" /></div>
      </div>
      <div class="grid-2">
        <div class="field"><label>Role</label>
          <select id="ue-role" class="input">
            <option value="EMPLOYEE" ${existing?.role === "EMPLOYEE" || !existing ? "selected" : ""}>Employee</option>
            <option value="MANAGER" ${existing?.role === "MANAGER" ? "selected" : ""}>Manager</option>
            <option value="ADMIN" ${existing?.role === "ADMIN" ? "selected" : ""}>Admin</option>
          </select>
        </div>
        <div class="field"><label>Reporting Manager</label>
          <select id="ue-mgr" class="input">
            <option value="">Direct Admin</option>
            ${managers.filter((m) => m.id !== existing?.id).map((m) => `<option value="${m.id}" ${existing?.managerId === m.id ? "selected" : ""}>${esc(m.fullName)} (${m.role})</option>`).join("")}
          </select>
        </div>
      </div>
      <div class="grid-2">
        <div class="field"><label>Shift Start</label><input id="ue-start" class="input" value="${esc(existing?.shiftStart || "09:30")}" /></div>
        <div class="field"><label>Shift End</label><input id="ue-end" class="input" value="${esc(existing?.shiftEnd || "18:30")}" /></div>
      </div>
      <div class="grid-2">
        <button type="button" id="m-cancel" class="btn btn-outline-primary">Cancel</button>
        <button type="submit" class="btn btn-primary">${existing ? "Save Changes" : "Create Staff"}</button>
      </div>
    </form>
  `, () => {
    document.getElementById("m-cancel").onclick = closeModal;
    document.getElementById("user-ed-form").onsubmit = async (e) => {
      e.preventDefault();
      const saved = await saveUser({
        id: existing?.id || "",
        employeeCode: document.getElementById("ue-code").value,
        fullName: document.getElementById("ue-name").value,
        email: document.getElementById("ue-email").value,
        password: document.getElementById("ue-pwd").value,
        department: document.getElementById("ue-dept").value,
        designation: document.getElementById("ue-desig").value,
        phone: document.getElementById("ue-phone").value,
        role: document.getElementById("ue-role").value,
        managerId: document.getElementById("ue-mgr").value || null,
        shiftStart: document.getElementById("ue-start").value,
        shiftEnd: document.getElementById("ue-end").value,
        isActive: existing ? existing.isActive !== false : true,
        joinedDate: existing?.joinedDate || todayDate(),
        registeredDeviceId: existing?.registeredDeviceId || null
      });
      closeModal();
      showToast(`Saved ${saved.fullName} live to cloud!`);
      if (!existing) {
        // Immediately offer 1-tap WhatsApp share with direct HTTPS App Link!
        openModal(`
          <div class="stack">
            <div class="bold" style="font-size:17px;color:var(--green)">✅ Staff Account Created!</div>
            <div class="small sec">Share login & direct iPhone/Android app link on WhatsApp:</div>
            <div class="card green stack" style="gap:4px">
              <div class="small bold">${esc(saved.fullName)} (${esc(saved.role)})</div>
              <div class="small">ID: <b>${esc(saved.employeeCode)}</b></div>
              <div class="small">Email: <b>${esc(saved.email)}</b></div>
              <div class="small">Password: <b>${esc(saved.password)}</b></div>
            </div>
            <div class="grid-2">
              <button id="m-done" class="btn btn-outline-primary">Done</button>
              <button id="m-wa-now" class="btn btn-green">Share on WhatsApp</button>
            </div>
          </div>
        `, () => {
          document.getElementById("m-done").onclick = closeModal;
          document.getElementById("m-wa-now").onclick = () => { shareEmployeeOnWhatsApp(saved); closeModal(); };
        });
      }
    };
  });
}

function openQrModal(emp) {
  openModal(`
    <div class="stack center" style="align-items:center">
      <div class="xs bold" style="color:var(--primary)">${esc(state.office.companyName)}</div>
      <div class="bold" style="font-size:18px">Employee Digital QR ID</div>
      <div id="qr-target" style="padding:14px;background:#FFF;border:1.5px solid var(--primary-border);border-radius:14px"></div>
      <div class="bold" style="font-size:16px">${esc(emp.fullName)}</div>
      <div class="xs sec">${esc(emp.employeeCode)} • ${esc(emp.designation)} • ${esc(emp.department)}</div>
      <button id="m-close" class="btn btn-primary btn-full">Close</button>
    </div>
  `, () => {
    document.getElementById("m-close").onclick = closeModal;
    if (window.QRCode) {
      new window.QRCode(document.getElementById("qr-target"), {
        text: `ATTENDPRO|${emp.employeeCode}|${emp.fullName}|${emp.department}`,
        width: 190,
        height: 190,
        colorDark: "#0F172A",
        colorLight: "#FFFFFF"
      });
    }
  });
}

function openExportCenterModal() {
  const depts = [...new Set(state.users.map((u) => u.department || "General"))];
  openModal(`
    <div class="stack">
      <div class="bold" style="font-size:17px">📥 Category Export Center (${formatMonthLabel(state.selectedMonth)})</div>
      <div class="field">
        <label>1. Category</label>
        <select id="ex-cat" class="input">
          <option value="ALL">All Company</option>
          <option value="DEPT">By Department</option>
          <option value="ROLE">By Role</option>
          <option value="STATUS">By Attendance Status</option>
          <option value="EMP">Single Employee</option>
        </select>
      </div>
      <div id="ex-sub-wrap" class="field" style="display:none"></div>
      <div class="grid-2">
        <button id="ex-xlsx" class="btn btn-green">📊 Excel (.xlsx)</button>
        <button id="ex-pdf" class="btn btn-red">📄 PDF (.pdf)</button>
      </div>
      <button id="m-close" class="btn btn-outline-primary btn-sm">Close</button>
    </div>
  `, () => {
    document.getElementById("m-close").onclick = closeModal;
    const catEl = document.getElementById("ex-cat");
    const subWrap = document.getElementById("ex-sub-wrap");

    function updateSub() {
      const cat = catEl.value;
      if (cat === "ALL") { subWrap.style.display = "none"; subWrap.innerHTML = ""; return; }
      subWrap.style.display = "flex";
      if (cat === "DEPT") {
        subWrap.innerHTML = `<label>Department</label><select id="ex-sub" class="input">${depts.map((d) => `<option>${esc(d)}</option>`).join("")}</select>`;
      } else if (cat === "ROLE") {
        subWrap.innerHTML = `<label>Role</label><select id="ex-sub" class="input"><option>EMPLOYEE</option><option>MANAGER</option><option>ADMIN</option></select>`;
      } else if (cat === "STATUS") {
        subWrap.innerHTML = `<label>Status</label><select id="ex-sub" class="input">
          <option value="PRESENT_OFFICE">Office Present Only</option>
          <option value="PRESENT_WFH">WFH Approved Only</option>
          <option value="WFH_PENDING">WFH Pending Only</option>
          <option value="LATE">Late Arrivals Only</option>
          <option value="ON_LEAVE">On Leave Only</option>
          <option value="ABSENT">Absent / Rejected Only</option>
        </select>`;
      } else if (cat === "EMP") {
        subWrap.innerHTML = `<label>Employee</label><select id="ex-sub" class="input">${state.users.map((u) => `<option value="${u.id}">${esc(u.employeeCode)} - ${esc(u.fullName)}</option>`).join("")}</select>`;
      }
    }
    catEl.onchange = updateSub;

    function run(isPdf) {
      const cat = catEl.value;
      const sub = document.getElementById("ex-sub")?.value || "";
      const uMap = usersMap();
      let recs = state.attendance.filter((r) => (r.date || "").startsWith(state.selectedMonth));
      if (cat === "DEPT") recs = recs.filter((r) => (uMap[r.userId]?.department || "") === sub);
      if (cat === "ROLE") recs = recs.filter((r) => uMap[r.userId]?.role === sub);
      if (cat === "EMP") recs = recs.filter((r) => r.userId === sub);
      if (cat === "STATUS") {
        recs = sub === "LATE" ? recs.filter((r) => r.isLate)
          : sub === "ABSENT" ? recs.filter((r) => r.status === "ABSENT" || r.status === "WFH_REJECTED")
            : recs.filter((r) => r.status === sub);
      }
      const tag = `${cat}_${sub || "All"}`.replace(/[^A-Za-z0-9]+/g, "_");
      const fn = `AttendPro_${tag}_${state.selectedMonth}`;
      if (isPdf) {
        exportAttendancePdf({ companyName: state.office.companyName, title: `Report (${cat}${sub ? ": " + sub : ""})`, subtitle: formatMonthLabel(state.selectedMonth), fileName: fn, records: recs, usersMap: uMap });
      } else {
        exportAttendanceExcel({ title: fn, fileName: fn, records: recs, usersMap: uMap });
      }
      closeModal();
      showToast(`Exported ${isPdf ? "PDF" : "Excel"} report!`);
    }
    document.getElementById("ex-xlsx").onclick = () => run(false);
    document.getElementById("ex-pdf").onclick = () => run(true);
  });
}

async function saveAdminOverride(admin, targetUserId, date, status, inT, outT, remark) {
  const existing = state.attendance.find((r) => r.userId === targetUserId && r.date === date);
  const clearTime = status === "ABSENT" || status === "ON_LEAVE";
  const inTime = clearTime ? null : (inT || "09:30");
  const outTime = clearTime ? null : (outT || null);
  const workMins = (!clearTime && parseMins(inTime) != null && parseMins(outTime) != null)
    ? Math.max(0, parseMins(outTime) - parseMins(inTime))
    : status === "HALF_DAY" ? 240 : 0;
  const emp = usersMap()[targetUserId];
  const { isLate, lateMinutes } = !clearTime && inTime
    ? computeLate(inTime, emp?.shiftStart || state.office.shiftStartTime, state.office.lateGraceMinutes)
    : { isLate: false, lateMinutes: 0 };

  await saveAttendanceRecord({
    id: existing?.id || `att_${targetUserId}_${date}`,
    userId: targetUserId,
    date,
    status,
    workMode: status.includes("WFH") ? "WFH" : "ADMIN_OVERRIDE",
    checkInTime: inTime,
    checkOutTime: outTime,
    workingMinutes: workMins,
    isLate, lateMinutes,
    approvedByUserId: admin.id,
    approvedByName: `${admin.fullName} (Admin)`,
    approvalRemark: remark || "Updated by Admin",
    approvalTime: currentHHmm()
  });
}

function openAdminOverrideModal(admin, targetUserId, date) {
  const existing = state.attendance.find((r) => r.userId === targetUserId && r.date === date);
  openModal(`
    <form id="ov-form" class="stack">
      <div class="bold" style="font-size:17px">✏️ Admin Attendance Override (${date})</div>
      <div class="field"><label>Status</label>
        <select id="ov-st" class="input">
          ${["PRESENT_OFFICE", "PRESENT_WFH", "HALF_DAY", "ON_LEAVE", "ABSENT"].map((s) => `<option value="${s}" ${existing?.status === s ? "selected" : ""}>${statusLabel(s)}</option>`).join("")}
        </select>
      </div>
      <div class="grid-2">
        <div class="field"><label>Check-In</label><input id="ov-in" class="input" value="${esc(existing?.checkInTime || "09:30")}" /></div>
        <div class="field"><label>Check-Out</label><input id="ov-out" class="input" value="${esc(existing?.checkOutTime || "18:30")}" /></div>
      </div>
      <div class="field"><label>Admin Remark</label><input id="ov-rem" class="input" value="${esc(existing?.approvalRemark || "")}" placeholder="Manual update by Admin" /></div>
      <div class="grid-2"><button type="button" id="m-cancel" class="btn btn-outline-primary">Cancel</button><button type="submit" class="btn btn-primary">Save</button></div>
    </form>
  `, () => {
    document.getElementById("m-cancel").onclick = closeModal;
    document.getElementById("ov-form").onsubmit = async (e) => {
      e.preventDefault();
      await saveAdminOverride(admin, targetUserId, date, document.getElementById("ov-st").value, document.getElementById("ov-in").value, document.getElementById("ov-out").value, document.getElementById("ov-rem").value);
      closeModal();
      showToast(`Updated attendance for ${date}!`);
    };
  });
}

// ─── Bootstrap PWA & Service Worker ─────────────────────────────────────────
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  state.deferredInstallPrompt = e;
  render();
});

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}

async function boot() {
  try {
    const { office, users } = await fetchUsersAndOfficeFresh();
    state.office = office;
    state.users = users;
  } catch (_) {
    // Offline start fallback
  }

  state.booted = true;
  const user = getCurrentUser();
  if (user) {
    state.activeScreen = user.role === "ADMIN" ? "dashboard" : "checkin";
    startRealtimeSync();
    if (user.role !== "ADMIN") fetchLiveGps();
  }
  render();
}

boot();
