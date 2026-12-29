/* ============================================================================
   RS Construction — Employee Mobile & Laptop PWA
   - Works via Firebase RTDB Zero-Storage Relay (Firebase Hosting URL)
     OR directly on Same-WiFi LAN (/employee-app).
   - Strictly restricts tabs, views & actions to Admin-assigned User Pages.
   ============================================================================ */

const LS_RTDB = "rs_pwa_rtdb_url_v1";
const LS_QUEUE = "rs_pwa_offline_queue_v1";
const LS_SESSION = "rs_pwa_session_v2";
const SS_SESSION = "rs_pwa_session_v1";

function getSavedSession() {
  const raw = localStorage.getItem(LS_SESSION) || sessionStorage.getItem(SS_SESSION);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function setSavedSession(sess) {
  const raw = JSON.stringify(sess);
  localStorage.setItem(LS_SESSION, raw);
  sessionStorage.setItem(SS_SESSION, raw);
}

function clearSavedSession() {
  localStorage.removeItem(LS_SESSION);
  sessionStorage.removeItem(SS_SESSION);
}

const MODULE_META = {
  dashboard: { label: "📊 Dashboard", title: "RS Construction" },
  plant: { label: "🧱 1. ईंट प्लान्ट (VR)", title: "VR Construction" },
  labour: { label: "👷 2. लेबर A/P", title: "RS Construction" },
  daily_expense: { label: "💸 3. खर्चा (JCB)", title: "RS Construction" },
  transport: { label: "🚛 4. गाडी हिसाब", title: "RS Construction" },
  mada_side: { label: "📒 5. Mada साइड", title: "RS Construction" },
};

let appSession = null;
let currentBundle = null;
let activeTab = "";
let deferredPrompt = null;
let isRefreshing = false;
let isMutating = false;
let lastRefreshAt = 0;
let autoSyncTimer = null;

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
    b.textContent = "✓ 24x7 Cloud Sync Ready — Admin PC on ya off dono me login karega";
    b.classList.remove("hidden");
  } else {
    b.textContent = "⚠ Firebase RTDB URL set nahi hai. Admin ke share kiye gaye full link se kholen ya ⚙ Firebase Connection me URL dalein.";
    b.classList.remove("hidden");
  }
}

async function rtdbFetch(path, method = "GET", body = null) {
  const base = getRtdbUrl();
  if (!base) throw new Error("Firebase RTDB URL configured nahi hai.");
  let url = `${base}/rs_relay/${path.replace(/^\/+/, "")}.json`;
  if (method === "GET") {
    url += (url.includes("?") ? "&" : "?") + `t=${Date.now()}`;
  }
  const opts = {
    method,
    cache: "no-store",
    headers: { Accept: "application/json" },
  };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`Firebase HTTP ${res.status}`);
  const txt = await res.text();
  return txt ? JSON.parse(txt) : null;
}

