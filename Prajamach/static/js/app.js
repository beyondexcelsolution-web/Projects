// Prajamach ERP Frontend Utilities

function toggleSidebar() {
  const sb = document.getElementById("sidebar");
  if (sb) sb.classList.toggle("open");
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add("open");
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("open");
}

document.addEventListener("click", (e) => {
  if (e.target.classList && e.target.classList.contains("modal-backdrop")) {
    e.target.classList.remove("open");
  }
});

// Trigger 2-Way Firebase Sync from Topbar or Settings
async function triggerFirebaseSync(btn) {
  const original = btn ? btn.innerHTML : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = "Syncing...";
  }
  try {
    const res = await fetch("/api/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ direction: "both" }),
    });
    const data = await res.json();
    alert((data.ok ? "SYNC SUCCESS: " : "SYNC INFO: ") + data.message);
    if (data.ok) window.location.reload();
  } catch (err) {
    alert("Sync request failed: " + err.message);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = original;
    }
  }
}

// Copy helper for PWA onboarding link/message
function copyTextValue(text, btn) {
  navigator.clipboard.writeText(text).then(() => {
    const old = btn.innerText;
    btn.innerText = "Copied!";
    setTimeout(() => (btn.innerText = old), 1800);
  });
}

// Invoice Line Item Builder (supports both Create & Super Admin Edit prefill)
function initInvoiceBuilder(productsList, mode, initialItems) {
  const tbody = document.getElementById("items-tbody");
  if (!tbody) return;

  const productMap = {};
  productsList.forEach((p) => (productMap[p.id] = p));

  function makeRow(prefill) {
    const tr = document.createElement("tr");
    const opts = productsList
      .map((p) => {
        const extra = mode === "sale" && p.avail_qty !== undefined ? ` [Stock: ${p.avail_qty}]` : "";
        const selAttr = prefill && prefill.product_id === p.id ? "selected" : "";
        return `<option value="${p.id}" ${selAttr}>${p.sku} - ${p.name}${extra}</option>`;
      })
      .join("");

    tr.innerHTML = `
      <td>
        <select name="product_id[]" class="item-prod" required>
          <option value="">-- Select Product --</option>
          ${opts}
        </select>
      </td>
      <td style="width:100px;"><input type="number" name="quantity[]" class="item-qty num" step="0.01" min="0.01" value="${prefill ? prefill.quantity : 1}" required></td>
      <td style="width:120px;"><input type="number" name="unit_price[]" class="item-rate num" step="0.01" min="0" value="${prefill ? prefill.unit_price : 0}" required></td>
      <td style="width:90px;"><input type="number" name="gst_rate[]" class="item-gst num" step="0.1" min="0" value="${prefill ? prefill.gst_rate : 0}"></td>
      <td class="num item-tax" style="width:110px;">0.00</td>
      <td class="num item-total" style="width:120px;font-weight:700;">0.00</td>
      <td style="width:48px;text-align:center;">
        <button type="button" class="btn btn-sm btn-outline remove-row" title="Remove">&times;</button>
      </td>
    `;

    const sel = tr.querySelector(".item-prod");
    const qtyEl = tr.querySelector(".item-qty");
    const rateEl = tr.querySelector(".item-rate");
    const gstEl = tr.querySelector(".item-gst");

    sel.addEventListener("change", () => {
      const p = productMap[sel.value];
      if (p) {
        rateEl.value = mode === "sale" ? p.sale_price : p.purchase_price;
        gstEl.value = p.gst_rate || 0;
        recalc();
      }
    });
    [qtyEl, rateEl, gstEl].forEach((el) => el.addEventListener("input", recalc));
    tr.querySelector(".remove-row").addEventListener("click", () => {
      if (tbody.querySelectorAll("tr").length > 1) {
        tr.remove();
        recalc();
      }
    });

    tbody.appendChild(tr);
  }

  function recalc() {
    let subtotal = 0;
    let taxTotal = 0;
    tbody.querySelectorAll("tr").forEach((tr) => {
      const qty = parseFloat(tr.querySelector(".item-qty").value) || 0;
      const rate = parseFloat(tr.querySelector(".item-rate").value) || 0;
      const gst = parseFloat(tr.querySelector(".item-gst").value) || 0;
      const base = qty * rate;
      const tax = (base * gst) / 100;
      const tot = base + tax;
      tr.querySelector(".item-tax").textContent = tax.toFixed(2);
      tr.querySelector(".item-total").textContent = tot.toFixed(2);
      subtotal += base;
      taxTotal += tax;
    });
    const disc = parseFloat(document.getElementById("bill-discount")?.value) || 0;
    let taxable = subtotal;
    let adjTax = taxTotal;
    let grand = Math.max(0, subtotal + taxTotal - disc);
    if (mode === "sale") {
      taxable = Math.max(0, subtotal - disc);
      adjTax = subtotal > 0 ? taxTotal * (taxable / subtotal) : 0;
      grand = taxable + adjTax;
    }

    const elSub = document.getElementById("sum-subtotal");
    const elTaxable = document.getElementById("sum-taxable");
    const elCgst = document.getElementById("sum-cgst");
    const elSgst = document.getElementById("sum-sgst");
    const elTax = document.getElementById("sum-tax");
    const elGrand = document.getElementById("sum-grand");
    if (elSub) elSub.textContent = subtotal.toFixed(2);
    if (elTaxable) elTaxable.textContent = taxable.toFixed(2);
    if (elCgst) elCgst.textContent = (adjTax / 2).toFixed(2);
    if (elSgst) elSgst.textContent = (adjTax / 2).toFixed(2);
    if (elTax) elTax.textContent = adjTax.toFixed(2);
    if (elGrand) elGrand.textContent = grand.toFixed(2);
  }

  document.getElementById("add-item-btn")?.addEventListener("click", () => makeRow(null));
  document.getElementById("bill-discount")?.addEventListener("input", recalc);
  document.getElementById("fill-full-paid")?.addEventListener("click", () => {
    const g = document.getElementById("sum-grand")?.textContent || "0";
    const paidInput = document.getElementById("bill-paid");
    if (paidInput) paidInput.value = g;
  });

  if (Array.isArray(initialItems) && initialItems.length > 0) {
    initialItems.forEach((it) => makeRow(it));
  } else {
    makeRow(null);
  }
  recalc();
}

