/* ==========================================================================
   MedFlow / Medical Wholesaler Management
   100% Mouse-Free Keyboard Navigation Engine + Searchable Combobox + Chart
   ========================================================================== */

function openModal(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el._prevFocus = document.activeElement;
  el.classList.add("open");
  const firstInput = el.querySelector("input:not([type=hidden]):not([readonly]):not([disabled]), select:not([disabled]), textarea:not([disabled])");
  if (firstInput) setTimeout(() => { firstInput.focus(); if (firstInput.select && firstInput.tagName === "INPUT") firstInput.select(); }, 30);
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove("open");
  if (el._prevFocus && typeof el._prevFocus.focus === "function" && el._prevFocus.offsetParent !== null) {
    setTimeout(() => { try { el._prevFocus.focus(); } catch {} }, 20);
  }
}

document.addEventListener("click", (e) => {
  if (e.target.classList.contains("modal-backdrop")) e.target.classList.remove("open");
  if (!e.target.closest(".kbd-combo") && !e.target.closest(".kbd-combo-list")) {
    document.querySelectorAll(".kbd-combo-list.open").forEach((l) => l.classList.remove("open"));
  }
});

function formatINR(val) {
  const num = Number(val || 0);
  const neg = num < 0;
  const fixed = Math.abs(num).toFixed(2);
  const parts = fixed.split(".");
  let intPart = parts[0];
  if (intPart.length > 3) {
    const last3 = intPart.slice(-3);
    let rest = intPart.slice(0, -3);
    const chunks = [];
    while (rest.length > 2) { chunks.unshift(rest.slice(-2)); rest = rest.slice(0, -2); }
    if (rest) chunks.unshift(rest);
    intPart = chunks.join(",") + "," + last3;
  }
  return (neg ? "-" : "") + "₹" + intPart + "." + parts[1];
}

// =========================================================================
// Searchable Keyboard Combobox (Type + Up/Down + Enter = Select & Advance)
// =========================================================================
function initKbdCombo(container, options, onSelect, placeholder = "Type to search...") {
  container.innerHTML = "";
  container.classList.add("kbd-combo");

  const input = document.createElement("input");
  input.type = "text";
  input.className = "kbd-combo-input";
  input.placeholder = placeholder;
  input.autocomplete = "off";
  container.appendChild(input);

  const list = document.createElement("div");
  list.className = "kbd-combo-list";
  document.body.appendChild(list);

  let filtered = options.slice();
  let activeIdx = 0;
  let selectedVal = "";

  function positionList() {
    const rect = input.getBoundingClientRect();
    list.style.left = rect.left + "px";
    list.style.top = (rect.bottom + 2) + "px";
    list.style.width = Math.max(rect.width, 280) + "px";
  }

  function renderList(q = "") {
    const query = q.trim().toLowerCase();
    filtered = query
      ? options.filter((o) => o.label.toLowerCase().includes(query) || (o.sub || "").toLowerCase().includes(query))
      : options.slice();
    activeIdx = Math.max(0, Math.min(activeIdx, filtered.length - 1));
    if (!filtered.length) {
      list.innerHTML = '<div class="kbd-combo-opt disabled">No matching items</div>';
    } else {
      list.innerHTML = filtered
        .slice(0, 40)
        .map((o, i) => `
          <div class="kbd-combo-opt ${i === activeIdx ? "active" : ""} ${o.disabled ? "disabled" : ""}" data-idx="${i}">
            <span>${o.label}</span>
            <span class="fs-12 text-muted num">${o.badge || ""}</span>
          </div>`)
        .join("");
    }
    positionList();
  }

  function openList() {
    document.querySelectorAll(".kbd-combo-list.open").forEach((l) => { if (l !== list) l.classList.remove("open"); });
    renderList(input.value === selectedLabel() ? "" : input.value);
    list.classList.add("open");
  }

  function selectedLabel() {
    const found = options.find((o) => String(o.value) === String(selectedVal));
    return found ? found.label : "";
  }

  function pick(idx) {
    const opt = filtered[idx];
    if (!opt || opt.disabled) return false;
    selectedVal = opt.value;
    input.value = opt.label;
    list.classList.remove("open");
    if (onSelect) onSelect(opt, input);
    return true;
  }

  input.addEventListener("focus", () => {
    input.select();
  });

  input.addEventListener("click", () => {
    openList();
  });

  input.addEventListener("input", () => {
    activeIdx = 0;
    renderList(input.value);
    list.classList.add("open");
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!list.classList.contains("open")) openList();
      else {
        activeIdx = Math.min(filtered.length - 1, activeIdx + 1);
        renderList(input.value === selectedLabel() ? "" : input.value);
        const act = list.querySelector(".kbd-combo-opt.active");
        if (act) act.scrollIntoView({ block: "nearest" });
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      activeIdx = Math.max(0, activeIdx - 1);
      renderList(input.value === selectedLabel() ? "" : input.value);
      const act = list.querySelector(".kbd-combo-opt.active");
      if (act) act.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      e.stopPropagation();
      if (list.classList.contains("open") && filtered.length && input.value.trim() !== selectedLabel()) {
        if (pick(activeIdx)) focusNextField(input);
      } else if (selectedVal && input.value.trim() === selectedLabel()) {
        list.classList.remove("open");
        focusNextField(input);
      } else {
        openList();
      }
    } else if (e.key === "Escape") {
      list.classList.remove("open");
    } else if (e.key === "Tab") {
      if (list.classList.contains("open") && filtered.length && input.value.trim() !== selectedLabel()) {
        e.preventDefault();
        if (pick(activeIdx)) focusNextField(input, e.shiftKey);
      } else {
        list.classList.remove("open");
      }
    }
  });

  list.addEventListener("mousedown", (e) => {
    const optEl = e.target.closest(".kbd-combo-opt");
    if (optEl && optEl.dataset.idx !== undefined) {
      e.preventDefault();
      if (pick(parseInt(optEl.dataset.idx, 10))) focusNextField(input);
    }
  });

  return {
    input,
    getValue: () => selectedVal,
    setValue: (val) => {
      const found = options.find((o) => String(o.value) === String(val));
      if (found) {
        selectedVal = found.value;
        input.value = found.label;
        if (onSelect) onSelect(found, input);
      }
    },
    destroy: () => list.remove(),
  };
}

// =========================================================================
// Enter = Move to Next Field | Shift+Enter = Previous Field
// =========================================================================
function getFocusableControls(scope = document) {
  return Array.from(
    scope.querySelectorAll(
      'input:not([type=hidden]):not([readonly]):not([disabled]), select:not([disabled]), textarea:not([disabled]), button[data-kbd-stop="true"]:not([disabled])'
    )
  ).filter((el) => el.offsetParent !== null && !el.closest(".modal-backdrop:not(.open)"));
}

function focusNextField(currentEl, reverse = false) {
  const modal = currentEl.closest(".modal-backdrop.open");
  const scope = modal || document.querySelector(".content-container") || document;
  const list = getFocusableControls(scope);
  const idx = list.indexOf(currentEl);
  if (idx === -1) return;
  const next = list[reverse ? idx - 1 : idx + 1];
  if (next) {
    next.focus();
    if (next.select && next.tagName === "INPUT") next.select();
  }
}

function focusSidebarMenu(preferActive = true) {
  const links = Array.from(document.querySelectorAll(".sidebar-nav .nav-item"));
  if (!links.length) return false;
  const target = (preferActive && document.querySelector(".sidebar-nav .nav-item.active")) || links[0];
  target.focus();
  return true;
}