async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(text);
  if (window.crypto && window.crypto.subtle) {
    const buf = await window.crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  // Compact pure-JS SHA-256 fallback for non-HTTPS contexts
  const K = [
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
  ];
  const H = [0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
  const l = bytes.length * 8;
  const padded = new Uint8Array(((bytes.length + 9 + 63) >> 6) << 6);
  padded.set(bytes);
  padded[bytes.length] = 0x80;
  new DataView(padded.buffer).setUint32(padded.length - 4, l >>> 0, false);
  const w = new Int32Array(64);
  const rrot = (v, n) => (v >>> n) | (v << (32 - n));
  for (let i = 0; i < padded.length; i += 64) {
    const dv = new DataView(padded.buffer, i, 64);
    for (let j = 0; j < 16; j++) w[j] = dv.getInt32(j * 4, false);
    for (let j = 16; j < 64; j++) {
      const s0 = rrot(w[j - 15], 7) ^ rrot(w[j - 15], 18) ^ (w[j - 15] >>> 3);
      const s1 = rrot(w[j - 2], 17) ^ rrot(w[j - 2], 19) ^ (w[j - 2] >>> 10);
      w[j] = (w[j - 16] + s0 + w[j - 7] + s1) | 0;
    }
    let [a, b, c, d, e, f, g, h] = H;
    for (let j = 0; j < 64; j++) {
      const S1 = rrot(e, 6) ^ rrot(e, 11) ^ rrot(e, 25);
      const ch = (e & f) ^ (~e & g);
      const t1 = (h + S1 + ch + K[j] + w[j]) | 0;
      const S0 = rrot(a, 2) ^ rrot(a, 13) ^ rrot(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) | 0;
      h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
    }
    [a, b, c, d, e, f, g, h].forEach((v, idx) => { H[idx] = (H[idx] + v) | 0; });
  }
  return H.map((v) => (v >>> 0).toString(16).padStart(8, "0")).join("");
}

async function isPcLikelyOnline() {
  if (isLocalFlaskHost()) return true;
  if (!getRtdbUrl()) return false;
  try {
    const st = await Promise.race([
      rtdbFetch("status", "GET"),
      new Promise((_, rej) => setTimeout(() => rej(new Error("TIMEOUT")), 3000)),
    ]);
    if (!st || !st._ts) return false;
    const age = Math.floor(Date.now() / 1000) - Number(st._ts);
    return age >= -120 && age <= 60;
  } catch {
    return false;
  }
}

function stableIdFromTx(txKey) {
  if (!txKey) return Date.now();
  let h = 2166136261;
  const s = String(txKey);
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return 100000000 + (Math.abs(h >>> 0) % 900000000);
}

function pendingTag(r) {
  return r && r._pending ? `<span class="badge b-amber" style="font-size:10px; margin-left:4px;" title="Admin PC on hote hi automatically laptop DB me sync ho jayega">⏳ Pending</span>` : "";
}

async function fetchSnapshotBundle(userRec) {
  const allowed = userRec.allowed_pages || [];
  const mods = {};
  let cloudQueue = null;
  await Promise.all([
    ...allowed.map(async (m) => {
      try {
        const snap = await rtdbFetch(`snapshots/${m}`, "GET");
        if (snap) mods[m] = snap;
      } catch {}
    }),
    rtdbFetch("queue", "GET").then((q) => { cloudQueue = q; }).catch(() => {}),
  ]);
  const bundle = {
    ok: true,
    pcOffline: true,
    pendingCloudCount: 0,
    user: {
      id: userRec.id,
      username: userRec.username,
      full_name: userRec.full_name || userRec.username,
      role: userRec.role,
      allowed_pages: allowed,
      token: userRec.token,
    },
    biz: userRec.biz || { business_name: "RS Construction", plant_business_name: "VR Construction" },
    date: todayISO(),
    modules: mods,
  };
  applyQueueOverlayToBundle(bundle, cloudQueue);
  return bundle;
}

async function cloudOfflineLogin(username, password) {
  const key = username.trim().toLowerCase();
  const rec = await rtdbFetch(`staff_dir/${encodeURIComponent(key)}`, "GET");
  if (!rec) {
    throw new Error("Admin PC ek baar chalu karke RS Construction open karein taaki aapka Staff ID sync ho jaye.");
  }
  if (!rec.is_active) {
    throw new Error("Aapka Staff ID Admin ne disable kiya hai.");
  }
  if (!rec.pw_digest) {
    throw new Error("Admin ko Staff Access me ja kar aapka Password ek baar Edit/Save karne bolein.");
  }
  const digest = await sha256Hex(`${rec.salt}:${password}`);
  if (digest !== rec.pw_digest) {
    throw new Error("Galat Staff ID ya Password.");
  }
  return await fetchSnapshotBundle(rec);
}

function applyMutationToBundle(bundle, action, body, txKey = null) {
  if (!bundle || !bundle.modules) return;
  const mods = bundle.modules;
  const dash = mods.dashboard || null;
  const num = (v) => Number(v || 0);
  const rowId = body.id ? Number(body.id) : stableIdFromTx(txKey);
  const pending = Boolean(txKey);

  if (action === "plant_add" && mods.plant) {
    mods.plant.entries = mods.plant.entries || [];
    if (mods.plant.entries.some((x) => Number(x.id) === rowId)) return;
    const made = Math.round(num(body.bricks_made));
    const sold = Math.round(num(body.bricks_sold));
    const cemIn = num(body.cement_bags_in);
    const cemUsed = num(body.cement_bags);
    const saleAmt = num(body.sale_amount);
    const costAdd = num(body.labour_charge) + num(body.rakhad_cost) + num(body.cement_cost) + num(body.other_expense);
    const newStock = num(mods.plant.remaining_stock) + made - sold;
    const newCemStock = num(mods.plant.remaining_cement_stock) + cemIn - cemUsed;
    mods.plant.entries = [{
      id: rowId,
      _tx_id: txKey || undefined,
      _pending: pending,
      entry_date: body.entry_date,
      bricks_made: made,
      labour_charge: num(body.labour_charge),
      rakhad_cost: num(body.rakhad_cost),
      bricks_sold: sold,
      sale_amount: saleAmt,
      cement_bags_in: cemIn,
      cement_bags: cemUsed,
      cement_cost: num(body.cement_cost),
      other_expense: num(body.other_expense),
      other_expense_detail: body.other_expense_detail || "",
      remaining_stock: newStock,
      remaining_cement_stock: newCemStock,
      notes: body.notes || "",
    }, ...mods.plant.entries];
    mods.plant.bricks_made_total = num(mods.plant.bricks_made_total) + made;
    mods.plant.bricks_sold_total = num(mods.plant.bricks_sold_total) + sold;
    mods.plant.cement_bags_in_total = num(mods.plant.cement_bags_in_total) + cemIn;
    mods.plant.cement_bags_used_total = num(mods.plant.cement_bags_used_total) + cemUsed;
    mods.plant.remaining_stock = newStock;
    mods.plant.remaining_cement_stock = newCemStock;
    if (dash) {
      dash.remaining_stock = newStock;
      dash.bricks_made_total = num(dash.bricks_made_total) + made;
      dash.bricks_sold_total = num(dash.bricks_sold_total) + sold;
      dash.cement_bags_in_total = num(dash.cement_bags_in_total) + cemIn;
      dash.cement_bags_used_total = num(dash.cement_bags_used_total) + cemUsed;
      dash.remaining_cement_stock = newCemStock;
      dash.plant_sale_total = num(dash.plant_sale_total) + saleAmt;
      dash.plant_cost_total = num(dash.plant_cost_total) + costAdd;
    }
  } else if (action === "plant_edit" && mods.plant) {
    const idx = (mods.plant.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.plant.entries[idx];
      const made = Math.round(num(body.bricks_made));
      const sold = Math.round(num(body.bricks_sold));
      const cemIn = num(body.cement_bags_in);
      const cemUsed = num(body.cement_bags);
      const dMade = made - num(old.bricks_made);
      const dSold = sold - num(old.bricks_sold);
      const dCemIn = cemIn - num(old.cement_bags_in);
      const dCemUsed = cemUsed - num(old.cement_bags);
      const dSale = num(body.sale_amount) - num(old.sale_amount);
      const oldCost = num(old.labour_charge) + num(old.rakhad_cost) + num(old.cement_cost) + num(old.other_expense);
      const newCost = num(body.labour_charge) + num(body.rakhad_cost) + num(body.cement_cost) + num(body.other_expense);
      mods.plant.entries[idx] = {
        ...old,
        _pending: pending || old._pending,
        entry_date: body.entry_date,
        bricks_made: made,
        labour_charge: num(body.labour_charge),
        rakhad_cost: num(body.rakhad_cost),
        bricks_sold: sold,
        sale_amount: num(body.sale_amount),
        cement_bags_in: cemIn,
        cement_bags: cemUsed,
        cement_cost: num(body.cement_cost),
        other_expense: num(body.other_expense),
        other_expense_detail: body.other_expense_detail || "",
        notes: body.notes || "",
      };
      mods.plant.bricks_made_total = num(mods.plant.bricks_made_total) + dMade;
      mods.plant.bricks_sold_total = num(mods.plant.bricks_sold_total) + dSold;
      mods.plant.cement_bags_in_total = num(mods.plant.cement_bags_in_total) + dCemIn;
      mods.plant.cement_bags_used_total = num(mods.plant.cement_bags_used_total) + dCemUsed;
      mods.plant.remaining_stock = num(mods.plant.remaining_stock) + dMade - dSold;
      mods.plant.remaining_cement_stock = num(mods.plant.remaining_cement_stock) + dCemIn - dCemUsed;
      if (dash) {
        dash.remaining_stock = mods.plant.remaining_stock;
        dash.cement_bags_in_total = mods.plant.cement_bags_in_total;
        dash.cement_bags_used_total = mods.plant.cement_bags_used_total;
        dash.remaining_cement_stock = mods.plant.remaining_cement_stock;
        dash.plant_sale_total = num(dash.plant_sale_total) + dSale;
        dash.plant_cost_total = num(dash.plant_cost_total) + (newCost - oldCost);
      }
    }
  } else if (action === "plant_delete" && mods.plant) {
    const idx = (mods.plant.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.plant.entries[idx];
      mods.plant.entries.splice(idx, 1);
      mods.plant.bricks_made_total = num(mods.plant.bricks_made_total) - num(old.bricks_made);
      mods.plant.bricks_sold_total = num(mods.plant.bricks_sold_total) - num(old.bricks_sold);
      mods.plant.cement_bags_in_total = num(mods.plant.cement_bags_in_total) - num(old.cement_bags_in);
      mods.plant.cement_bags_used_total = num(mods.plant.cement_bags_used_total) - num(old.cement_bags);
      mods.plant.remaining_stock = num(mods.plant.remaining_stock) - num(old.bricks_made) + num(old.bricks_sold);
      mods.plant.remaining_cement_stock = num(mods.plant.remaining_cement_stock) - num(old.cement_bags_in) + num(old.cement_bags);
      if (dash) {
        dash.remaining_stock = mods.plant.remaining_stock;
        dash.remaining_cement_stock = mods.plant.remaining_cement_stock;
      }
    }
  } else if (action === "labour_att" && mods.labour) {
    const row = (mods.labour.labours || []).find((l) => Number(l.id) === Number(body.labour_id));
    if (row) {
      const targetViewDate = (document.getElementById("labDate") && document.getElementById("labDate").value) || mods.labour.date || todayISO();
      const sameSnapDate = !body.att_date || body.att_date === (mods.labour.date || todayISO());
      const newWage = body.status === "P" ? num(row.daily_rate) : body.status === "H" ? num(row.daily_rate) / 2 : 0;
      const newAdv = num(body.advance_paid);
      if (sameSnapDate || body.att_date === targetViewDate) {
        const oldWage = sameSnapDate ? num(row.wage_earned) : 0;
        const oldAdv = sameSnapDate ? num(row.advance_paid) : 0;
        const oldSt = sameSnapDate ? (row.att_status || "") : "";
        row.att_status = body.status;
        row.advance_paid = newAdv;
        row.att_notes = body.notes || "";
        row.wage_earned = newWage;
        row._pending = pending;
        if (sameSnapDate) {
          if (oldSt === "P") row.p_days = Math.max(0, num(row.p_days) - 1);
          if (oldSt === "H") row.h_days = Math.max(0, num(row.h_days) - 1);
          if (oldSt === "A") row.a_days = Math.max(0, num(row.a_days) - 1);
        }
        if (body.status === "P") row.p_days = num(row.p_days) + 1;
        if (body.status === "H") row.h_days = num(row.h_days) + 1;
        if (body.status === "A") row.a_days = num(row.a_days) + 1;
        row.total_earned = num(row.total_earned) + (newWage - oldWage);
        row.total_paid = num(row.total_paid) + (newAdv - oldAdv);
        row.balance_due = num(row.total_earned) - num(row.total_paid);
        if (dash) {
          dash.labour_balance_due = num(dash.labour_balance_due) + ((newWage - oldWage) - (newAdv - oldAdv));
        }
      }
    }
  } else if (action === "labour_add" && mods.labour) {
    mods.labour.labours = mods.labour.labours || [];
    if (mods.labour.labours.some((x) => Number(x.id) === rowId)) return;
    mods.labour.labours = [...mods.labour.labours, {
      id: rowId,
      _tx_id: txKey || undefined,
      _pending: pending,
      name: body.name,
      post: body.post || "Labour",
      phone: body.phone || "",
      daily_rate: num(body.daily_rate),
      att_status: "",
      wage_earned: 0,
      advance_paid: 0,
      att_notes: "",
      p_days: 0,
      h_days: 0,
      a_days: 0,
      total_earned: 0,
      total_paid: 0,
      balance_due: 0,
    }];
    if (dash) dash.active_labours = num(dash.active_labours) + 1;
  } else if (action === "labour_edit" && mods.labour) {
    const row = (mods.labour.labours || []).find((l) => Number(l.id) === Number(body.id));
    if (row) {
      row.name = body.name || row.name;
      row.post = body.post || row.post;
      row.phone = body.phone !== undefined ? body.phone : row.phone;
      row.daily_rate = body.daily_rate !== undefined ? num(body.daily_rate) : row.daily_rate;
      row._pending = pending || row._pending;
    }
  } else if (action === "daily_expense_add" && mods.daily_expense) {
    mods.daily_expense.entries = mods.daily_expense.entries || [];
    if (mods.daily_expense.entries.some((x) => Number(x.id) === rowId)) return;
    const amt = num(body.amount);
    const etype = body.entry_type === "Cash IN" ? "Cash IN" : "Expense";
    const itemDet = body.item_detail || (etype === "Cash IN" ? "Cash IN (कैश जमा)" : "");
    mods.daily_expense.entries = [{
      id: rowId,
      _tx_id: txKey || undefined,
      _pending: pending,
      exp_date: body.exp_date,
      entry_type: etype,
      item_detail: itemDet,
      amount: amt,
      payment_mode: body.payment_mode || "Cash",
      notes: body.notes || "",
    }, ...mods.daily_expense.entries];
    if (etype === "Cash IN") {
      mods.daily_expense.cash_in_total = num(mods.daily_expense.cash_in_total) + amt;
      if (dash) dash.daily_cash_in = num(dash.daily_cash_in) + amt;
    } else {
      mods.daily_expense.expense_total = num(mods.daily_expense.expense_total !== undefined ? mods.daily_expense.expense_total : mods.daily_expense.recent_total) + amt;
      mods.daily_expense.recent_total = mods.daily_expense.expense_total;
      if (/jcb|जेसीबी/i.test(itemDet)) {
        mods.daily_expense.recent_jcb_total = num(mods.daily_expense.recent_jcb_total) + amt;
      }
      if (dash && body.exp_date === (bundle.date || todayISO())) {
        dash.daily_expense_today = num(dash.daily_expense_today) + amt;
      }
    }
    mods.daily_expense.cash_balance = num(mods.daily_expense.cash_in_total) - num(mods.daily_expense.expense_total !== undefined ? mods.daily_expense.expense_total : mods.daily_expense.recent_total);
    if (dash) dash.daily_cash_balance = mods.daily_expense.cash_balance;
  } else if (action === "daily_expense_edit" && mods.daily_expense) {
    const idx = (mods.daily_expense.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.daily_expense.entries[idx];
      const oldType = old.entry_type === "Cash IN" ? "Cash IN" : "Expense";
      const newType = body.entry_type === "Cash IN" ? "Cash IN" : "Expense";
      const oldAmt = num(old.amount);
      const newAmt = num(body.amount);
      if (oldType === "Cash IN") mods.daily_expense.cash_in_total = num(mods.daily_expense.cash_in_total) - oldAmt;
      else mods.daily_expense.expense_total = num(mods.daily_expense.expense_total !== undefined ? mods.daily_expense.expense_total : mods.daily_expense.recent_total) - oldAmt;
      if (newType === "Cash IN") mods.daily_expense.cash_in_total = num(mods.daily_expense.cash_in_total) + newAmt;
      else mods.daily_expense.expense_total = num(mods.daily_expense.expense_total !== undefined ? mods.daily_expense.expense_total : mods.daily_expense.recent_total) + newAmt;
      mods.daily_expense.recent_total = mods.daily_expense.expense_total;
      mods.daily_expense.cash_balance = num(mods.daily_expense.cash_in_total) - num(mods.daily_expense.expense_total);
      mods.daily_expense.entries[idx] = {
        ...old,
        _pending: pending || old._pending,
        exp_date: body.exp_date,
        entry_type: newType,
        item_detail: body.item_detail || (newType === "Cash IN" ? "Cash IN (कैश जमा)" : ""),
        amount: newAmt,
        payment_mode: body.payment_mode || "Cash",
        notes: body.notes || "",
      };
      if (dash) {
        dash.daily_cash_in = mods.daily_expense.cash_in_total;
        dash.daily_cash_balance = mods.daily_expense.cash_balance;
      }
    }
  } else if (action === "daily_expense_delete" && mods.daily_expense) {
    const idx = (mods.daily_expense.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.daily_expense.entries[idx];
      mods.daily_expense.entries.splice(idx, 1);
      if (old.entry_type === "Cash IN") mods.daily_expense.cash_in_total = num(mods.daily_expense.cash_in_total) - num(old.amount);
      else mods.daily_expense.expense_total = num(mods.daily_expense.expense_total !== undefined ? mods.daily_expense.expense_total : mods.daily_expense.recent_total) - num(old.amount);
      mods.daily_expense.recent_total = mods.daily_expense.expense_total;
      mods.daily_expense.cash_balance = num(mods.daily_expense.cash_in_total) - num(mods.daily_expense.expense_total);
      if (dash) dash.daily_cash_balance = mods.daily_expense.cash_balance;
    }
  } else if (action === "transport_add" && mods.transport) {
    mods.transport.entries = mods.transport.entries || [];
    if (mods.transport.entries.some((x) => Number(x.id) === rowId)) return;
    const diesel = num(body.diesel_expense);
    const bhada = num(body.bhada_amount);
    const net = bhada - diesel;
    mods.transport.entries = [{
      id: rowId,
      _tx_id: txKey || undefined,
      _pending: pending,
      trip_date: body.trip_date,
      vehicle_name: body.vehicle_name,
      vehicle_no: body.vehicle_no || "",
      diesel_expense: diesel,
      bhada_amount: bhada,
      net_saving: net,
      notes: body.notes || "",
    }, ...mods.transport.entries];
    mods.transport.recent_bhada = num(mods.transport.recent_bhada) + bhada;
    mods.transport.recent_diesel = num(mods.transport.recent_diesel) + diesel;
    mods.transport.recent_saving = num(mods.transport.recent_saving) + net;
    if (dash) {
      dash.transport_bhada = num(dash.transport_bhada) + bhada;
      dash.transport_saving = num(dash.transport_saving) + net;
    }
  } else if (action === "transport_edit" && mods.transport) {
    const idx = (mods.transport.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.transport.entries[idx];
      const diesel = num(body.diesel_expense);
      const bhada = num(body.bhada_amount);
      const net = bhada - diesel;
      mods.transport.recent_bhada = num(mods.transport.recent_bhada) + (bhada - num(old.bhada_amount));
      mods.transport.recent_diesel = num(mods.transport.recent_diesel) + (diesel - num(old.diesel_expense));
      mods.transport.recent_saving = num(mods.transport.recent_saving) + (net - num(old.net_saving));
      mods.transport.entries[idx] = {
        ...old,
        _pending: pending || old._pending,
        trip_date: body.trip_date,
        vehicle_name: body.vehicle_name,
        vehicle_no: body.vehicle_no || "",
        diesel_expense: diesel,
        bhada_amount: bhada,
        net_saving: net,
        notes: body.notes || "",
      };
      if (dash) dash.transport_saving = num(dash.transport_saving) + (net - num(old.net_saving));
    }
  } else if (action === "transport_delete" && mods.transport) {
    const idx = (mods.transport.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.transport.entries[idx];
      mods.transport.entries.splice(idx, 1);
      mods.transport.recent_bhada = num(mods.transport.recent_bhada) - num(old.bhada_amount);
      mods.transport.recent_diesel = num(mods.transport.recent_diesel) - num(old.diesel_expense);
      mods.transport.recent_saving = num(mods.transport.recent_saving) - num(old.net_saving);
      if (dash) dash.transport_saving = num(dash.transport_saving) - num(old.net_saving);
    }
  } else if (action === "mada_side_add" && mods.mada_side) {
    mods.mada_side.entries = mods.mada_side.entries || [];
    if (mods.mada_side.entries.some((x) => Number(x.id) === rowId)) return;
    const amt = num(body.amount);
    const etype = body.entry_type === "Added" ? "Added" : "Expense";
    mods.mada_side.entries = [{
      id: rowId,
      _tx_id: txKey || undefined,
      _pending: pending,
      entry_date: body.entry_date,
      entry_type: etype,
      item_detail: body.item_detail,
      amount: amt,
      person_name: body.person_name || "",
      payment_mode: body.payment_mode || "Cash",
      notes: body.notes || "",
    }, ...mods.mada_side.entries];
    if (etype === "Added") mods.mada_side.total_added = num(mods.mada_side.total_added) + amt;
    else mods.mada_side.total_expense = num(mods.mada_side.total_expense) + amt;
    mods.mada_side.balance = num(mods.mada_side.total_added) - num(mods.mada_side.total_expense);
    if (dash) {
      dash.mada_added = mods.mada_side.total_added;
      dash.mada_expense = mods.mada_side.total_expense;
      dash.mada_balance = mods.mada_side.balance;
    }
  } else if (action === "mada_side_edit" && mods.mada_side) {
    const idx = (mods.mada_side.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.mada_side.entries[idx];
      const amt = num(body.amount);
      const etype = body.entry_type === "Added" ? "Added" : "Expense";
      if (old.entry_type === "Added") mods.mada_side.total_added = num(mods.mada_side.total_added) - num(old.amount);
      else mods.mada_side.total_expense = num(mods.mada_side.total_expense) - num(old.amount);
      if (etype === "Added") mods.mada_side.total_added = num(mods.mada_side.total_added) + amt;
      else mods.mada_side.total_expense = num(mods.mada_side.total_expense) + amt;
      mods.mada_side.balance = num(mods.mada_side.total_added) - num(mods.mada_side.total_expense);
      mods.mada_side.entries[idx] = {
        ...old,
        _pending: pending || old._pending,
        entry_date: body.entry_date,
        entry_type: etype,
        item_detail: body.item_detail,
        amount: amt,
        person_name: body.person_name || "",
        payment_mode: body.payment_mode || "Cash",
        notes: body.notes || "",
      };
      if (dash) {
        dash.mada_added = mods.mada_side.total_added;
        dash.mada_expense = mods.mada_side.total_expense;
        dash.mada_balance = mods.mada_side.balance;
      }
    }
  } else if (action === "mada_side_delete" && mods.mada_side) {
    const idx = (mods.mada_side.entries || []).findIndex((x) => Number(x.id) === Number(body.id));
    if (idx >= 0) {
      const old = mods.mada_side.entries[idx];
      mods.mada_side.entries.splice(idx, 1);
      if (old.entry_type === "Added") mods.mada_side.total_added = num(mods.mada_side.total_added) - num(old.amount);
      else mods.mada_side.total_expense = num(mods.mada_side.total_expense) - num(old.amount);
      mods.mada_side.balance = num(mods.mada_side.total_added) - num(mods.mada_side.total_expense);
      if (dash) dash.mada_balance = mods.mada_side.balance;
    }
  }
}

function applyQueueOverlayToBundle(bundle, cloudQueueMap) {
  if (!bundle || !bundle.modules) return;
  const entries = cloudQueueMap && typeof cloudQueueMap === "object"
    ? Object.entries(cloudQueueMap)
        .filter(([, v]) => v && typeof v === "object" && v.action)
        .sort((a, b) => (Number(a[1]._ts || 0) - Number(b[1]._ts || 0)) || String(a[0]).localeCompare(String(b[0])))
    : [];
  bundle.pendingCloudCount = entries.length;
  for (const [txKey, item] of entries) {
    applyMutationToBundle(bundle, item.action, item, txKey);
  }
  const localQ = getLocalQueue();
  localQ.forEach((item, idx) => {
    if (item && item.action) {
      applyMutationToBundle(bundle, item.action, item, `local_${idx}`);
    }
  });
}

function applyOptimisticMutation(action, body, txKey = null) {
  if (!currentBundle || !currentBundle.modules) return;
  applyMutationToBundle(currentBundle, action, body, txKey);
  applyBundle(currentBundle);
}

async function rpcCall(payload, timeoutMs = 5500) {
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
    await new Promise((r) => setTimeout(r, 650));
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

function isAdminUser() {
  const role = (currentBundle && currentBundle.user && currentBundle.user.role) || (appSession && appSession.role) || "";
  return role === "admin";
}

async function cancelOrDeleteEntry(action, id, txId = "") {
  if (!isAdminUser()) {
    showToast("केवल Admin ही entry delete कर सकते हैं।");
    return false;
  }
  if (txId && String(txId).startsWith("tx_") && !isLocalFlaskHost() && getRtdbUrl()) {
    const online = await isPcLikelyOnline();
    if (!online) {
      try {
        await rtdbFetch(`queue/${txId}`, "DELETE");
        await refreshData({ silent: true });
        showToast("Pending entry deleted!");
        return true;
      } catch {}
    }
  }
  return await mutateOrQueue(action, { id });
}

async function runLockedSubmit(formEl, asyncFn) {
  const btn = formEl ? formEl.querySelector('button[type="submit"]') : null;
  if (isMutating || (btn && btn.disabled)) return;
  const origText = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "⏳ Saving...";
  }
  try {
    await asyncFn();
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = origText;
    }
  }
}