// ---------------------------------------------------------------------------
// UNIVERSAL SELECT ALL, BULK DELETE, SINGLE DELETE & QUICK EDIT MODAL
// ---------------------------------------------------------------------------
function initBulkTableTools() {
  document.querySelectorAll("table[data-bulk-entity]").forEach((table) => {
    const entity = table.dataset.bulkEntity;
    const selectAll = table.querySelector(".select-all-cb");
    const bulkBtn = document.querySelector(`.btn-bulk-delete[data-entity="${entity}"]`);

    function syncCount() {
      const checked = Array.from(table.querySelectorAll(".row-cb:checked"));
      const all = Array.from(table.querySelectorAll(".row-cb"));
      if (selectAll) {
        selectAll.checked = all.length > 0 && checked.length === all.length;
        selectAll.indeterminate = checked.length > 0 && checked.length < all.length;
      }
      if (bulkBtn) {
        bulkBtn.style.display = checked.length > 0 ? "inline-flex" : "none";
        const span = bulkBtn.querySelector(".sel-count");
        if (span) span.textContent = String(checked.length);
      }
    }

    if (selectAll) {
      selectAll.addEventListener("change", () => {
        table.querySelectorAll(".row-cb").forEach((cb) => (cb.checked = selectAll.checked));
        syncCount();
      });
    }
    table.addEventListener("change", (e) => {
      if (e.target && e.target.classList.contains("row-cb")) syncCount();
    });

    if (bulkBtn) {
      bulkBtn.addEventListener("click", async () => {
        const ids = Array.from(table.querySelectorAll(".row-cb:checked")).map((cb) => cb.value);
        if (!ids.length) return;
        if (!confirm(`Delete ${ids.length} selected record(s)? This cannot be undone.`)) return;
        await executeBulkDelete(entity, ids);
      });
    }
    syncCount();
  });
}

async function deleteSingleRecord(entity, id) {
  if (!confirm("Delete this record? This cannot be undone.")) return;
  await executeBulkDelete(entity, [id]);
}

async function deleteAndRedirect(entity, id, redirectUrl) {
  if (!confirm("Delete this record? This cannot be undone.")) return;
  try {
    const res = await fetch("/api/records/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entity, ids: [id] }),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) {
      alert(d.error || "Could not delete record.");
      return;
    }
    window.location.href = redirectUrl;
  } catch (err) {
    alert("Delete failed: " + err.message);
  }
}

async function executeBulkDelete(entity, ids) {
  try {
    const res = await fetch("/api/records/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entity, ids }),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) {
      alert(d.error || "Could not delete selected records.");
      return;
    }
    window.location.reload();
  } catch (err) {
    alert("Delete failed: " + err.message);
  }
}

let _qeCtx = null;

function openQuickEdit(entity, id, title, fields) {
  const modal = document.getElementById("quickEditModal");
  const fieldsBox = document.getElementById("qeFields");
  const titleEl = document.getElementById("qeTitle");
  if (!modal || !fieldsBox) return;

  _qeCtx = { entity, id };
  titleEl.textContent = title || "Edit Record";
  fieldsBox.innerHTML = fields
    .map((f) => {
      const val = f.value === null || f.value === undefined ? "" : String(f.value);
      const esc = val.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
      if (f.type === "select") {
        const opts = (f.options || [])
          .map((o) => {
            const ov = typeof o === "object" ? o.value : o;
            const ol = typeof o === "object" ? o.label : o;
            return `<option value="${String(ov).replace(/"/g, "&quot;")}" ${String(ov) === val ? "selected" : ""}>${ol}</option>`;
          })
          .join("");
        return `<div class="form-group"><label>${f.label}</label><select name="${f.name}">${opts}</select></div>`;
      }
      if (f.type === "textarea") {
        return `<div class="form-group"><label>${f.label}</label><textarea name="${f.name}" rows="2">${esc}</textarea></div>`;
      }
      const step = f.type === "number" ? 'step="any"' : "";
      return `<div class="form-group"><label>${f.label}</label><input type="${f.type || "text"}" name="${f.name}" value="${esc}" ${step}></div>`;
    })
    .join("");
  modal.style.display = "flex";
}

function closeQuickEdit() {
  const modal = document.getElementById("quickEditModal");
  if (modal) modal.style.display = "none";
  _qeCtx = null;
}

document.addEventListener("DOMContentLoaded", () => {
  initBulkTableTools();
  const qeForm = document.getElementById("quickEditForm");
  if (qeForm) {
    qeForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!_qeCtx) return;
      const btn = document.getElementById("qeSaveBtn");
      if (btn) { btn.disabled = true; btn.textContent = "Saving..."; }
      const data = {};
      new FormData(qeForm).forEach((v, k) => (data[k] = v));
      try {
        const res = await fetch("/api/records/quick-edit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ entity: _qeCtx.entity, id: _qeCtx.id, fields: data }),
        });
        const d = await res.json();
        if (!res.ok || !d.ok) {
          alert(d.error || "Could not save changes.");
          return;
        }
        closeQuickEdit();
        window.location.reload();
      } catch (err) {
        alert("Save error: " + err.message);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = "Save Changes"; }
      }
    });
  }
});