function focusRightWorkspace() {
  const autoFocus = document.querySelector("[data-kbd-autofocus]");
  if (autoFocus) {
    autoFocus.focus();
    if (autoFocus.select && autoFocus.tagName === "INPUT") autoFocus.select();
    return true;
  }
  const firstInput = document.querySelector(".content-container .kbd-combo-input, .content-container input:not([type=hidden]):not([readonly]):not([disabled]), .content-container select:not([disabled])");
  if (firstInput) {
    firstInput.focus();
    if (firstInput.select && firstInput.tagName === "INPUT") firstInput.select();
    return true;
  }
  const firstRow = document.querySelector("table.data-table tbody tr");
  if (firstRow) {
    firstRow.classList.add("kbd-row-active");
    if (document.activeElement && document.activeElement.closest(".sidebar")) document.activeElement.blur();
    return true;
  }
  const firstCtrl = document.querySelector(".content-container a, .content-container button");
  if (firstCtrl) { firstCtrl.focus(); return true; }
  return false;
}

document.addEventListener("keydown", (e) => {
  // 1. Global Alt+<num/key> Sequential Flow Navigation Shortcuts + Alt+Left / Alt+Right Pane Switch
  if (e.altKey && !e.ctrlKey && !e.metaKey) {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      focusSidebarMenu(true);
      return;
    }
    if (e.key === "ArrowRight") {
      e.preventDefault();
      focusRightWorkspace();
      return;
    }
    const map = {
      "1": "nav_dashboard",
      "2": "nav_customers",
      "3": "nav_sale_new",
      "4": "nav_purchase_new",
      "5": "nav_inventory",
      "6": "nav_stock",
      "7": "nav_credit",
      "8": "nav_sales",
      "p": "nav_purchases",
      "9": "nav_reports",
      "0": "nav_backup",
      "s": "nav_settings",
    };
    const id = map[e.key.toLowerCase()];
    const link = id && document.getElementById(id);
    if (link) {
      e.preventDefault();
      try {
        sessionStorage.setItem("medflow_focus_pane", id === "nav_dashboard" ? "sidebar" : "right");
      } catch {}
      window.location.href = link.href;
      return;
    }
  }

  // 1B. Left Sidebar Menu Navigation (ArrowUp / ArrowDown / ArrowRight / Enter -> Open & Enter Right Page)
  const sideItem = document.activeElement && document.activeElement.closest ? document.activeElement.closest(".sidebar-nav .nav-item") : null;
  if (sideItem && !e.altKey && !e.ctrlKey && !e.metaKey) {
    const items = Array.from(document.querySelectorAll(".sidebar-nav .nav-item"));
    const curIdx = items.indexOf(sideItem);
    if (e.key === "ArrowDown") {
      e.preventDefault();
      items[(curIdx + 1) % items.length].focus();
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      items[(curIdx - 1 + items.length) % items.length].focus();
      return;
    }
    if (e.key === "ArrowRight" || e.key === "Enter") {
      e.preventDefault();
      try { sessionStorage.setItem("medflow_focus_pane", "right"); } catch {}
      if (sideItem.classList.contains("active")) {
        focusRightWorkspace();
      } else {
        window.location.href = sideItem.href;
      }
      return;
    }
  }

  // 2. Function Keys (F2, F3, F4, F8, F9, F10, Ctrl+S, Esc)
  if (e.key === "F8") {
    e.preventDefault();
    const l = document.getElementById("nav_sale_new");
    if (l) window.location.href = l.href;
    return;
  }
  if (e.key === "F9") {
    e.preventDefault();
    const l = document.getElementById("nav_purchase_new");
    if (l) window.location.href = l.href;
    return;
  }
  if (e.key === "F4") {
    if (typeof window.__handleF4PurchaseRate === "function") {
      e.preventDefault();
      window.__handleF4PurchaseRate(document.activeElement);
      return;
    }
    e.preventDefault();
    const qp = document.getElementById("quickPaymentModal");
    if (qp) openQuickPaymentModal("", "", 0);
    else {
      const l = document.getElementById("nav_credit");
      if (l) window.location.href = l.href;
    }
    return;
  }
  if (e.key === "F5") {
    if (typeof window.__handleF5NewBatch === "function") {
      e.preventDefault();
      window.__handleF5NewBatch(document.activeElement);
      return;
    }
  }
  if (e.key === "F1") {
    if (typeof window.__handleF1RateHistory === "function") {
      e.preventDefault();
      window.__handleF1RateHistory(document.activeElement);
      return;
    }
  }
  if (e.key === "F2") {
    e.preventDefault();
    if (typeof window.__handleF2ProductPicker === "function") {
      if (window.__handleF2ProductPicker(document.activeElement)) return;
    }
    const btn = document.querySelector("[data-kbd-f2]");
    if (btn) btn.click();
    return;
  }
  if (e.key === "F7") {
    e.preventDefault();
    if (typeof window.__handleF7Party === "function") {
      window.__handleF7Party(document.activeElement, e.shiftKey);
    }
    return;
  }
  if (e.key === "F6") {
    const f6 = document.querySelector("[data-kbd-f6]");
    if (f6) {
      e.preventDefault();
      f6.click();
      return;
    }
  }
  if (e.altKey && e.key.toLowerCase() === "m") {
    const modeOrPaid = document.getElementById("paymentMode") || document.getElementById("purPayMode") || document.getElementById("purPaid");
    if (modeOrPaid) {
      e.preventDefault();
      modeOrPaid.focus();
      if (modeOrPaid.select) modeOrPaid.select();
      return;
    }
  }
  if (e.key === "F3") {
    if (typeof window.__handleF3QuickAddProduct === "function") {
      e.preventDefault();
      window.__handleF3QuickAddProduct(document.activeElement);
      return;
    }
    const search = document.querySelector("[data-kbd-search], input[name='q']");
    if (search) {
      e.preventDefault();
      search.focus();
      search.select();
    }
    return;
  }
  if (e.key === "/" && !["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName)) {
    const search = document.querySelector("[data-kbd-search], input[name='q']");
    if (search) {
      e.preventDefault();
      search.focus();
      search.select();
    }
    return;
  }
  if (e.key === "F10" || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s")) {
    e.preventDefault();
    const openM = document.querySelector(".modal-backdrop.open");
    if (openM) {
      const sub = openM.querySelector('button[type="submit"], .btn-primary');
      if (sub) sub.click();
      return;
    }
    const saveBtn = document.querySelector("[data-kbd-save]");
    if (saveBtn) saveBtn.click();
    return;
  }
  if (e.key === "Escape") {
    const openCombo = document.querySelector(".kbd-combo-list.open");
    if (openCombo) { openCombo.classList.remove("open"); return; }
    const openModals = document.querySelectorAll(".modal-backdrop.open");
    if (openModals.length) {
      openModals.forEach((m) => m.classList.remove("open"));
      return;
    }
    const escLink = document.querySelector("[data-kbd-esc]");
    if (escLink) { window.location.href = escLink.href; return; }
    if (window.location.pathname !== "/") {
      window.location.href = "/";
    }
    return;
  }

  // 3. Enter -> Next Field | Grid Vertical Arrow/Delete Shortcuts | Enter on kbd-stop button
  const tgt = e.target;
  const erpRow = tgt && tgt.closest && tgt.closest("#billTbody tr, #purTbody tr");
  if (erpRow) {
    if (e.ctrlKey && (e.key === "ArrowDown" || e.key === "ArrowUp") && !tgt.classList.contains("kbd-combo-input")) {
      e.preventDefault();
      const targetRow = e.key === "ArrowDown" ? erpRow.nextElementSibling : erpRow.previousElementSibling;
      if (targetRow) {
        const cls = Array.from(tgt.classList).find(c => c.startsWith("row-") || c.startsWith("p-"));
        const match = cls ? targetRow.querySelector("." + cls) : targetRow.querySelector("input");
        if (match) { match.focus(); if (match.select && match.tagName === "INPUT") match.select(); }
      }
      return;
    }
    if ((e.altKey && e.key === "Delete") || (e.ctrlKey && e.key === "Backspace")) {
      const delBtn = erpRow.querySelector(".btn-soft-danger");
      if (delBtn) {
        e.preventDefault();
        const prev = erpRow.previousElementSibling || erpRow.nextElementSibling;
        delBtn.click();
        if (prev && prev._prodCombo) prev._prodCombo.input.focus();
        return;
      }
    }
  }
  if (e.key === "Enter" && tgt && tgt.tagName === "BUTTON" && tgt.dataset.kbdStop === "true") {
    e.preventDefault();
    tgt.click();
    return;
  }
  if (e.key === "Enter" && tgt && (tgt.tagName === "INPUT" || tgt.tagName === "SELECT")) {
    if (tgt.classList.contains("kbd-combo-input") || tgt.type === "submit") return;
    if (tgt.closest("form.filter-bar")) return; // Allow Enter to submit search filter forms
    e.preventDefault();
    // If row-last-cell on ERP grid, trigger add-row callback if defined
    if (!e.shiftKey && tgt.dataset.rowEnd === "true" && typeof window.onErpRowEndEnter === "function") {
      window.onErpRowEndEnter(tgt);
      return;
    }
    focusNextField(tgt, e.shiftKey);
  }

  // 4. 100% Mouse-Free List Table Control (ArrowUp/Down, Space Check, Ctrl+A All, E Edit, P Print, W WhatsApp, K Khata, Delete, [ ] Filter)
  const isTyping = tgt && (["INPUT", "SELECT", "TEXTAREA"].includes(tgt.tagName)) && tgt.type !== "checkbox" && tgt.type !== "button";
  if (!isTyping) {
    const openM = document.querySelector(".modal-backdrop.open");
    if (openM) return;

    if (e.key === "p" || e.key === "P") {
      const printBtn = document.querySelector('.topbar-actions button[onclick*="print"]');
      if (printBtn) { e.preventDefault(); printBtn.click(); return; }
    }
    if (e.key === "w" || e.key === "W") {
      const waTop = document.querySelector(".topbar-actions .btn-whatsapp");
      if (waTop) { e.preventDefault(); waTop.click(); return; }
    }

    const tbl = document.querySelector("table.data-table[data-kbd-table] tbody, table.data-table tbody");
    const rows = tbl ? Array.from(tbl.querySelectorAll("tr")).filter(r => r.offsetParent !== null) : [];
    let curIdx = rows.findIndex((r) => r.classList.contains("kbd-row-active"));
    if (curIdx === -1 && rows.length) { curIdx = 0; rows[0].classList.add("kbd-row-active"); }

    if (e.ctrlKey && e.key.toLowerCase() === "a") {
      const sa = document.querySelector(".select-all-chk");
      if (sa) { e.preventDefault(); sa.click(); return; }
    }
    if (e.key === "[" || e.key === "]") {
      const pills = Array.from(document.querySelectorAll(".filter-pills a.pill-link, .filter-bar .pill-btn"));
      if (pills.length) {
        e.preventDefault();
        const act = Math.max(0, pills.findIndex(p => p.classList.contains("active")));
        const nxt = (act + (e.key === "]" ? 1 : -1) + pills.length) % pills.length;
        pills[nxt].click();
        return;
      }
    }
    if (!rows.length) {
      if (e.key === "ArrowLeft") { e.preventDefault(); focusSidebarMenu(true); }
      return;
    }
    const curRow = rows[curIdx];

    if (e.key === "ArrowLeft") {
      const btns = Array.from(curRow.querySelectorAll("a, button"));
      const curBtnIdx = btns.indexOf(document.activeElement);
      e.preventDefault();
      if (curBtnIdx > 0) {
        btns[curBtnIdx - 1].focus();
      } else {
        if (document.activeElement && btns.includes(document.activeElement)) document.activeElement.blur();
        focusSidebarMenu(true);
      }
      return;
    } else if (e.key === "ArrowRight") {
      const btns = Array.from(curRow.querySelectorAll("a, button"));
      if (btns.length) {
        e.preventDefault();
        const curBtnIdx = btns.indexOf(document.activeElement);
        btns[(curBtnIdx + 1) % btns.length].focus();
      }
      return;
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      curRow.classList.remove("kbd-row-active");
      curIdx = Math.min(rows.length - 1, curIdx + 1);
      rows[curIdx].classList.add("kbd-row-active");
      rows[curIdx].scrollIntoView({ block: "nearest" });
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      curRow.classList.remove("kbd-row-active");
      curIdx = Math.max(0, curIdx - 1);
      rows[curIdx].classList.add("kbd-row-active");
      rows[curIdx].scrollIntoView({ block: "nearest" });
    } else if (e.key === " ") {
      const chk = curRow.querySelector("input.row-chk");
      if (chk) { e.preventDefault(); chk.click(); }
    } else if (e.key === "Enter" && tgt.tagName !== "A" && tgt.tagName !== "BUTTON") {
      const action = curRow.querySelector("a.cell-primary, a, button:not(.btn-soft-danger)");
      if (action) { e.preventDefault(); action.click(); }
    } else if (e.key === "e" || e.key === "E") {
      const btn = Array.from(curRow.querySelectorAll("a, button")).find(el => /\bedit\b/i.test(el.textContent));
      if (btn) { e.preventDefault(); btn.click(); }
    } else if (e.key === "p" || e.key === "P") {
      const btn = Array.from(curRow.querySelectorAll("a, button")).find(el => /\bprint\b|\bview\b/i.test(el.textContent));
      if (btn) { e.preventDefault(); btn.click(); }
    } else if (e.key === "w" || e.key === "W") {
      const btn = curRow.querySelector(".btn-whatsapp");
      if (btn) { e.preventDefault(); btn.click(); }
    } else if (e.key === "k" || e.key === "K") {
      const btn = Array.from(curRow.querySelectorAll("a, button")).find(el => /\bkhata\b|\bledger\b/i.test(el.textContent));
      if (btn) { e.preventDefault(); btn.click(); }
    } else if (e.key === "Delete") {
      const bulkBtn = document.querySelector('.bulk-bar button[id$="BulkDelBtn"]:not([disabled])');
      if (bulkBtn) { e.preventDefault(); bulkBtn.click(); return; }
      const delBtn = curRow.querySelector("button.btn-soft-danger");
      if (delBtn) { e.preventDefault(); delBtn.click(); }
    }
  }
});