async function mutateOrQueue(action, payload) {
  if (isMutating) return false;
  isMutating = true;
  try {
    const assignedId = action.endsWith("_add") && !payload.id
      ? Date.now() * 100 + Math.floor(Math.random() * 100)
      : payload.id;
    const body = {
      action,
      user_id: appSession.id,
      token: appSession.token,
      date: (document.getElementById("labDate") && document.getElementById("labDate").value) || todayISO(),
      ...payload,
      ...(assignedId !== undefined ? { id: assignedId } : {}),
    };
    const onlineNow = await isPcLikelyOnline();
    if (onlineNow) {
      try {
        const resp = await rpcCall(body, 6500);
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
      } catch {}
    }

    // Admin PC is OFF: queue safely in Firebase RTDB + merge visibly on ALL devices immediately
    const txId = genId("tx");
    const queued = { ...body, _ts: Math.floor(Date.now() / 1000) };
    if (!isLocalFlaskHost() && getRtdbUrl()) {
      try {
        await rtdbFetch(`queue/${txId}`, "PUT", queued);
        applyOptimisticMutation(action, queued, txId);
        currentBundle.pendingCloudCount = Number(currentBundle.pendingCloudCount || 0) + 1;
        setSyncBadge(false, `Cloud Live (${currentBundle.pendingCloudCount} Pending)`);
        showToast("Saved! Mobile par dikh raha hai & Admin PC on hote hi laptop me sync hoga.");
        return true;
      } catch {}
    }
    const q = getLocalQueue();
    q.push(queued);
    saveLocalQueue(q);
    applyOptimisticMutation(action, queued, `local_${q.length - 1}`);
    setSyncBadge(false, "Offline Queue");
    showToast("Saved offline! Internet aane par Sync button dabayen.");
    return true;
  } finally {
    isMutating = false;
  }
}

