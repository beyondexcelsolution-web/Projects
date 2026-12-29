/* Bricks Plant Manager — Clickable Helpers & Live Auto-Calculations */

document.addEventListener("DOMContentLoaded", () => {
  const toggleBtn = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("appSidebar");
  if (toggleBtn && sidebar) {
    toggleBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
  }

  // Clickable table rows
  document.querySelectorAll("tr[data-href]").forEach((row) => {
    row.addEventListener("click", (e) => {
      if (e.target.closest("a, button, input, select, form")) return;
      window.location.href = row.dataset.href;
    });
  });

  // Modals
  document.querySelectorAll("[data-open-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const m = document.getElementById(btn.getAttribute("data-open-modal"));
      if (m) m.classList.add("open");
    });
  });
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const m = btn.closest(".modal-backdrop");
      if (m) m.classList.remove("open");
    });
  });
  document.querySelectorAll(".modal-backdrop").forEach((bg) => {
    bg.addEventListener("click", (e) => {
      if (e.target === bg) bg.classList.remove("open");
    });
  });

  // Live table search
  document.querySelectorAll("[data-search-table]").forEach((inp) => {
    const tbl = document.getElementById(inp.getAttribute("data-search-table"));
    if (!tbl) return;
    inp.addEventListener("input", () => {
      const q = inp.value.trim().toLowerCase();
      tbl.querySelectorAll("tbody tr").forEach((tr) => {
        tr.style.display = tr.textContent.toLowerCase().includes(q) ? "" : "none";
      });
    });
  });

  initPlantCalculator();
  initLabourSheet();
  initTransportCalculator();
  initSelectableTables();
});

function fmtINR(v) {
  const n = Number(v) || 0;
  return "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

// Page 1: Bricks Plant Live Remaining Stock & Labour Charge Auto-Helper
function initPlantCalculator() {
  const madeEl = document.getElementById("plBricksMade");
  const soldEl = document.getElementById("plBricksSold");
  const labEl = document.getElementById("plLabourCharge");
  const stockPrev = document.getElementById("plStockPreview");
  const cemPrev = document.getElementById("plCementPreview");
  const costPrev = document.getElementById("plCostPreview");
  const cemInEl = document.getElementById("plCementIn");
  const cemUsedEl = document.getElementById("plCementUsed");
  const rakhadEl = document.getElementById("plRakhad");
  const cemCostEl = document.getElementById("plCementCost");
  const otherEl = document.getElementById("plOther");
  if (!madeEl || !stockPrev) return;

  const baseStock = parseInt(stockPrev.dataset.currentStock, 10) || 0;
  const baseCement = parseFloat(cemPrev?.dataset.currentCementStock) || 0;
  const defRate = parseFloat(madeEl.dataset.defaultRate) || 800;

  let manualLabEdit = false;
  if (labEl) {
    labEl.addEventListener("input", () => {
      manualLabEdit = true;
      updatePreview();
    });
  }

  function updatePreview() {
    const made = parseInt(madeEl.value, 10) || 0;
    const sold = parseInt(soldEl?.value, 10) || 0;
    const nextStock = baseStock + made - sold;
    stockPrev.textContent = nextStock.toLocaleString("en-IN") + " Bricks";

    if (cemPrev) {
      const cIn = parseFloat(cemInEl?.value) || 0;
      const cUsed = parseFloat(cemUsedEl?.value) || 0;
      const nextCem = baseCement + cIn - cUsed;
      cemPrev.textContent = nextCem.toLocaleString("en-IN", { maximumFractionDigits: 2 }) + " बोरी";
    }

    const lab = parseFloat(labEl?.value) || 0;
    const rak = parseFloat(rakhadEl?.value) || 0;
    const cem = parseFloat(cemCostEl?.value) || 0;
    const oth = parseFloat(otherEl?.value) || 0;
    if (costPrev) costPrev.textContent = fmtINR(lab + rak + cem + oth);
  }

  madeEl.addEventListener("input", () => {
    if (!manualLabEdit && labEl) {
      const made = parseInt(madeEl.value, 10) || 0;
      const calc = (made / 1000) * defRate;
      labEl.value = made > 0 ? Number(calc.toFixed(2)) : "";
    }
    updatePreview();
  });

  [soldEl, cemInEl, cemUsedEl, rakhadEl, cemCostEl, otherEl].forEach((el) => {
    if (el) el.addEventListener("input", updatePreview);
  });
  updatePreview();
}

// Page 2: Labour Attendance (40+ workers) One-Click A / P / H & Live Totals
function initLabourSheet() {
  const tbl = document.getElementById("labourAttTable");
  if (!tbl) return;

  function recalcRow(tr) {
    const st = tr.querySelector(".att-status-input")?.value || "P";
    const rate = parseFloat(tr.querySelector(".att-rate-input")?.value) || 0;
    const wage = st === "P" ? rate : (st === "H" ? rate / 2 : 0);
    const wageEl = tr.querySelector(".att-wage-display");
    if (wageEl) {
      wageEl.textContent = fmtINR(wage);
      wageEl.dataset.val = wage;
    }
    tr.classList.remove("att-row-absent", "att-row-half");
    if (st === "A") tr.classList.add("att-row-absent");
    if (st === "H") tr.classList.add("att-row-half");
  }

  function recalcTotals() {
    let p = 0, h = 0, a = 0, totWage = 0, totAdv = 0;
    tbl.querySelectorAll("tbody tr[data-labour-id]").forEach((tr) => {
      const st = tr.querySelector(".att-status-input")?.value || "P";
      if (st === "P") p++;
      else if (st === "H") h++;
      else a++;
      totWage += parseFloat(tr.querySelector(".att-wage-display")?.dataset.val) || 0;
      totAdv += parseFloat(tr.querySelector(".att-adv-input")?.value) || 0;
    });
    const setTxt = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
    setTxt("sumP", p);
    setTxt("sumH", h);
    setTxt("sumA", a);
    setTxt("sumWage", fmtINR(totWage));
    setTxt("sumAdv", fmtINR(totAdv));
  }

  tbl.querySelectorAll("tbody tr[data-labour-id]").forEach((tr) => {
    tr.querySelectorAll(".att-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const val = btn.dataset.status;
        tr.querySelector(".att-status-input").value = val;
        tr.querySelectorAll(".att-btn").forEach((b) => b.classList.remove("active-P", "active-H", "active-A"));
        btn.classList.add("active-" + val);
        recalcRow(tr);
        recalcTotals();
      });
    });

    tr.querySelectorAll("input").forEach((inp) => {
      inp.addEventListener("input", () => {
        recalcRow(tr);
        recalcTotals();
      });
    });

    recalcRow(tr);
  });

  const btnAllP = document.getElementById("markAllPresent");
  if (btnAllP) {
    btnAllP.addEventListener("click", () => {
      tbl.querySelectorAll("tbody tr[data-labour-id] .att-btn[data-status='P']").forEach((b) => b.click());
    });
  }
  const btnAllA = document.getElementById("markAllAbsent");
  if (btnAllA) {
    btnAllA.addEventListener("click", () => {
      tbl.querySelectorAll("tbody tr[data-labour-id] .att-btn[data-status='A']").forEach((b) => b.click());
    });
  }
  recalcTotals();
}