// Auto-focus Left Sidebar on Dashboard (Alt+1 -> ↑/↓ -> →) or Right Workspace on Entry/List pages
window.addEventListener("DOMContentLoaded", () => {
  let pane = "";
  try { pane = sessionStorage.getItem("medflow_focus_pane") || ""; sessionStorage.removeItem("medflow_focus_pane"); } catch {}
  const firstRow = document.querySelector("table.data-table[data-kbd-table] tbody tr, table.data-table tbody tr");
  if (firstRow) firstRow.classList.add("kbd-row-active");

  if (pane === "sidebar" || (window.location.pathname === "/" && pane !== "right")) {
    setTimeout(() => focusSidebarMenu(true), 30);
    return;
  }
  const autoFocus = document.querySelector("[data-kbd-autofocus]");
  if (autoFocus) {
    setTimeout(() => autoFocus.focus(), 40);
  }
});

/**
 * Pure Offline High-DPI Grouped Bar Chart for Sales vs Collections
 */
function renderSalesCollectionChart(canvasId, chartData) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !chartData) return;

  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.parentElement.getBoundingClientRect();
  const width = Math.max(280, rect.width);
  const height = Math.max(130, rect.height || 155);

  canvas.width = width * dpr;
  canvas.height = height * dpr;
  canvas.style.width = width + "px";
  canvas.style.height = height + "px";

  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, width, height);

  const labels = chartData.labels || [];
  const sales = chartData.sales || [];
  const collections = chartData.collections || [];
  const maxVal = Math.max(1000, ...sales, ...collections);
  const niceMax = Math.ceil(maxVal / 1000) * 1000;

  const padLeft = 50, padRight = 12, padTop = 12, padBottom = 24;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  ctx.font = '500 10px "Segoe UI", system-ui, sans-serif';
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";

  for (let i = 0; i <= 3; i++) {
    const ratio = i / 3;
    const y = padTop + plotH - ratio * plotH;
    const val = Math.round(niceMax * ratio);
    ctx.strokeStyle = i === 0 ? "#CBD5E1" : "#EDF2F7";
    ctx.beginPath();
    ctx.moveTo(padLeft, y);
    ctx.lineTo(width - padRight, y);
    ctx.stroke();
    ctx.fillStyle = "#64748B";
    ctx.fillText(val >= 1000 ? "₹" + (val / 1000).toFixed(0) + "k" : "₹" + val, padLeft - 6, y);
  }

  const count = labels.length || 1;
  const groupW = plotW / count;
  const barW = Math.min(16, Math.max(6, (groupW - 12) / 2));

  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  labels.forEach((lbl, idx) => {
    const cx = padLeft + idx * groupW + groupW / 2;
    const sH = (sales[idx] / niceMax) * plotH;
    const cH = (collections[idx] / niceMax) * plotH;
    ctx.fillStyle = "#0F766E";
    ctx.fillRect(cx - barW - 2, padTop + plotH - sH, barW, sH);
    ctx.fillStyle = "#38BDF8";
    ctx.fillRect(cx + 2, padTop + plotH - cH, barW, cH);
    ctx.fillStyle = "#64748B";
    ctx.fillText(lbl, cx, padTop + plotH + 6);
  });
}