async function flushOfflineQueue() {
  const q = getLocalQueue();
  if (!q.length) return;
  const remaining = [];
  for (const item of q) {
    try {
      const resp = await rpcCall(item, 6500);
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

function formatSyncTime() {
  const d = new Date();
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function setSyncBadge(online, customText = "") {
  const el = document.getElementById("syncStatusBadge");
  if (!el) return;
  const tm = formatSyncTime();
  if (online) {
    el.className = "badge b-green";
    el.textContent = customText || `Live Sync ✓ ${tm}`;
  } else {
    el.className = "badge b-amber";
    el.textContent = customText || `Cloud Sync (${tm})`;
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
  btn.textContent = "Logging in...";

  try {
    let resp = null;
    const online = await isPcLikelyOnline();
    if (online) {
      try {
        resp = await rpcCall({ action: "login", username, password, date: todayISO() }, 5500);
        if (resp && !resp.ok) {
          throw new Error(resp.error || "Login failed.");
        }
      } catch (rpcErr) {
        if (rpcErr.message !== "PC_OFFLINE") throw rpcErr;
        resp = null;
      }
    }
    if (!resp) {
      if (isLocalFlaskHost()) {
        resp = await rpcCall({ action: "login", username, password, date: todayISO() }, 6000);
        if (!resp || !resp.ok) throw new Error((resp && resp.error) || "Login failed.");
      } else {
        resp = await cloudOfflineLogin(username, password);
      }
    }
    appSession = resp.user;
    setSavedSession(appSession);
    showAppShell(resp);
  } catch (err) {
    errBox.textContent = err.message || "Login failed.";
    errBox.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "🔐 Login";
  }
});

function stopAutoSyncTimer() {
  if (autoSyncTimer) {
    clearInterval(autoSyncTimer);
    autoSyncTimer = null;
  }
}

function startAutoSyncTimer() {
  stopAutoSyncTimer();
  autoSyncTimer = setInterval(() => {
    if (appSession && document.visibilityState === "visible") {
      refreshData({ silent: true });
    }
  }, 8000);
}

function logoutUser() {
  stopAutoSyncTimer();
  appSession = null;
  currentBundle = null;
  clearSavedSession();
  document.getElementById("appView").classList.add("hidden");
  document.getElementById("loginView").classList.remove("hidden");
  document.getElementById("loginPass").value = "";
}

async function refreshData(opts = {}) {
  if (!appSession || isRefreshing) return;
  const silent = Boolean(opts && opts.silent);
  isRefreshing = true;
  lastRefreshAt = Date.now();
  try {
    const labDate = (document.getElementById("labDate") && document.getElementById("labDate").value) || todayISO();
    const online = await isPcLikelyOnline();
    if (online) {
      try {
        const resp = await rpcCall({
          action: "refresh",
          user_id: appSession.id,
          token: appSession.token,
          date: labDate,
        }, 6500);
        if (resp && resp.ok) {
          if (!isLocalFlaskHost() && getRtdbUrl()) {
            try {
              const qMap = await rtdbFetch("queue", "GET");
              if (qMap && typeof qMap === "object") applyQueueOverlayToBundle(resp, qMap);
            } catch {}
          }
          appSession.allowed_pages = resp.user.allowed_pages;
          appSession.role = resp.user.role;
          setSavedSession(appSession);
          applyBundle(resp);
          setSyncBadge(true);
          flushOfflineQueue();
          return;
        }
        if (resp && resp.auth_error) {
          logoutUser();
          showToast(resp.error);
          return;
        }
      } catch {}
    }

    // Fallback refresh from Firebase snapshot + live cloud queue while Admin PC is OFF
    if (!isLocalFlaskHost() && getRtdbUrl()) {
      try {
        const rec = await rtdbFetch(`staff_dir/${encodeURIComponent(appSession.username.toLowerCase())}`, "GET");
        if (!rec || !rec.is_active || (appSession.token && rec.token && rec.token !== appSession.token)) {
          logoutUser();
          showToast("Staff password ya access Admin dwara update ho gaya hai. Dobara login karein.");
          return;
        }
        const snapBundle = await fetchSnapshotBundle(rec);
        appSession.allowed_pages = snapBundle.user.allowed_pages;
        appSession.role = snapBundle.user.role;
        setSavedSession(appSession);
        applyBundle(snapBundle);
        const pCnt = Number(snapBundle.pendingCloudCount || 0);
        setSyncBadge(false, pCnt > 0 ? `Cloud Live (${pCnt} Pending)` : `Cloud Live ✓ ${formatSyncTime()}`);
      } catch {
        if (!silent) setSyncBadge(false, "Offline");
      }
    } else if (!silent) {
      setSyncBadge(false);
    }
  } finally {
    isRefreshing = false;
  }
}

function showAppShell(bundle) {
  document.getElementById("loginView").classList.add("hidden");
  document.getElementById("appView").classList.remove("hidden");
  setDefaultDates();
  applyBundle(bundle);
  setSyncBadge(!bundle.pcOffline);
  renderQueueBadge();
  startAutoSyncTimer();
}

function setDefaultDates() {
  const t = todayISO();
  ["pDate", "labDate", "eDate", "tDate", "mDate"].forEach((id) => {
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
  renderMadaSide();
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

  if (appSession && Date.now() - lastRefreshAt > 3000) {
    refreshData({ silent: true });
  }
}

// ---------------------------------------------------------------------------
// MODULE RENDERERS
// ---------------------------------------------------------------------------
function renderDashboard() {
  const d = currentBundle && currentBundle.modules && currentBundle.modules.dashboard;
  if (!d) return;
  document.getElementById("dashKpis").innerHTML = `
    <div class="kpi"><div class="lbl">शेष ईंट स्टॉक (Stock)</div><div class="val">${fmtNum(d.remaining_stock)}</div></div>
    <div class="kpi green"><div class="lbl">शेष सिमेंट स्टॉक</div><div class="val">${fmtNum(d.remaining_cement_stock || 0)} बोरी</div><small style="color:var(--muted); font-size:10.5px;">आया +${fmtNum(d.cement_bags_in_total || 0)} / उपयोग -${fmtNum(d.cement_bags_used_total || 0)}</small></div>
    <div class="kpi green"><div class="lbl">ईंट बिक्री (Total ₹)</div><div class="val">₹${fmtNum(d.plant_sale_total)}</div></div>
    <div class="kpi"><div class="lbl">प्लान्ट कुल खर्च</div><div class="val">₹${fmtNum(d.plant_cost_total || 0)}</div></div>
    <div class="kpi blue"><div class="lbl">आज हाजरी (Labour)</div><div class="val">${d.present_today} / ${d.active_labours}</div></div>
    <div class="kpi"><div class="lbl">लेबर कुल बाकी (Due)</div><div class="val">₹${fmtNum(d.labour_balance_due || 0)}</div></div>
    <div class="kpi"><div class="lbl">आज का खर्चा</div><div class="val">₹${fmtNum(d.daily_expense_today)}</div></div>
    <div class="kpi blue"><div class="lbl">डेली कैश बैलेंस</div><div class="val">₹${fmtNum(d.daily_cash_balance || 0)}</div></div>
    <div class="kpi green"><div class="lbl">गाडी बचत (Net)</div><div class="val">₹${fmtNum(d.transport_saving)}</div></div>
    <div class="kpi blue"><div class="lbl">Mada साइड बैलेंस</div><div class="val">₹${fmtNum(d.mada_balance || 0)}</div></div>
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
  const costSum = (m.entries || []).reduce((acc, r) => acc + Number(r.labour_charge || 0) + Number(r.rakhad_cost || 0) + Number(r.cement_cost || 0) + Number(r.other_expense || 0), 0);
  document.getElementById("plantKpis").innerHTML = `
    <div class="kpi"><div class="lbl">VR Construction — शेष ईंट</div><div class="val">${fmtNum(m.remaining_stock)}</div></div>
    <div class="kpi green"><div class="lbl">कुल ईंट पथा</div><div class="val">${fmtNum(m.bricks_made_total)}</div></div>
    <div class="kpi blue"><div class="lbl">कुल ईंट बिका</div><div class="val">${fmtNum(m.bricks_sold_total)}</div></div>
    <div class="kpi green"><div class="lbl">शेष सिमेंट स्टॉक</div><div class="val">${fmtNum(m.remaining_cement_stock || 0)} बोरी</div><small style="color:var(--muted); font-size:10.5px;">आया +${fmtNum(m.cement_bags_in_total || 0)} / उपयोग -${fmtNum(m.cement_bags_used_total || 0)}</small></div>
    <div class="kpi"><div class="lbl">कुल खर्च (Listed)</div><div class="val">₹${fmtNum(costSum)}</div></div>
  `;
  const tb = document.getElementById("plantTbody");
  tb.innerHTML = (m.entries || [])
    .map(
      (r) => `<tr>
      <td>${esc(r.entry_date)}${pendingTag(r)}</td>
      <td>${fmtNum(r.bricks_made)}</td>
      <td>₹${fmtNum(r.labour_charge || 0)}</td>
      <td>₹${fmtNum(r.rakhad_cost || 0)}</td>
      <td>${fmtNum(r.bricks_sold)}</td>
      <td>₹${fmtNum(r.sale_amount)}</td>
      <td><span style="color:var(--green); font-weight:700;">+${fmtNum(r.cement_bags_in || 0)}</span> / <span style="color:var(--red); font-weight:700;">-${fmtNum(r.cement_bags || 0)}</span><br><small style="color:var(--muted)">₹${fmtNum(r.cement_cost || 0)}</small></td>
      <td><strong style="color:var(--green);">${r.remaining_cement_stock !== undefined ? fmtNum(r.remaining_cement_stock) : "-"} बोरी</strong></td>
      <td>₹${fmtNum(r.other_expense)}${r.other_expense_detail ? `<br><small style="color:var(--muted)">${esc(r.other_expense_detail)}</small>` : ""}</td>
      <td><strong>${r.remaining_stock !== undefined ? fmtNum(r.remaining_stock) : "-"}</strong></td>
      <td>${esc(r.notes || "-")}</td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" onclick='editPlant(${JSON.stringify(r)})'>✏</button>
        ${isAdminUser() ? `<button type="button" class="btn btn-red btn-sm" onclick='delPlant(${r.id}, ${JSON.stringify(r._tx_id || "")})'>✕</button>` : ""}
      </td>
    </tr>`
    )
    .join("");
  updatePwaPlantPreview();
}

let pManualLabEdit = false;

function getPlantMakingRate() {
  return Number(
    (currentBundle && currentBundle.biz && currentBundle.biz.default_making_rate_per_1000) ||
    (currentBundle && currentBundle.modules && currentBundle.modules.plant && currentBundle.modules.plant.default_making_rate_per_1000) ||
    800
  );
}

function updatePwaPlantPreview() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.plant;
  const rateHint = document.getElementById("pRateHint");
  if (rateHint) rateHint.textContent = fmtNum(getPlantMakingRate());
  const stockPrev = document.getElementById("pStockPreview");
  const cemPrev = document.getElementById("pCementPreview");
  const costPrev = document.getElementById("pCostPreview");
  if (!stockPrev && !costPrev && !cemPrev) return;

  const id = (document.getElementById("pId") && document.getElementById("pId").value) || "";
  const made = Number((document.getElementById("pMade") && document.getElementById("pMade").value) || 0);
  const sold = Number((document.getElementById("pSold") && document.getElementById("pSold").value) || 0);
  const cemIn = Number((document.getElementById("pCementIn") && document.getElementById("pCementIn").value) || 0);
  const cemUsed = Number((document.getElementById("pBags") && document.getElementById("pBags").value) || 0);
  let baseStock = Number((m && m.remaining_stock) || 0);
  let baseCem = Number((m && m.remaining_cement_stock) || 0);
  if (id && m && Array.isArray(m.entries)) {
    const old = m.entries.find((x) => Number(x.id) === Number(id));
    if (old) {
      baseStock = baseStock - Number(old.bricks_made || 0) + Number(old.bricks_sold || 0);
      baseCem = baseCem - Number(old.cement_bags_in || 0) + Number(old.cement_bags || 0);
    }
  }
  const nextStock = baseStock + Math.round(made) - Math.round(sold);
  const nextCem = Number((baseCem + cemIn - cemUsed).toFixed(2));
  if (stockPrev) stockPrev.textContent = `${fmtNum(nextStock)} Bricks`;
  if (cemPrev) cemPrev.textContent = `${fmtNum(nextCem)} बोरी`;

  const lab = Number((document.getElementById("pLabour") && document.getElementById("pLabour").value) || 0);
  const rak = Number((document.getElementById("pRakhad") && document.getElementById("pRakhad").value) || 0);
  const cem = Number((document.getElementById("pCementCost") && document.getElementById("pCementCost").value) || 0);
  const oth = Number((document.getElementById("pOther") && document.getElementById("pOther").value) || 0);
  if (costPrev) costPrev.textContent = `₹${fmtNum(lab + rak + cem + oth)}`;
}

(function initPwaPlantAutoCalc() {
  const madeEl = document.getElementById("pMade");
  const labEl = document.getElementById("pLabour");
  if (!madeEl) return;
  if (labEl) {
    labEl.addEventListener("input", () => {
      pManualLabEdit = true;
      updatePwaPlantPreview();
    });
  }
  madeEl.addEventListener("input", () => {
    if (!pManualLabEdit && labEl) {
      const made = Number(madeEl.value || 0);
      const calc = (made / 1000) * getPlantMakingRate();
      labEl.value = made > 0 ? Number(calc.toFixed(2)) : "";
    }
    updatePwaPlantPreview();
  });
  ["pSold", "pCementIn", "pBags", "pRakhad", "pCementCost", "pOther"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("input", updatePwaPlantPreview);
  });
})();

function syncPwaOtherItems() {
  const rows = document.querySelectorAll("#pOtherItemsBox .pwa-oi-row");
  if (!rows.length) {
    updatePwaPlantPreview();
    return;
  }
  let tot = 0;
  const parts = [];
  rows.forEach((row) => {
    const a = Number(row.querySelector(".oi-a").value || 0);
    const d = (row.querySelector(".oi-d").value || "").trim();
    if (a > 0) tot += a;
    if (a > 0 || d) parts.push((a > 0 ? a : "") + (a > 0 && d ? " " : "") + d);
  });
  document.getElementById("pOther").value = tot > 0 ? tot : "";
  document.getElementById("pOtherDetail").value = parts.join(", ");
  updatePwaPlantPreview();
}

function addPwaOtherItem(initA = "", initD = "") {
  const box = document.getElementById("pOtherItemsBox");
  if (!box) return;
  const div = document.createElement("div");
  div.className = "pwa-oi-row";
  div.style.cssText = "display:flex; gap:6px; align-items:center;";
  div.innerHTML = `
    <input type="number" step="any" min="0" class="fc oi-a" style="width:95px;" placeholder="₹ 3000">
    <input type="text" class="fc oi-d" style="flex:1;" placeholder="भाड़ा / बनवाई">
    <button type="button" class="btn btn-red btn-sm" onclick="this.parentElement.remove(); syncPwaOtherItems()">✕</button>
  `;
  const aEl = div.querySelector(".oi-a");
  const dEl = div.querySelector(".oi-d");
  aEl.value = initA;
  dEl.value = initD;
  aEl.addEventListener("input", syncPwaOtherItems);
  dEl.addEventListener("input", syncPwaOtherItems);
  box.appendChild(div);
}

function editPlant(r) {
  document.getElementById("pId").value = r.id;
  document.getElementById("pDate").value = r.entry_date;
  document.getElementById("pMade").value = r.bricks_made;
  document.getElementById("pLabour").value = r.labour_charge;
  document.getElementById("pRakhad").value = r.rakhad_cost;
  document.getElementById("pSold").value = r.bricks_sold;
  document.getElementById("pSaleAmt").value = r.sale_amount;
  if (document.getElementById("pCementIn")) document.getElementById("pCementIn").value = r.cement_bags_in || 0;
  document.getElementById("pBags").value = r.cement_bags;
  document.getElementById("pCementCost").value = r.cement_cost;
  document.getElementById("pOther").value = r.other_expense;
  document.getElementById("pOtherDetail").value = r.other_expense_detail || "";
  document.getElementById("pNotes").value = r.notes || "";
  const box = document.getElementById("pOtherItemsBox");
  box.innerHTML = "";
  if (r.other_expense_detail) {
    r.other_expense_detail.split(",").forEach((part) => {
      const m = part.trim().match(/^(\d+(?:\.\d+)?)\s*(.*)$/);
      if (m) addPwaOtherItem(m[1], m[2]);
    });
  }
  document.getElementById("plantFormTitle").textContent = "✏ Edit Plant Entry (VR Construction)";
  document.getElementById("plantCancelEdit").classList.remove("hidden");
  pManualLabEdit = true;
  updatePwaPlantPreview();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetPlantForm() {
  document.getElementById("plantForm").reset();
  document.getElementById("pId").value = "";
  document.getElementById("pDate").value = todayISO();
  document.getElementById("pOtherItemsBox").innerHTML = "";
  document.getElementById("plantFormTitle").textContent = "+ ईंट प्लान्ट एंट्री (VR Construction)";
  document.getElementById("plantCancelEdit").classList.add("hidden");
  pManualLabEdit = false;
  updatePwaPlantPreview();
}

document.getElementById("plantForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  await runLockedSubmit(e.target, async () => {
    const id = document.getElementById("pId").value;
    const payload = {
      id: id ? Number(id) : undefined,
      entry_date: document.getElementById("pDate").value,
      bricks_made: document.getElementById("pMade").value || 0,
      labour_charge: document.getElementById("pLabour").value || 0,
      rakhad_cost: document.getElementById("pRakhad").value || 0,
      bricks_sold: document.getElementById("pSold").value || 0,
      sale_amount: document.getElementById("pSaleAmt").value || 0,
      cement_bags_in: (document.getElementById("pCementIn") && document.getElementById("pCementIn").value) || 0,
      cement_bags: document.getElementById("pBags").value || 0,
      cement_cost: document.getElementById("pCementCost").value || 0,
      other_expense: document.getElementById("pOther").value || 0,
      other_expense_detail: document.getElementById("pOtherDetail").value.trim(),
      notes: document.getElementById("pNotes").value,
    };
    const ok = await mutateOrQueue(id ? "plant_edit" : "plant_add", payload);
    if (ok) resetPlantForm();
  });
});

async function delPlant(id, txId = "") {
  if (!confirm("Delete this Plant entry?")) return;
  await cancelOrDeleteEntry("plant_delete", id, txId);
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
  await runLockedSubmit(e.target, async () => {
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
  const allLab = m.labours || [];
  const pCnt = allLab.filter((l) => l.att_status === "P").length;
  const hCnt = allLab.filter((l) => l.att_status === "H").length;
  const aCnt = allLab.filter((l) => l.att_status === "A").length;
  const totBal = allLab.reduce((s, l) => s + Number(l.balance_due || 0), 0);
  const totWageToday = allLab.reduce((s, l) => s + Number(l.wage_earned || 0), 0);
  const totAdvToday = allLab.reduce((s, l) => s + Number(l.advance_paid || 0), 0);
  const kpiEl = document.getElementById("labourKpis");
  if (kpiEl) {
    kpiEl.innerHTML = `
      <div class="kpi blue"><div class="lbl">कुल लेबर</div><div class="val">${allLab.length}</div></div>
      <div class="kpi green"><div class="lbl">हाजरी (${esc(m.date || todayISO())})</div><div class="val">P:${pCnt} H:${hCnt} A:${aCnt}</div></div>
      <div class="kpi"><div class="lbl">आज का वेतन</div><div class="val" id="labKpiWage">₹${fmtNum(totWageToday)}</div></div>
      <div class="kpi"><div class="lbl">आज का एडवांस</div><div class="val" id="labKpiAdv">₹${fmtNum(totAdvToday)}</div></div>
      <div class="kpi"><div class="lbl">कुल बकाया (Balance Due)</div><div class="val">₹${fmtNum(totBal)}</div></div>
    `;
  }
  const q = (document.getElementById("labSearch").value || "").toLowerCase().trim();
  const list = allLab.filter((l) => !q || (l.name + " " + l.post).toLowerCase().includes(q));
  const box = document.getElementById("labourList");
  const labDate = (document.getElementById("labDate") && document.getElementById("labDate").value) || todayISO();
  const offlineNote = currentBundle.pcOffline && m.date && labDate !== m.date
    ? `<div class="alert alert-info" style="margin-bottom:8px;">PC Offline hai — abhi Laptop ki latest synced date (${esc(m.date)}) ka data dikh raha hai. Save karne par entry sync queue me chali jayegi.</div>`
    : "";
  box.innerHTML = offlineNote + list
    .map((l) => {
      const st = l.att_status || "";
      return `
      <div class="att-row">
        <div class="att-top">
          <div>
            <strong>${esc(l.name)}</strong>${pendingTag(l)}
            <span class="badge b-blue">${esc(l.post)}</span>
            <div style="font-size:11.5px; color:var(--muted);">वेतन: ₹${fmtNum(l.daily_rate)}/दिन &nbsp;|&nbsp; आज: ₹${fmtNum(l.wage_earned)} &nbsp;|&nbsp; कुल दिन P:${l.p_days || 0} H:${l.h_days || 0}</div>
            <div style="font-size:11.5px; color:var(--text);">कुल कमाई: ₹${fmtNum(l.total_earned || 0)} &nbsp;|&nbsp; भुगतान: ₹${fmtNum(l.total_paid || 0)} &nbsp;|&nbsp; <strong>बाकी: ₹${fmtNum(l.balance_due || 0)}</strong></div>
          </div>
          <button type="button" class="btn btn-outline btn-sm" onclick='editLabourMaster(${JSON.stringify(l)})'>✏ Edit</button>
        </div>
        <div class="att-ctrl">
          <button type="button" class="ap-btn ${st === "P" ? "active-P" : ""}" onclick="markAtt(${l.id}, 'P', ${l.daily_rate})">P</button>
          <button type="button" class="ap-btn ${st === "H" ? "active-H" : ""}" onclick="markAtt(${l.id}, 'H', ${l.daily_rate})">H</button>
          <button type="button" class="ap-btn ${st === "A" ? "active-A" : ""}" onclick="markAtt(${l.id}, 'A', ${l.daily_rate})">A</button>
          <input type="number" step="any" min="0" id="adv-${l.id}" value="${Number(l.advance_paid || 0)}" class="fc" style="width:95px;" placeholder="Advance ₹" oninput="updatePwaLabourLiveAdv()">
          <input type="text" id="note-${l.id}" value="${esc(l.att_notes || "")}" class="fc" style="flex:1; min-width:110px;" placeholder="Note">
          <button type="button" class="btn btn-green btn-sm" onclick="markAtt(${l.id}, '${st || "P"}', ${l.daily_rate})">Save</button>
        </div>
      </div>`;
    })
    .join("");
}

function updatePwaLabourLiveAdv() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.labour;
  const el = document.getElementById("labKpiAdv");
  if (!m || !el) return;
  let sum = 0;
  (m.labours || []).forEach((l) => {
    const inp = document.getElementById(`adv-${l.id}`);
    sum += Number(inp ? inp.value : l.advance_paid) || 0;
  });
  el.textContent = `₹${fmtNum(sum)}`;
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

// ---- DAILY EXPENSE & CASH IN (JCB, Diesel, Cash IN, etc.) ----
function setExpPreset(txt) {
  const tp = document.getElementById("eType");
  if (tp) tp.value = "Expense";
  document.getElementById("eDetail").value = txt;
  updatePwaExpPreview();
}

function setCashInPwa() {
  const tp = document.getElementById("eType");
  const dt = document.getElementById("eDetail");
  const am = document.getElementById("eAmt");
  if (tp) tp.value = "Cash IN";
  if (dt) dt.value = "Cash IN (कैश जमा)";
  updatePwaExpPreview();
  if (am) am.focus();
}

function updatePwaExpPreview() {
  const el = document.getElementById("eBalPreview");
  const m = currentBundle && currentBundle.modules && currentBundle.modules.daily_expense;
  if (!el) return;
  let bal = Number(m && (m.cash_balance !== undefined ? m.cash_balance : (Number(m.cash_in_total || 0) - Number(m.recent_total || 0)))) || 0;
  const id = (document.getElementById("eId") && document.getElementById("eId").value) || "";
  if (id && m && Array.isArray(m.entries)) {
    const old = m.entries.find((x) => Number(x.id) === Number(id));
    if (old) bal += (old.entry_type === "Cash IN" ? -Number(old.amount || 0) : Number(old.amount || 0));
  }
  const tp = (document.getElementById("eType") && document.getElementById("eType").value) || "Expense";
  const amt = Number((document.getElementById("eAmt") && document.getElementById("eAmt").value) || 0);
  const next = bal + (tp === "Cash IN" ? amt : -amt);
  el.textContent = `₹${fmtNum(next)}`;
  el.style.color = next >= 0 ? "var(--green)" : "var(--red)";
}

["eType", "eAmt"].forEach((id) => {
  const el = document.getElementById(id);
  if (el) el.addEventListener(id === "eType" ? "change" : "input", updatePwaExpPreview);
});

function renderExpenses() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.daily_expense;
  if (!m) return;
  const cashIn = Number(m.cash_in_total || 0);
  const expTot = Number(m.expense_total !== undefined ? m.expense_total : (m.recent_total || 0));
  const cashBal = m.cash_balance !== undefined ? Number(m.cash_balance) : (cashIn - expTot);
  document.getElementById("expKpis").innerHTML = `
    <div class="kpi green"><div class="lbl">💵 कुल Cash IN (+)</div><div class="val">₹${fmtNum(cashIn)}</div></div>
    <div class="kpi"><div class="lbl">💸 कुल खर्चा (-)</div><div class="val">₹${fmtNum(expTot)}</div></div>
    <div class="kpi blue"><div class="lbl">💰 शेष कैश बैलेंस</div><div class="val">₹${fmtNum(cashBal)}</div></div>
    <div class="kpi"><div class="lbl">🚜 JCB खर्चा</div><div class="val">₹${fmtNum(m.recent_jcb_total)}</div></div>
  `;
  document.getElementById("expTbody").innerHTML = (m.entries || [])
    .map((r) => {
      const isIn = (r.entry_type || "Expense") === "Cash IN";
      return `<tr>
      <td>${esc(r.exp_date)}${pendingTag(r)}</td>
      <td><span class="badge ${isIn ? "b-green" : "b-red"}">${isIn ? "+ Cash IN" : "- खर्चा"}</span></td>
      <td>${esc(r.item_detail)}</td>
      <td><strong style="color:${isIn ? "var(--green)" : "var(--red)"};">${isIn ? "+" : "-"}₹${fmtNum(r.amount)}</strong></td>
      <td>${esc(r.payment_mode || "Cash")}</td>
      <td>${esc(r.notes || "-")}</td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" onclick='editExp(${JSON.stringify(r)})'>✏</button>
        ${isAdminUser() ? `<button type="button" class="btn btn-red btn-sm" onclick='delExp(${r.id}, ${JSON.stringify(r._tx_id || "")})'>✕</button>` : ""}
      </td>
    </tr>`;
    })
    .join("");
  updatePwaExpPreview();
}

function editExp(r) {
  document.getElementById("eId").value = r.id;
  document.getElementById("eType").value = r.entry_type === "Cash IN" ? "Cash IN" : "Expense";
  document.getElementById("eDate").value = r.exp_date;
  document.getElementById("eDetail").value = r.item_detail;
  document.getElementById("eAmt").value = r.amount;
  document.getElementById("eMode").value = r.payment_mode || "Cash";
  document.getElementById("eNotes").value = r.notes || "";
  document.getElementById("expFormTitle").textContent = "✏ Edit Entry";
  document.getElementById("expCancelEdit").classList.remove("hidden");
  updatePwaExpPreview();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetExpForm() {
  document.getElementById("expForm").reset();
  document.getElementById("eId").value = "";
  document.getElementById("eType").value = "Expense";
  document.getElementById("eDate").value = todayISO();
  document.getElementById("expFormTitle").textContent = "+ डेली खर्चा / Cash IN (JCB, डिजल व कैश जमा)";
  document.getElementById("expCancelEdit").classList.add("hidden");
  updatePwaExpPreview();
}

document.getElementById("expForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  await runLockedSubmit(e.target, async () => {
    const id = document.getElementById("eId").value;
    const ok = await mutateOrQueue(id ? "daily_expense_edit" : "daily_expense_add", {
      id: id ? Number(id) : undefined,
      entry_type: document.getElementById("eType").value,
      exp_date: document.getElementById("eDate").value,
      item_detail: document.getElementById("eDetail").value.trim(),
      amount: document.getElementById("eAmt").value || 0,
      payment_mode: document.getElementById("eMode").value,
      notes: document.getElementById("eNotes").value,
    });
    if (ok) resetExpForm();
  });
});

async function delExp(id, txId = "") {
  if (!confirm("Delete this entry?")) return;
  await cancelOrDeleteEntry("daily_expense_delete", id, txId);
}

// ---- TRANSPORT (Pickup, Tractor, JCB) ----
function setTrVehicle(v) {
  document.getElementById("tVehicle").value = v;
}

function calcTrNet() {
  const d = Number(document.getElementById("tDiesel").value || 0);
  const b = Number(document.getElementById("tBhada").value || 0);
  const net = b - d;
  const el = document.getElementById("tNet");
  if (el) {
    el.value = `₹${fmtNum(net)}`;
    el.style.color = net >= 0 ? "var(--green)" : "var(--red)";
    el.style.fontWeight = "700";
  }
}

function renderTransport() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.transport;
  if (!m) return;
  document.getElementById("trKpis").innerHTML = `
    <div class="kpi blue"><div class="lbl">कुल भाडा (Bhada)</div><div class="val">₹${fmtNum(m.recent_bhada)}</div></div>
    <div class="kpi"><div class="lbl">डिजल / खर्च</div><div class="val">₹${fmtNum(m.recent_diesel)}</div></div>
    <div class="kpi green"><div class="lbl">शुद्ध बचत (Net)</div><div class="val">₹${fmtNum(m.recent_saving)}</div></div>
  `;
  const vBox = document.getElementById("trVehSummary");
  if (vBox) {
    const byVeh = {};
    (m.entries || []).forEach((r) => {
      const vn = (r.vehicle_name || "Vehicle").trim();
      if (!byVeh[vn]) byVeh[vn] = { trips: 0, bhada: 0, diesel: 0, net: 0 };
      byVeh[vn].trips += 1;
      byVeh[vn].bhada += Number(r.bhada_amount || 0);
      byVeh[vn].diesel += Number(r.diesel_expense || 0);
      byVeh[vn].net += Number(r.net_saving || 0);
    });
    vBox.innerHTML = Object.entries(byVeh)
      .map(([vn, st]) => `<div class="kpi" style="min-width:145px; flex:1;"><div class="lbl">🚚 ${esc(vn)} (${st.trips} Trips)</div><div class="val" style="font-size:15px; color:${st.net >= 0 ? "var(--green)" : "var(--red)"};">₹${fmtNum(st.net)} बचत</div><small style="color:var(--muted); font-size:11px;">भाडा ₹${fmtNum(st.bhada)} − डिजल ₹${fmtNum(st.diesel)}</small></div>`)
      .join("");
  }
  document.getElementById("trTbody").innerHTML = (m.entries || [])
    .map(
      (r) => `<tr>
      <td>${esc(r.trip_date)}${pendingTag(r)}</td>
      <td>${esc(r.vehicle_name)}</td>
      <td>${esc(r.vehicle_no || "-")}</td>
      <td>₹${fmtNum(r.bhada_amount)}</td>
      <td>₹${fmtNum(r.diesel_expense)}</td>
      <td><strong>₹${fmtNum(r.net_saving)}</strong></td>
      <td>${esc(r.notes || "-")}</td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" onclick='editTr(${JSON.stringify(r)})'>✏</button>
        ${isAdminUser() ? `<button type="button" class="btn btn-red btn-sm" onclick='delTr(${r.id}, ${JSON.stringify(r._tx_id || "")})'>✕</button>` : ""}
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
  await runLockedSubmit(e.target, async () => {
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
});

async function delTr(id, txId = "") {
  if (!confirm("Delete this transport entry?")) return;
  await cancelOrDeleteEntry("transport_delete", id, txId);
}

// ---- MADA SIDE HISAB (Random Expense & Cash Book) ----
function presetMadaPwa(type, detail) {
  document.getElementById("mType").value = type;
  document.getElementById("mDetail").value = detail;
  updatePwaMadaPreview();
}

function updatePwaMadaPreview() {
  const el = document.getElementById("mBalPreview");
  const m = currentBundle && currentBundle.modules && currentBundle.modules.mada_side;
  if (!el) return;
  let bal = Number((m && m.balance) || 0);
  const id = (document.getElementById("mId") && document.getElementById("mId").value) || "";
  if (id && m && Array.isArray(m.entries)) {
    const old = m.entries.find((x) => Number(x.id) === Number(id));
    if (old) bal += (old.entry_type === "Added" ? -Number(old.amount || 0) : Number(old.amount || 0));
  }
  const tp = (document.getElementById("mType") && document.getElementById("mType").value) || "Expense";
  const amt = Number((document.getElementById("mAmt") && document.getElementById("mAmt").value) || 0);
  const next = bal + (tp === "Added" ? amt : -amt);
  el.textContent = `₹${fmtNum(next)}`;
  el.style.color = next >= 0 ? "var(--green)" : "var(--red)";
}

["mType", "mAmt"].forEach((id) => {
  const el = document.getElementById(id);
  if (el) el.addEventListener(id === "mType" ? "change" : "input", updatePwaMadaPreview);
});

function renderMadaSide() {
  const m = currentBundle && currentBundle.modules && currentBundle.modules.mada_side;
  if (!m) return;
  document.getElementById("madaKpis").innerHTML = `
    <div class="kpi green"><div class="lbl">कुल जमा (+ Added)</div><div class="val">₹${fmtNum(m.total_added)}</div></div>
    <div class="kpi"><div class="lbl">कुल खर्चा (- Expense)</div><div class="val">₹${fmtNum(m.total_expense)}</div></div>
    <div class="kpi blue"><div class="lbl">शेष बैलेंस (Balance)</div><div class="val">₹${fmtNum(m.balance)}</div></div>
  `;
  document.getElementById("madaTbody").innerHTML = (m.entries || [])
    .map(
      (r) => `<tr>
      <td>${esc(r.entry_date)}${pendingTag(r)}</td>
      <td><span class="badge ${r.entry_type === "Added" ? "b-green" : "b-red"}">${r.entry_type === "Added" ? "+ जमा" : "- खर्चा"}</span></td>
      <td><strong>${esc(r.item_detail)}</strong></td>
      <td>${esc(r.person_name || "-")}</td>
      <td>${esc(r.payment_mode || "Cash")}</td>
      <td>₹${fmtNum(r.amount)}</td>
      <td>${esc(r.notes || "-")}</td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" onclick='editMada(${JSON.stringify(r)})'>✏</button>
        ${isAdminUser() ? `<button type="button" class="btn btn-red btn-sm" onclick='delMada(${r.id}, ${JSON.stringify(r._tx_id || "")})'>✕</button>` : ""}
      </td>
    </tr>`
    )
    .join("");
  updatePwaMadaPreview();
}

function editMada(r) {
  document.getElementById("mId").value = r.id;
  document.getElementById("mDate").value = r.entry_date;
  document.getElementById("mType").value = r.entry_type || "Expense";
  document.getElementById("mDetail").value = r.item_detail;
  document.getElementById("mAmt").value = r.amount;
  document.getElementById("mPerson").value = r.person_name || "";
  document.getElementById("mMode").value = r.payment_mode || "Cash";
  document.getElementById("mNotes").value = r.notes || "";
  document.getElementById("madaFormTitle").textContent = "✏ Edit Mada साइड Entry";
  document.getElementById("madaCancelEdit").classList.remove("hidden");
  updatePwaMadaPreview();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetMadaForm() {
  document.getElementById("madaForm").reset();
  document.getElementById("mId").value = "";
  document.getElementById("mDate").value = todayISO();
  document.getElementById("madaFormTitle").textContent = "+ Mada साइड का हिसाब (खर्चा / कैश जमा)";
  document.getElementById("madaCancelEdit").classList.add("hidden");
  updatePwaMadaPreview();
}

document.getElementById("madaForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  await runLockedSubmit(e.target, async () => {
    const id = document.getElementById("mId").value;
    const ok = await mutateOrQueue(id ? "mada_side_edit" : "mada_side_add", {
      id: id ? Number(id) : undefined,
      entry_date: document.getElementById("mDate").value,
      entry_type: document.getElementById("mType").value,
      item_detail: document.getElementById("mDetail").value.trim(),
      amount: document.getElementById("mAmt").value || 0,
      person_name: document.getElementById("mPerson").value.trim(),
      payment_mode: document.getElementById("mMode").value,
      notes: document.getElementById("mNotes").value,
    });
    if (ok) resetMadaForm();
  });
});

async function delMada(id, txId = "") {
  if (!confirm("Delete this Mada साइड entry?")) return;
  await cancelOrDeleteEntry("mada_side_delete", id, txId);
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
  const saved = getSavedSession();
  if (saved) {
    appSession = saved;
    refreshData().then(() => {
      if (currentBundle) showAppShell(currentBundle);
    });
  }
});

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && appSession && Date.now() - lastRefreshAt > 2500) {
    refreshData({ silent: true });
  }
});

window.addEventListener("focus", () => {
  if (appSession && Date.now() - lastRefreshAt > 2500) {
    refreshData({ silent: true });
  }
});