// Page 4: Transport Live Net Saving Preview (Bhada - Diesel)
function initTransportCalculator() {
  const dieselEl = document.getElementById("trDiesel");
  const bhadaEl = document.getElementById("trBhada");
  const netPrev = document.getElementById("trNetPreview");
  if (!dieselEl || !bhadaEl || !netPrev) return;

  function calc() {
    const d = parseFloat(dieselEl.value) || 0;
    const b = parseFloat(bhadaEl.value) || 0;
    const net = b - d;
    netPrev.textContent = fmtINR(net);
    netPrev.className = net >= 0 ? "text-green fw-bold" : "text-red fw-bold";
  }
  dieselEl.addEventListener("input", calc);
  bhadaEl.addEventListener("input", calc);
  calc();
}

// Reusable Select-All & Bulk Delete helper for all tables
function initSelectableTables() {
  document.querySelectorAll("table[data-bulk-url]").forEach((tbl) => {
    const bulkUrl = tbl.dataset.bulkUrl;
    const fieldName = tbl.dataset.bulkField || "ids";
    const selectAllCb = tbl.querySelector("[data-select-all]");
    const btnSelector = tbl.dataset.bulkBtn;
    const bulkBtn = btnSelector ? document.querySelector(btnSelector) : null;

    function getVisibleRowCbs() {
      return Array.from(tbl.querySelectorAll("tbody tr")).filter(
        (tr) => tr.style.display !== "none"
      ).map((tr) => tr.querySelector(".row-select-cb")).filter(Boolean);
    }

    function getCheckedCbs() {
      return Array.from(tbl.querySelectorAll(".row-select-cb:checked"));
    }

    function syncUI() {
      const checked = getCheckedCbs();
      const visible = getVisibleRowCbs();
      if (selectAllCb) {
        selectAllCb.checked = visible.length > 0 && visible.every((cb) => cb.checked);
        selectAllCb.indeterminate = !selectAllCb.checked && checked.length > 0;
      }
      if (bulkBtn) {
        bulkBtn.disabled = checked.length === 0;
        const cntSpan = bulkBtn.querySelector(".bulk-count");
        if (cntSpan) cntSpan.textContent = checked.length > 0 ? ` (${checked.length})` : "";
      }
    }

    if (selectAllCb) {
      selectAllCb.addEventListener("change", () => {
        const checked = selectAllCb.checked;
        getVisibleRowCbs().forEach((cb) => { cb.checked = checked; });
        syncUI();
      });
    }

    tbl.addEventListener("change", (e) => {
      if (e.target.classList.contains("row-select-cb")) {
        syncUI();
      }
    });

    if (bulkBtn) {
      bulkBtn.addEventListener("click", () => {
        const checked = getCheckedCbs();
        if (!checked.length) return;
        const msg = bulkBtn.dataset.confirm || `Delete ${checked.length} selected record(s)?`;
        if (!confirm(msg)) return;

        const form = document.createElement("form");
        form.method = "POST";
        form.action = bulkUrl;
        checked.forEach((cb) => {
          const inp = document.createElement("input");
          inp.type = "hidden";
          inp.name = fieldName;
          inp.value = cb.value;
          form.appendChild(inp);
        });
        document.body.appendChild(form);
        form.submit();
      });
    }

    syncUI();
  });
}