function openQuickPaymentModal(customerId, shopName, pendingAmount) {
  const modal = document.getElementById("quickPaymentModal");
  if (!modal) return;
  const custSelect = modal.querySelector('select[name="customer_id"]');
  const amtInput = modal.querySelector('input[name="amount"]');
  const hint = modal.querySelector("#qpPendingHint");
  if (custSelect && customerId) custSelect.value = String(customerId);
  if (amtInput && pendingAmount !== undefined && Number(pendingAmount) > 0) amtInput.value = Number(pendingAmount).toFixed(2);
  else if (amtInput) amtInput.value = "";
  if (hint) {
    hint.textContent = shopName
      ? `Current pending balance for ${shopName}: ${formatINR(pendingAmount)}`
      : "Select a retail shop to record cash / UPI / bank / cheque collection.";
  }
  openModal("quickPaymentModal");
}

// =========================================================================
// Shared F2 Product Search Picker Modal, + Quick Add Medicine & Bulk Check
// =========================================================================
function openProductPickerModal({ products = [], initialQuery = "", showStock = true, onSelect, onQuickAdd }) {
  let modal = document.getElementById("sharedProductPickerModal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "sharedProductPickerModal";
    modal.className = "modal-backdrop";
    modal.innerHTML = `
      <div class="modal-box wide" style="max-width:780px">
        <div class="modal-header">
          <h3 class="modal-title">Search &amp; Select Medicine (↑/↓ &amp; Enter)</h3>
          <button type="button" class="modal-close" onclick="closeModal('sharedProductPickerModal')">&times;</button>
        </div>
        <div class="modal-body" style="padding:10px 14px">
          <div style="display:flex;gap:8px;margin-bottom:8px;align-items:center">
            <input type="text" id="pickerSearchInput" class="form-control" placeholder="Type medicine name, company, salt, or HSN..." autocomplete="off" style="flex:1">
            <button type="button" class="btn btn-primary btn-sm" id="pickerNewMedBtn">+ Add New Medicine</button>
          </div>
          <div class="table-wrap" style="max-height:360px;overflow-y:auto;border:1px solid var(--border-light);border-radius:8px">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Medicine Name</th>
                  <th>Pack</th>
                  <th>Company</th>
                  <th class="num">MRP</th>
                  <th class="num">Rate</th>
                  <th class="num">GST%</th>
                  <th class="num" id="pickerStockCol">Stock</th>
                </tr>
              </thead>
              <tbody id="pickerTbody"></tbody>
            </table>
          </div>
        </div>
        <div class="modal-footer" style="justify-content:space-between">
          <span class="text-xs text-muted">Enter: Select medicine • + Add New Medicine to create permanently</span>
          <button type="button" class="btn btn-ghost btn-sm" onclick="closeModal('sharedProductPickerModal')">Esc Close</button>
        </div>
      </div>`;
    document.body.appendChild(modal);
  }

  const searchInput = modal.querySelector("#pickerSearchInput");
  const tbody = modal.querySelector("#pickerTbody");
  const stockCol = modal.querySelector("#pickerStockCol");
  const newMedBtn = modal.querySelector("#pickerNewMedBtn");
  if (stockCol) stockCol.style.display = showStock ? "" : "none";

  let activeIdx = 0;
  let filtered = [];

  function renderRows(q) {
    const query = (q || "").toLowerCase().trim();
    filtered = !query
      ? products.slice(0, 80)
      : products.filter((p) => {
          const hay = `${p.name || ""} ${p.company || ""} ${p.generic_name || ""} ${p.hsn_code || ""} ${p.pack_size || ""}`.toLowerCase();
          return hay.includes(query);
        }).slice(0, 80);
    activeIdx = Math.min(activeIdx, Math.max(0, filtered.length - 1));
    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted" style="padding:18px">No matching medicine found. Click <strong>+ Add New Medicine</strong> to create it permanently.</td></tr>`;
      return;
    }
    tbody.innerHTML = filtered
      .map((p, idx) => {
        const rate = showStock ? Number(p.default_sale_rate || 0) : Number(p.default_purchase_rate || 0);
        const stk = Number(p.total_stock || 0);
        return `
        <tr class="picker-row ${idx === activeIdx ? "active" : ""}" data-pidx="${idx}">
          <td><strong>${p.name || ""}</strong></td>
          <td>${p.pack_size || "-"}</td>
          <td class="text-muted">${p.company || "-"}</td>
          <td class="num">₹${Number(p.default_mrp || 0).toFixed(2)}</td>
          <td class="num">₹${rate.toFixed(2)}</td>
          <td class="num">${Number(p.gst_rate || 0)}%</td>
          ${showStock ? `<td class="num"><strong>${stk}</strong></td>` : ""}
        </tr>`;
      })
      .join("");
  }

  function pick(idx) {
    const item = filtered[idx];
    if (!item) return;
    closeModal("sharedProductPickerModal");
    if (onSelect) onSelect(item);
  }

  searchInput.oninput = () => {
    activeIdx = 0;
    renderRows(searchInput.value);
  };
  searchInput.onkeydown = (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (filtered.length) {
        activeIdx = Math.min(activeIdx + 1, filtered.length - 1);
        renderRows(searchInput.value);
        const row = tbody.querySelector(`tr[data-pidx="${activeIdx}"]`);
        if (row) row.scrollIntoView({ block: "nearest" });
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (filtered.length) {
        activeIdx = Math.max(activeIdx - 1, 0);
        renderRows(searchInput.value);
        const row = tbody.querySelector(`tr[data-pidx="${activeIdx}"]`);
        if (row) row.scrollIntoView({ block: "nearest" });
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      pick(activeIdx);
    }
  };
  tbody.onclick = (e) => {
    const tr = e.target.closest("tr[data-pidx]");
    if (tr) pick(parseInt(tr.dataset.pidx, 10));
  };
  newMedBtn.onclick = () => {
    closeModal("sharedProductPickerModal");
    if (onQuickAdd) onQuickAdd(searchInput.value.trim());
  };

  searchInput.value = initialQuery || "";
  activeIdx = 0;
  renderRows(searchInput.value);
  openModal("sharedProductPickerModal");
  setTimeout(() => { searchInput.focus(); searchInput.select(); }, 30);
}

function openQuickAddProductModal({ initialName = "", includeBatch = false, saveHandler = null, onCreated }) {
  let modal = document.getElementById("quickAddProductModal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "quickAddProductModal";
    modal.className = "modal-backdrop";
    modal.innerHTML = `
      <div class="modal-box">
        <div class="modal-header">
          <h3 class="modal-title">+ Add New Medicine Permanently</h3>
          <button type="button" class="modal-close" onclick="closeModal('quickAddProductModal')">&times;</button>
        </div>
        <form id="quickAddProductForm" onsubmit="return false;">
          <div class="modal-body">
            <div class="form-grid cols-2">
              <div class="form-group" style="grid-column:span 2">
                <label class="form-label">Medicine / Product Name *</label>
                <input type="text" id="qa_name" class="form-control" required placeholder="e.g. Dolo 650mg Tab">
              </div>
              <div class="form-group">
                <label class="form-label">Packing / Unit</label>
                <input type="text" id="qa_pack" class="form-control" value="10S" placeholder="10S, 15S, 100ML">
              </div>
              <div class="form-group">
                <label class="form-label">Company / Mfg</label>
                <input type="text" id="qa_company" class="form-control" placeholder="e.g. Micro Labs">
              </div>
              <div class="form-group">
                <label class="form-label">HSN Code</label>
                <input type="text" id="qa_hsn" class="form-control" value="30049099">
              </div>
              <div class="form-group">
                <label class="form-label">GST %</label>
                <input type="number" step="0.01" id="qa_gst" class="form-control" value="5">
              </div>
              <div class="form-group">
                <label class="form-label">MRP (₹)</label>
                <input type="number" step="0.01" id="qa_mrp" class="form-control" value="0">
              </div>
              <div class="form-group">
                <label class="form-label">Purchase Rate (₹)</label>
                <input type="number" step="0.01" id="qa_prate" class="form-control" value="0">
              </div>
              <div class="form-group">
                <label class="form-label">Wholesale Sale Rate (₹)</label>
                <input type="number" step="0.01" id="qa_srate" class="form-control" value="0">
              </div>
            </div>
            <div id="qaBatchSection" style="margin-top:10px;padding-top:10px;border-top:1px dashed var(--border-light)">
              <div class="text-xs font-bold text-primary mb-2">Optional Opening Stock Batch (Needed to bill immediately in Sales)</div>
              <div class="form-grid cols-3">
                <div class="form-group">
                  <label class="form-label">Batch No</label>
                  <input type="text" id="qa_batch" class="form-control" placeholder="e.g. B2601">
                </div>
                <div class="form-group">
                  <label class="form-label">Expiry (YYYY-MM)</label>
                  <input type="text" id="qa_exp" class="form-control" placeholder="2028-06">
                </div>
                <div class="form-group">
                  <label class="form-label">Opening Qty</label>
                  <input type="number" step="any" id="qa_qty" class="form-control" value="0">
                </div>
              </div>
            </div>
            <div id="qaError" class="alert alert-error mt-2" style="display:none"></div>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-ghost" onclick="closeModal('quickAddProductModal')">Cancel [Esc]</button>
            <button type="submit" class="btn btn-primary" id="qaSaveBtn" data-kbd-stop="true">Save &amp; Add to Catalog [F10]</button>
          </div>
        </form>
      </div>`;
    document.body.appendChild(modal);
  }

  const form = modal.querySelector("#quickAddProductForm");
  const errBox = modal.querySelector("#qaError");
  const batchSec = modal.querySelector("#qaBatchSection");
  errBox.style.display = "none";
  batchSec.style.display = includeBatch ? "block" : "none";

  modal.querySelector("#qa_name").value = initialName || "";
  modal.querySelector("#qa_pack").value = "10S";
  modal.querySelector("#qa_company").value = "";
  modal.querySelector("#qa_hsn").value = "30049099";
  modal.querySelector("#qa_gst").value = "5";
  modal.querySelector("#qa_mrp").value = "";
  modal.querySelector("#qa_prate").value = "";
  modal.querySelector("#qa_srate").value = "";
  modal.querySelector("#qa_batch").value = "";
  modal.querySelector("#qa_exp").value = "";
  modal.querySelector("#qa_qty").value = "";

  form.onsubmit = async (e) => {
    e.preventDefault();
    errBox.style.display = "none";
    const payload = {
      name: modal.querySelector("#qa_name").value.trim(),
      pack_size: modal.querySelector("#qa_pack").value.trim() || "10S",
      company: modal.querySelector("#qa_company").value.trim(),
      hsn_code: modal.querySelector("#qa_hsn").value.trim() || "30049099",
      gst_rate: parseFloat(modal.querySelector("#qa_gst").value || 5),
      default_mrp: parseFloat(modal.querySelector("#qa_mrp").value || 0),
      default_purchase_rate: parseFloat(modal.querySelector("#qa_prate").value || 0),
      default_sale_rate: parseFloat(modal.querySelector("#qa_srate").value || 0),
      batch_no: modal.querySelector("#qa_batch").value.trim().toUpperCase(),
      expiry_date: modal.querySelector("#qa_exp").value.trim(),
      qty: parseFloat(modal.querySelector("#qa_qty").value || 0),
    };
    if (!payload.name) {
      errBox.textContent = "Please enter medicine name.";
      errBox.style.display = "flex";
      return;
    }
    try {
      let prod;
      if (typeof saveHandler === "function") {
        prod = saveHandler(payload);
      } else {
        const res = await fetch("/api/products/quick", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!data.ok) {
          errBox.textContent = data.error || "Failed to save medicine.";
          errBox.style.display = "flex";
          return;
        }
        prod = data.product;
      }
      closeModal("quickAddProductModal");
      if (onCreated) onCreated(prod);
    } catch (err) {
      errBox.textContent = "Error: " + err.message;
      errBox.style.display = "flex";
    }
  };

  openModal("quickAddProductModal");
  setTimeout(() => { modal.querySelector("#qa_name").focus(); }, 30);
}

function initBulkSelection(tableSelector, selectAllId, countElId, deleteBtnId) {
  const table = document.querySelector(tableSelector);
  const selectAll = document.getElementById(selectAllId);
  const countEl = document.getElementById(countElId);
  const delBtn = document.getElementById(deleteBtnId);
  if (!table || !selectAll) return;

  function sync() {
    const boxes = Array.from(table.querySelectorAll("tbody input.row-chk"));
    const checked = boxes.filter((b) => b.checked);
    selectAll.checked = boxes.length > 0 && checked.length === boxes.length;
    selectAll.indeterminate = checked.length > 0 && checked.length < boxes.length;
    if (countEl) countEl.textContent = checked.length;
    if (delBtn) delBtn.disabled = checked.length === 0;
  }

  selectAll.addEventListener("change", () => {
    table.querySelectorAll("tbody input.row-chk").forEach((b) => {
      b.checked = selectAll.checked;
    });
    sync();
  });
  table.addEventListener("change", (e) => {
    if (e.target.classList.contains("row-chk")) sync();
  });
  sync();
}

// =========================================================================
// WhatsApp Invoice Share (Direct Customer Chat + Auto PNG Copy & Download)
// =========================================================================
function normalizeWaPhone(raw) {
  let d = String(raw || "").replace(/\D/g, "");
  if (d.length === 11 && d.startsWith("0")) d = d.slice(1);
  if (d.length === 10) d = "91" + d;
  return d.length >= 11 ? d : "";
}

function showAppToast(msg, durationMs = 6500) {
  let el = document.getElementById("appFloatingToast");
  if (!el) {
    el = document.createElement("div");
    el.id = "appFloatingToast";
    el.className = "no-print";
    el.style.cssText = "position:fixed;bottom:18px;right:18px;z-index:9999;max-width:460px;background:#0F172A;color:#FFFFFF;padding:11px 15px;border-radius:10px;font-size:12.5px;line-height:1.45;box-shadow:0 12px 30px rgba(15,23,42,0.28);border-left:4px solid #25D366;display:none;";
    document.body.appendChild(el);
  }
  el.innerHTML = msg;
  el.style.display = "block";
  clearTimeout(window.__waToastTimer);
  window.__waToastTimer = setTimeout(() => { el.style.display = "none"; }, durationMs);
}

function buildWaInvoiceText(bundle) {
  const s = bundle.sale || {};
  const c = bundle.company || {};
  const items = bundle.items || [];
  const dmy = (s.sale_date || "").split("-").length === 3 ? s.sale_date.split("-").reverse().join("/") : (s.sale_date || "");
  const lines = [
    `*${c.company_name || "Medical Wholesaler Management"}*`,
    `GST INVOICE: *${s.invoice_no || ""}* | Date: ${dmy}`,
    `Party: *M/s ${s.shop_name || ""}*`,
    `--------------------------------`,
  ];
  items.forEach((it, idx) => {
    const qty = Number(it.qty || 0);
    const free = Number(it.free_qty || 0);
    const qtyTxt = free > 0 ? `${qty}+${free}` : `${qty}`;
    const rate = Number(it.rate ?? it.sale_rate ?? 0).toFixed(2);
    const net = Number(it.line_total || it.net_rate || 0).toFixed(2);
    lines.push(`${idx + 1}. ${it.product_name} (${qtyTxt} x ₹${rate}) = *₹${net}*`);
  });
  const pending = Number((bundle.cust_fin && bundle.cust_fin.pending) || 0);
  lines.push(`--------------------------------`);
  lines.push(`Subtotal: ₹${Number(s.subtotal || 0).toFixed(2)} | Disc: ₹${Number(s.discount_total || 0).toFixed(2)}`);
  lines.push(`GST (${s.tax_type || "CGST+SGST"}): ₹${Number(s.tax_total || 0).toFixed(2)}`);
  lines.push(`*NET AMOUNT: ₹${Number(s.grand_total || 0).toFixed(2)}*`);
  lines.push(`Paid: ₹${Number(s.paid_amount || 0).toFixed(2)} | *Bill Due: ₹${Number(s.due_amount || 0).toFixed(2)}*`);
  if (pending > 0.5) lines.push(`Total Shop Pending: *₹${pending.toFixed(2)}*`);
  if (c.upi_id) lines.push(`UPI Pay (Any Amount): ${c.upi_id}`);
  lines.push(`Thank you for your business!`);
  return lines.join("\n");
}

function loadImgSafe(src) {
  return new Promise((resolve) => {
    if (!src) return resolve(null);
    const img = new Image();
    let done = false;
    const finish = (res) => { if (!done) { done = true; resolve(res); } };
    img.onload = () => finish(img);
    img.onerror = () => finish(null);
    setTimeout(() => finish(null), 700);
    img.src = src;
  });
}

async function renderInvoicePngBlob(bundle) {
  const s = bundle.sale || {};
  const c = bundle.company || {};
  const items = bundle.items || [];
  const gstRows = bundle.gst_summary || [];
  const dmy = (s.sale_date || "").split("-").length === 3 ? s.sale_date.split("-").reverse().join("/") : (s.sale_date || "");

  const W = 1160;
  const M = 22;
  const BW = W - M * 2;
  const rowH = 26;
  const itemsH = Math.max(items.length, 2) * rowH + 30;
  const H = 26 + 150 + itemsH + 178 + 56 + M * 2;

  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = "#0F172A";
  ctx.fillStyle = "#0F172A";
  ctx.textBaseline = "middle";

  let y = M;
  ctx.lineWidth = 2;
  ctx.strokeRect(M, M, BW, H - M * 2);

  // Top Strip
  ctx.fillStyle = "#F8FAFC";
  ctx.fillRect(M + 1, y + 1, BW - 2, 28);
  ctx.fillStyle = "#0F172A";
  ctx.font = "bold 14px Arial, sans-serif";
  ctx.fillText(s.payment_status === "PAID" && s.payment_mode === "Cash" ? "CASH" : "CREDIT", M + 10, y + 15);
  ctx.textAlign = "center";
  ctx.font = "bold 16px Arial, sans-serif";
  ctx.fillText("GST INVOICE", W / 2, y + 15);
  ctx.textAlign = "right";
  ctx.font = "bold 14px Arial, sans-serif";
  ctx.fillText("ORIGINAL", M + BW - 10, y + 15);
  ctx.textAlign = "left";
  y += 28;
  ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(M + BW, y); ctx.stroke();

  // Party Row
  const splitX = M + Math.round(BW * 0.56);
  const partyH = 148;
  ctx.beginPath(); ctx.moveTo(splitX, y); ctx.lineTo(splitX, y + partyH); ctx.stroke();
  ctx.font = "bold 18px Arial, sans-serif";
  ctx.fillText(String(c.company_name || "MEDICAL WHOLESALER MANAGEMENT").toUpperCase(), M + 10, y + 20);
  ctx.font = "12px Arial, sans-serif";
  ctx.fillText(String(c.address || "").slice(0, 74), M + 10, y + 44);
  ctx.fillText(`Phone : ${c.phone || "-"}`, M + 10, y + 66);
  ctx.fillText(`GST NO : ${c.gstin || "-"}     BCDA : ${c.bcda_no || "-"}`, M + 10, y + 88);
  ctx.fillText(`D.L. No. : ${c.dl_no || "-"}`, M + 10, y + 110);

  ctx.font = "bold 14px Arial, sans-serif";
  ctx.fillText(`Inv. No. : ${s.invoice_no || ""}`, splitX + 12, y + 20);
  ctx.textAlign = "right";
  ctx.fillText(`Date : ${dmy}`, M + BW - 10, y + 20);
  ctx.textAlign = "left";
  ctx.fillText(`M/s  ${s.shop_name || ""}`, splitX + 12, y + 44);
  ctx.font = "12px Arial, sans-serif";
  ctx.fillText(String(s.cust_address || s.cust_city || "-").slice(0, 56), splitX + 12, y + 66);
  ctx.fillText(`D.L. No : ${s.cust_dl || "-"}          PH : ${s.cust_phone || "-"}`, splitX + 12, y + 88);
  ctx.fillText(`GST No : ${s.cust_gstin || "-"}`, splitX + 12, y + 110);
  ctx.fillText(`MODE : ${s.payment_mode || "Credit"}`, splitX + 12, y + 132);
  y += partyH;
  ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(M + BW, y); ctx.stroke();

  // Items Header
  const cols = [
    { lbl: "QTY.+F/R", w: 72, align: "center" },
    { lbl: "UNIT", w: 58, align: "left" },
    { lbl: "HSN", w: 74, align: "left" },
    { lbl: "DESCRIPTION", w: 266, align: "left" },
    { lbl: "BATCH NO.", w: 100, align: "left" },
    { lbl: "EXP", w: 58, align: "center" },
    { lbl: "MFG", w: 68, align: "left" },
    { lbl: "MRP", w: 68, align: "right" },
    { lbl: "S.RATE", w: 70, align: "right" },
    { lbl: "DIS%", w: 52, align: "right" },
    { lbl: "AMOUNT", w: 80, align: "right" },
    { lbl: "GST%", w: 50, align: "right" },
    { lbl: "NET RATE", w: 100, align: "right" },
  ];
  ctx.fillStyle = "#F1F5F9";
  ctx.fillRect(M + 1, y + 1, BW - 2, 28);
  ctx.fillStyle = "#0F172A";
  ctx.font = "bold 11px Arial, sans-serif";
  let cx = M;
  cols.forEach((col, i) => {
    if (i > 0) {
      ctx.beginPath(); ctx.moveTo(cx, y); ctx.lineTo(cx, y + itemsH); ctx.stroke();
    }
    if (col.align === "right") { ctx.textAlign = "right"; ctx.fillText(col.lbl, cx + col.w - 5, y + 15); }
    else if (col.align === "center") { ctx.textAlign = "center"; ctx.fillText(col.lbl, cx + col.w / 2, y + 15); }
    else { ctx.textAlign = "left"; ctx.fillText(col.lbl, cx + 5, y + 15); }
    cx += col.w;
  });
  ctx.textAlign = "left";
  ctx.beginPath(); ctx.moveTo(M, y + 29); ctx.lineTo(M + BW, y + 29); ctx.stroke();

  ctx.font = "11.5px Arial, sans-serif";
  items.forEach((it, idx) => {
    const ry = y + 30 + idx * rowH;
    const qtyTxt = Number(it.free_qty || 0) > 0 ? `${Number(it.qty || 0)}+${Number(it.free_qty || 0)}` : `${Number(it.qty || 0)}`;
    const expStr = (it.expiry_date || "").split("-").length === 2 ? `${it.expiry_date.split("-")[1]}/${it.expiry_date.split("-")[0].slice(2)}` : (it.expiry_date || "");
    const vals = [
      qtyTxt,
      String(it.pack_size || "-").slice(0, 7),
      String(it.hsn_code || "3004").slice(0, 9),
      String(it.product_name || "").slice(0, 31),
      String(it.batch_no || "").slice(0, 12),
      expStr,
      String(it.mfg || it.manufacturer || "-").slice(0, 8),
      Number(it.mrp || 0).toFixed(2),
      Number(it.rate ?? it.sale_rate ?? 0).toFixed(2),
      Number(it.discount_pct || 0).toFixed(1),
      Number(it.gross_amount || 0).toFixed(2),
      Number(it.gst_rate || 0).toFixed(1),
      Number(it.line_total || it.net_rate || 0).toFixed(2),
    ];
    let rx = M;
    cols.forEach((col, i) => {
      if (col.align === "right") { ctx.textAlign = "right"; ctx.fillText(vals[i], rx + col.w - 5, ry + 13); }
      else if (col.align === "center") { ctx.textAlign = "center"; ctx.fillText(vals[i], rx + col.w / 2, ry + 13); }
      else { ctx.textAlign = "left"; ctx.fillText(vals[i], rx + 5, ry + 13); }
      rx += col.w;
    });
  });
  ctx.textAlign = "left";
  y += itemsH;
  ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(M + BW, y); ctx.stroke();

  // Bottom Summary + QR + Totals
  const botH = 178;
  const totX = M + Math.round(BW * 0.67);
  ctx.beginPath(); ctx.moveTo(totX, y); ctx.lineTo(totX, y + botH); ctx.stroke();
  const qrSplitX = M + 420;
  ctx.beginPath(); ctx.moveTo(qrSplitX, y); ctx.lineTo(qrSplitX, y + botH - 34); ctx.stroke();

  ctx.font = "bold 11px Arial, sans-serif";
  ctx.fillText("CLASS         TAXABLE          CGST/IGST          SGST", M + 10, y + 18);
  ctx.beginPath(); ctx.moveTo(M, y + 30); ctx.lineTo(qrSplitX, y + 30); ctx.stroke();
  ctx.font = "11px Arial, sans-serif";
  gstRows.slice(0, 4).forEach((entry, i) => {
    const rate = entry[0], g = entry[1] || {};
    const gy = y + 48 + i * 22;
    ctx.fillText(`GST ${Math.round(rate)}%`, M + 10, gy);
    ctx.fillText(Number(g.taxable || 0).toFixed(2), M + 105, gy);
    ctx.fillText(Number(s.tax_type === "IGST" ? g.total_gst : g.cgst || 0).toFixed(2), M + 215, gy);
    ctx.fillText(s.tax_type === "IGST" ? "-" : Number(g.sgst || 0).toFixed(2), M + 335, gy);
  });

  // QR on Canvas
  const qrImg = await loadImgSafe(c.qr_src);
  if (qrImg) {
    try { ctx.drawImage(qrImg, qrSplitX + 16, y + 20, 96, 96); } catch {}
  }
  ctx.font = "bold 12px Arial, sans-serif";
  ctx.fillText("SCAN & PAY (UPI)", qrSplitX + 124, y + 48);
  ctx.font = "11px Arial, sans-serif";
  ctx.fillText(c.upi_id || "GPay / PhonePe / Paytm", qrSplitX + 124, y + 72);
  ctx.fillStyle = "#475569";
  ctx.fillText("Account QR (Partial/Full OK)", qrSplitX + 124, y + 92);
  ctx.fillStyle = "#0F172A";

  // Words bar
  ctx.beginPath(); ctx.moveTo(M, y + botH - 34); ctx.lineTo(totX, y + botH - 34); ctx.stroke();
  ctx.font = "bold 11.5px Arial, sans-serif";
  ctx.fillText(`[${String(bundle.words || "").slice(0, 74)}]`, M + 10, y + botH - 17);

  // Right Totals
  const totPairs = [
    ["TOTAL", Number(s.subtotal || 0).toFixed(2)],
    ["Less Discount", Number(s.discount_total || 0).toFixed(2)],
    [s.tax_type === "IGST" ? "IGST PAYABLE" : "CGST+SGST", Number(s.tax_total || 0).toFixed(2)],
    ["ROUND OFF", (Number(s.round_off || 0) >= 0 ? "+" : "") + Number(s.round_off || 0).toFixed(2)],
    ["CREDIT NOTE", Number(s.credit_note || 0).toFixed(2)],
  ];
  totPairs.forEach((p, i) => {
    const ty = y + 20 + i * 22;
    ctx.font = i === 0 ? "bold 12px Arial, sans-serif" : "12px Arial, sans-serif";
    ctx.fillText(p[0], totX + 12, ty);
    ctx.textAlign = "right";
    ctx.fillText(p[1], M + BW - 12, ty);
    ctx.textAlign = "left";
  });
  ctx.fillStyle = "#F8FAFC";
  ctx.fillRect(totX + 1, y + botH - 42, M + BW - totX - 2, 41);
  ctx.fillStyle = "#0F172A";
  ctx.beginPath(); ctx.moveTo(totX, y + botH - 42); ctx.lineTo(M + BW, y + botH - 42); ctx.stroke();
  ctx.font = "bold 16px Arial, sans-serif";
  ctx.fillText("NET AMT", totX + 12, y + botH - 21);
  ctx.textAlign = "right";
  ctx.fillText(`₹${Number(s.grand_total || 0).toFixed(2)}`, M + BW - 12, y + botH - 21);
  ctx.textAlign = "left";

  y += botH;
  ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(M + BW, y); ctx.stroke();

  // Footer
  ctx.font = "11px Arial, sans-serif";
  ctx.fillText(`All Subject to ${c.jurisdiction || "LOCAL"} Jurisdiction only.   |   Paid: ₹${Number(s.paid_amount || 0).toFixed(2)}   |   Bill Due: ₹${Number(s.due_amount || 0).toFixed(2)}`, M + 10, y + 20);
  ctx.font = "bold 12px Arial, sans-serif";
  ctx.textAlign = "right";
  ctx.fillText(`For ${String(c.company_name || "MEDICAL WHOLESALER MANAGEMENT").toUpperCase()}`, M + BW - 10, y + 20);

  return new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
}

async function launchWhatsAppWithInvoice(bundle, phoneSaveFn, preOpenedWin = null) {
  const s = bundle.sale || {};
  let rawPhone = (s.cust_phone || "").trim();
  let waPhone = normalizeWaPhone(rawPhone);
  if (!waPhone) {
    const entered = prompt(`"${s.shop_name || "Customer"}" ka WhatsApp mobile number daalein (10 digits):`, rawPhone);
    if (entered === null) {
      if (preOpenedWin && !preOpenedWin.closed) preOpenedWin.close();
      return;
    }
    waPhone = normalizeWaPhone(entered);
    if (!waPhone) {
      if (preOpenedWin && !preOpenedWin.closed) preOpenedWin.close();
      alert("Valid 10-digit WhatsApp mobile number daalein.");
      return;
    }
    s.cust_phone = entered.trim();
    if (phoneSaveFn) phoneSaveFn(s.customer_id, s.cust_phone);
  }

  // Use pre-opened window if provided (from async fetch), else open synchronously right now
  const waWin = (preOpenedWin && !preOpenedWin.closed) ? preOpenedWin : window.open("about:blank", "_blank");
  if (waWin) {
    try {
      waWin.document.write("<html><body style='font-family:sans-serif;padding:40px;text-align:center;'><h3>Opening WhatsApp Chat & Preparing Invoice...</h3></body></html>");
    } catch {}
  }

  let copiedImg = false;
  if (!bundle.pdf_clipboard_copied) {
    try {
      const pngBlob = await renderInvoicePngBlob(bundle);
      if (pngBlob && navigator.clipboard && window.ClipboardItem) {
        try {
          await navigator.clipboard.write([new ClipboardItem({ "image/png": pngBlob })]);
          copiedImg = true;
        } catch {}
      }
    } catch {}
  }

  const waText = buildWaInvoiceText(bundle);
  const waUrl = `https://wa.me/${waPhone}?text=${encodeURIComponent(waText)}`;
  if (waWin) waWin.location.href = waUrl;
  else window.open(waUrl, "_blank", "noopener");

  if (bundle.pdf_clipboard_copied) {
    showAppToast(
      `<strong>WhatsApp Chat Opened (+${waPhone})</strong><br>` +
      `Real PDF <b>${bundle.pdf_filename || "Invoice.pdf"}</b> Clipboard par copy ho gaya hai (bina folder popup ke)!<br>` +
      `<span style="color:#86EFAC;">WhatsApp me sirf <b>Ctrl+V</b> (Paste) dabao -> PDF sidha attach ho jayega, phir Send karo.</span>`
    );
  } else {
    showAppToast(
      `<strong>WhatsApp Chat Opened (+${waPhone})</strong><br>` +
      `GST Bill text pre-fill ho gaya hai (sirf Send dabao).` +
      (copiedImg ? `<br><span style="color:#86EFAC;">Bill Photo clipboard par copied hai — <b>Ctrl+V</b> se attach kar sakte hain.</span>` : ``)
    );
  }
}

async function sendSaleOnWhatsApp(saleId, btnEl) {
  const isWaba = btnEl && btnEl.dataset.waba === "1";
  let phoneOverride = (btnEl && btnEl.dataset.phone ? btnEl.dataset.phone.trim() : "");
  const shopName = (btnEl && btnEl.dataset.shop) || "Customer";
  const custId = btnEl && btnEl.dataset.custId;

  if (isWaba) {
    let waDigits = normalizeWaPhone(phoneOverride);
    if (!waDigits) {
      const entered = prompt(`"${shopName}" ka WhatsApp mobile number daalein (10 digits):`, phoneOverride);
      if (entered === null) return;
      waDigits = normalizeWaPhone(entered);
      if (!waDigits) { alert("Valid 10-digit WhatsApp mobile number daalein."); return; }
      phoneOverride = entered.trim();
      if (btnEl) btnEl.dataset.phone = phoneOverride;
      if (custId) {
        fetch(`/api/customers/${custId}/phone`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ phone: phoneOverride }),
        });
      }
    }
    if (btnEl) btnEl.disabled = true;
    try {
      const res = await fetch(`/api/sales/${saleId}/whatsapp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: phoneOverride }),
      });
      const data = await res.json();
      if (!data.ok) {
        alert("WhatsApp Cloud API Error: " + (data.error || "Failed to send PDF"));
        return;
      }
      showAppToast(
        `<strong>PDF Sent on WhatsApp (+${data.phone})!</strong><br>` +
        `<span style="color:#86EFAC;"><b>${data.filename}</b> sidha ${shopName} ke WhatsApp par chala gaya.</span>`
      );
    } finally {
      if (btnEl) btnEl.disabled = false;
    }
    return;
  }

  if (btnEl) btnEl.disabled = true;
  // Open popup window synchronously on click so Chromium never blocks it after await fetch()
  const preWin = window.open("about:blank", "_blank");
  if (preWin) {
    try {
      preWin.document.write("<html><body style='font-family:sans-serif;padding:40px;text-align:center;'><h3>Preparing PDF & Opening WhatsApp Chat...</h3></body></html>");
    } catch {}
  }
  try {
    const res = await fetch(`/api/sales/${saleId}/whatsapp`);
    const bundle = await res.json();
    if (!bundle.ok) {
      if (preWin && !preWin.closed) preWin.close();
      alert(bundle.error || "Unable to load invoice for WhatsApp.");
      return;
    }
    await launchWhatsAppWithInvoice(bundle, (cId, phone) => {
      if (btnEl) btnEl.dataset.phone = phone;
      fetch(`/api/customers/${cId}/phone`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone }),
      });
    }, preWin);
  } catch (err) {
    if (preWin && !preWin.closed) preWin.close();
    alert("Error opening WhatsApp: " + err.message);
  } finally {
    if (btnEl) btnEl.disabled = false;
  }
}
