// order_calculator.js - High-speed calculation engine for PRINTER FLEX ERP

let flexRows = [];
let digitalRows = [];
let offsetRows = [];
let otherRows = [];
let splitReceipts = [];

function getFlexRateForMedia(mediaName) {
    if (typeof currentCustomerMediaRates !== 'undefined' && currentCustomerMediaRates && currentCustomerMediaRates[mediaName]) {
        return parseFloat(currentCustomerMediaRates[mediaName]);
    }
    if (currentCustomerCustomRate) {
        return parseFloat(currentCustomerCustomRate);
    }
    const m = FLEX_MEDIAS.find(item => item.name === mediaName);
    return m ? parseFloat(m.rate) : 10.0;
}

function getCustomOrOtherRate(itemName) {
    if (!itemName) return null;
    if (typeof currentCustomerMediaRates !== 'undefined' && currentCustomerMediaRates && currentCustomerMediaRates[itemName]) {
        return parseFloat(currentCustomerMediaRates[itemName]);
    }
    if (typeof OTHER_MEDIAS !== 'undefined' && OTHER_MEDIAS) {
        const m = OTHER_MEDIAS.find(item => item.name === itemName);
        if (m) return parseFloat(m.rate);
    }
    return null;
}

function reapplyCustomerRatesToRows() {
    flexRows.forEach(r => {
        if (!r._manual_rate) {
            r.rate_per_sqft = getFlexRateForMedia(r.media_name);
            r.base_amount = Math.round((r.total_sqft * r.rate_per_sqft) * 100) / 100;
            const extra = (r.design_charges || 0) + (r.rivet_charges || 0) + (r.framing_charges || 0) + (r.other_charges || 0);
            r.total_amount = Math.round((r.base_amount + extra) * 100) / 100;
        }
    });
    digitalRows.forEach(r => {
        if (!r._manual_rate) calculateDigitalRow(r);
    });
    otherRows.forEach(r => {
        if (!r._manual_rate) {
            const customR = getCustomOrOtherRate(r.item_name);
            if (customR !== null) {
                r.rate_per_unit = customR;
                r.total_amount = Math.round(((r.quantity || 0) * r.rate_per_unit + (parseFloat(r.design_charges) || 0)) * 100) / 100;
            }
        }
    });
    renderFlexRows();
    renderDigitalRows();
    renderOtherRows();
    recalculateGrandTotal();
}

let currentActiveSection = 'flex';

// Tab switcher
function switchSection(sectionId) {
    currentActiveSection = sectionId;
    ['flex', 'digital', 'offset', 'other'].forEach(sec => {
        document.getElementById(`section_${sec}`).classList.add('hidden');
        document.getElementById(`tab_${sec}`).classList.remove('active');
    });
    document.getElementById(`section_${sectionId}`).classList.remove('hidden');
    document.getElementById(`tab_${sectionId}`).classList.add('active');
}

function addActiveSectionRow(count) {
    const n = count || 1;
    for (let i = 0; i < n; i++) {
        if (currentActiveSection === 'flex') addFlexRow();
        else if (currentActiveSection === 'digital') addDigitalRow();
        else if (currentActiveSection === 'offset') addOffsetRow();
        else addOtherRow();
    }
}

// ----------------- CUSTOMER HANDLER -----------------
function onCustomerSelected(customerId) {
    const advBox = document.getElementById('cust_advance_box');
    if (!customerId) {
        document.getElementById('cust_balance_badge').innerText = '₹0.00';
        document.getElementById('cust_gst_badge').innerText = 'Not Provided';
        document.getElementById('cust_rate_banner').classList.add('hidden');
        if (advBox) advBox.classList.add('hidden');
        currentCustomerCustomRate = null;
        currentCustomerMediaRates = {};
        currentCustomerAdvance = 0.0;
        reapplyCustomerRatesToRows();
        return;
    }

    fetch(`/api/customers/${customerId}`)
        .then(res => res.json())
        .then(cust => {
            document.getElementById('cust_balance_badge').innerText = `₹${(cust.balance || 0).toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
            document.getElementById('cust_gst_badge').innerText = cust.gstin || 'Not Provided';

            // Auto-suggest GST kind (CGST-SGST vs IGST) based on customer state vs active book state
            const gstKindSel = document.getElementById('calc_gst_kind');
            if (gstKindSel && typeof COMPANY_BOOK_STATE !== 'undefined' && COMPANY_BOOK_STATE && cust.state) {
                if (cust.state.trim().toLowerCase() !== COMPANY_BOOK_STATE.trim().toLowerCase()) {
                    gstKindSel.value = 'IGST';
                } else {
                    gstKindSel.value = 'CGST-SGST';
                }
            }

            currentCustomerMediaRates = cust.media_rates || {};
            currentCustomerAdvance = cust.advance_balance || 0.0;

            if (advBox) {
                if (currentCustomerAdvance > 0) {
                    document.getElementById('cust_advance_avail').innerText = `₹${currentCustomerAdvance.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
                    advBox.classList.remove('hidden');
                } else {
                    advBox.classList.add('hidden');
                    const depInp = document.getElementById('calc_deposit_adjusted');
                    if (depInp) depInp.value = '0.00';
                }
            }

            if (cust.custom_flex_rate || Object.keys(currentCustomerMediaRates).length > 0) {
                currentCustomerCustomRate = cust.custom_flex_rate || null;
                const label = Object.keys(currentCustomerMediaRates).length > 0
                    ? `${Object.keys(currentCustomerMediaRates).length} Custom Media Rates`
                    : `₹${(cust.custom_flex_rate || 0).toFixed(2)}`;
                document.getElementById('cust_special_rate_val').innerText = label;
                document.getElementById('cust_rate_banner').classList.remove('hidden');
            } else {
                currentCustomerCustomRate = null;
                document.getElementById('cust_rate_banner').classList.add('hidden');
            }

            // Update existing flex, digital & custom rows with customer selective rates (unless manually overridden)
            reapplyCustomerRatesToRows();
        })
        .catch(err => console.error("Error loading customer data:", err));
}

// Quick Add Customer Modal
function openCustomerModal() {
    document.getElementById('customerModal').classList.remove('hidden');
}
function closeCustomerModal() {
    document.getElementById('customerModal').classList.add('hidden');
}
function saveNewCustomerAJAX() {
    const name = document.getElementById('modal_cust_name').value.trim();
    const phone = document.getElementById('modal_cust_phone').value.trim();
    const group_id = document.getElementById('modal_cust_group').value;
    const custom_flex_rate = document.getElementById('modal_cust_rate').value;
    const gstin = document.getElementById('modal_cust_gstin').value.trim();

    if (!name || !phone) {
        alert("Please provide both Name and Mobile Number.");
        return;
    }

    fetch('/api/customers/quick-add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, phone, group_id, custom_flex_rate, gstin })
    })
    .then(r => r.json())
    .then(data => {
        if (data.success) {
            const select = document.getElementById('customer_id');
            const opt = document.createElement('option');
            opt.value = data.customer.id;
            opt.text = `${data.customer.name} (${data.customer.phone})`;
            select.appendChild(opt);
            select.value = data.customer.id;
            closeCustomerModal();
            onCustomerSelected(data.customer.id);
        } else {
            alert(data.message || "Failed to add customer");
        }
    })
    .catch(err => alert("Error: " + err));
}

// Quick Set Customer Media Rates Modal (live during billing)
let _ratesModalCustomerId = null;
function openCustomerRatesModal() {
    const sel = document.getElementById('customer_id');
    const custId = sel ? sel.value : '';
    if (!custId) {
        alert("Please select a customer first.");
        if (sel) sel.focus();
        return;
    }
    _ratesModalCustomerId = custId;
    const modal = document.getElementById('customerRatesModal');
    const grid = document.getElementById('rates_modal_grid');
    if (!modal || !grid) return;

    const searchInp = document.getElementById('rates_modal_search');
    if (searchInp) searchInp.value = '';
    grid.innerHTML = '<div class="col-span-3 py-8 text-center text-slate-400 font-bold">Loading media rates...</div>';
    modal.classList.remove('hidden');

    const activeMedias = new Set([
        ...flexRows.map(r => r.media_name),
        ...digitalRows.map(r => r.media_name),
        ...otherRows.map(r => r.item_name)
    ].filter(Boolean));

    fetch(`/api/customers/${custId}/media-rates`)
        .then(r => r.json())
        .then(res => {
            if (!res.success) {
                alert(res.message || "Could not load rates.");
                closeCustomerRatesModal();
                return;
            }
            document.getElementById('rates_modal_cust_name').innerText = res.customer_name || 'Customer';
            const fbInp = document.getElementById('rates_modal_custom_flex');
            if (fbInp) fbInp.value = res.custom_flex_rate != null ? res.custom_flex_rate : '';

            const medias = (res.medias || []).slice().sort((a, b) => {
                const aIn = activeMedias.has(a.name) ? 0 : 1;
                const bIn = activeMedias.has(b.name) ? 0 : 1;
                return aIn - bIn;
            });

            grid.innerHTML = medias.map(m => {
                const inBill = activeMedias.has(m.name);
                const val = m.custom_rate != null ? m.custom_rate : '';
                const catCls = m.category === 'flex'
                    ? 'bg-pink-100 text-pink-700'
                    : (m.category === 'digital' ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-200 text-slate-700');
                return `
                <div class="rate-modal-card p-3 rounded-xl border ${inBill ? 'border-emerald-400 bg-emerald-50/60 ring-2 ring-emerald-200' : 'border-slate-200 bg-slate-50/60'} space-y-1.5" data-media-search="${escAttr((m.name + ' ' + m.category).toLowerCase())}">
                    <div class="flex items-center justify-between gap-1.5">
                        <span class="font-extrabold text-slate-800 truncate" title="${escAttr(m.name)}">${escAttr(m.name)}</span>
                        <div class="flex items-center gap-1 shrink-0">
                            ${inBill ? '<span class="px-1.5 py-0.5 rounded bg-emerald-600 text-white text-[9px] font-black uppercase">In Bill</span>' : ''}
                            <span class="px-1.5 py-0.5 rounded text-[9px] font-extrabold uppercase ${catCls}">${escAttr(m.category)}</span>
                        </div>
                    </div>
                    <input type="number" step="0.01" min="0" data-media-name="${escAttr(m.name)}" value="${escAttr(val)}" placeholder="Master: ₹${m.default_rate}/${escAttr(m.unit)}" class="rate-modal-input w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-slate-900 outline-none focus:border-emerald-500">
                </div>`;
            }).join('') || '<div class="col-span-3 py-8 text-center text-slate-400">No active media items found.</div>';
        })
        .catch(err => {
            alert("Error loading customer media rates: " + err);
            closeCustomerRatesModal();
        });
}

function closeCustomerRatesModal() {
    const modal = document.getElementById('customerRatesModal');
    if (modal) modal.classList.add('hidden');
}

function filterCustomerRatesModal(q) {
    const term = (q || '').trim().toLowerCase();
    document.querySelectorAll('#rates_modal_grid .rate-modal-card').forEach(card => {
        const hay = card.getAttribute('data-media-search') || '';
        card.classList.toggle('hidden', !!term && !hay.includes(term));
    });
}

function saveCustomerRatesModalAJAX() {
    if (!_ratesModalCustomerId) return;
    const btn = document.getElementById('rates_modal_save_btn');
    if (btn) { btn.disabled = true; btn.innerText = 'Saving...'; }

    const rates = {};
    document.querySelectorAll('#rates_modal_grid .rate-modal-input').forEach(inp => {
        const name = inp.getAttribute('data-media-name');
        const val = inp.value.trim();
        if (name && val !== '') rates[name] = val;
    });
    const fbInp = document.getElementById('rates_modal_custom_flex');
    const custom_flex_rate = fbInp ? fbInp.value.trim() : '';

    fetch(`/api/customers/${_ratesModalCustomerId}/media-rates`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ custom_flex_rate, rates })
    })
    .then(r => r.json())
    .then(res => {
        if (res.success) {
            currentCustomerMediaRates = res.media_rates || {};
            currentCustomerCustomRate = res.custom_flex_rate || null;
            const cnt = Object.keys(currentCustomerMediaRates).length;
            const banner = document.getElementById('cust_rate_banner');
            const bannerVal = document.getElementById('cust_special_rate_val');
            if (banner && bannerVal) {
                if (cnt > 0 || currentCustomerCustomRate) {
                    bannerVal.innerText = cnt > 0 ? `${cnt} Custom Media Rates` : `₹${Number(currentCustomerCustomRate).toFixed(2)}`;
                    banner.classList.remove('hidden');
                } else {
                    banner.classList.add('hidden');
                }
            }
            // Clear manual overrides so active bill rows immediately apply newly saved rates
            flexRows.forEach(r => { r._manual_rate = false; });
            digitalRows.forEach(r => { r._manual_rate = false; });
            otherRows.forEach(r => { r._manual_rate = false; });
            reapplyCustomerRatesToRows();
            closeCustomerRatesModal();
        } else {
            alert(res.message || "Could not save rates.");
        }
    })
    .catch(err => alert("Error saving rates: " + err))
    .finally(() => {
        if (btn) { btn.disabled = false; btn.innerHTML = '<i class="fa-solid fa-check mr-1.5"></i> Save &amp; Apply to Bill'; }
    });
}

// ----------------- 1. FLEX ITEMS ENGINE -----------------
function escAttr(v) {
    return String(v == null ? '' : v)
        .replace(/&/g, '&amp;')
        .replace(/"/g, '&quot;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
}

function getDefaultStockRollForMedia(mediaName) {
    if (typeof ROLL_MAPPINGS !== 'undefined' && ROLL_MAPPINGS && ROLL_MAPPINGS[mediaName]) {
        return String(ROLL_MAPPINGS[mediaName]);
    }
    if (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS && STOCK_ROLLS.length) {
        const lower = (mediaName || '').toLowerCase();
        const tokens = lower.replace(/[()]/g, ' ').split(/\s+/).filter(t => t.length >= 3 && !['gsm', 'flex', 'roll', 'print'].includes(t));
        let bestId = '';
        let bestScore = 0;
        for (const r of STOCK_ROLLS) {
            const rn = (r.name || '').toLowerCase();
            if (lower && (rn.includes(lower) || lower.includes(rn))) return String(r.id);
            const score = tokens.reduce((acc, t) => acc + (rn.includes(t) ? 1 : 0), 0);
            if (score > bestScore) { bestScore = score; bestId = String(r.id); }
        }
        if (bestId) return bestId;
    }
    return '';
}

function addFlexRow() {
    const defaultMedia = FLEX_MEDIAS.length > 0 ? FLEX_MEDIAS[0].name : "Normal Flex";
    const defaultRate = getFlexRateForMedia(defaultMedia);
    const defaultStock = getDefaultStockRollForMedia(defaultMedia);

    const row = {
        id: Date.now() + Math.random(),
        media_name: defaultMedia,
        stock_item_id: defaultStock,
        job_name: "",
        width: 10,
        height: 10,
        unit: 'ft', // 'ft', 'in', 'cm'
        quantity: 1,
        total_sqft: 100.0,
        rate_per_sqft: defaultRate,
        base_amount: Math.round((100.0 * defaultRate) * 100) / 100,
        design_charges: 0.0,
        rivet_charges: 0.0,
        framing_charges: 0.0,
        other_charges: 0.0,
        total_amount: Math.round((100.0 * defaultRate) * 100) / 100
    };
    flexRows.push(row);
    renderFlexRows();
    recalculateGrandTotal();
}

function removeFlexRow(id) {
    flexRows = flexRows.filter(r => r.id !== id);
    renderFlexRows();
    recalculateGrandTotal();
}

function updateFlexRow(id, field, value) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = flexRows[idx];

    if (field === 'media_name') {
        row.media_name = value;
        row._manual_rate = false;
        row.rate_per_sqft = getFlexRateForMedia(value);
        const mappedRoll = getDefaultStockRollForMedia(value);
        if (mappedRoll) row.stock_item_id = mappedRoll;
        const rateInp = document.getElementById(`flex_rate_${idx}`);
        if (rateInp) rateInp.value = row.rate_per_sqft;
        const stockSel = document.getElementById(`flex_stock_${idx}`);
        if (stockSel && mappedRoll) stockSel.value = mappedRoll;
    } else if (field === 'rate_per_sqft') {
        row.rate_per_sqft = parseFloat(value) || 0;
        row._manual_rate = true;
    } else if (field === 'other_charges') {
        row.rivet_charges = 0;
        row.framing_charges = 0;
        row.other_charges = parseFloat(value) || 0;
    } else if (field === 'unit' || field === 'job_name' || field === 'stock_item_id') {
        row[field] = value;
    } else {
        row[field] = parseFloat(value) || 0;
    }

    // Area Calculation
    let singleSqft = 0.0;
    const w = parseFloat(row.width) || 0;
    const h = parseFloat(row.height) || 0;
    const q = parseInt(row.quantity) || 1;

    if (row.unit === 'ft') {
        singleSqft = w * h;
    } else if (row.unit === 'in') {
        singleSqft = (w / 12.0) * (h / 12.0);
    } else if (row.unit === 'cm') {
        singleSqft = (w / 30.48) * (h / 30.48);
    }

    row.total_sqft = Math.round((singleSqft * q) * 100) / 100;
    row.base_amount = Math.round((row.total_sqft * (parseFloat(row.rate_per_sqft) || 0)) * 100) / 100;

    const extra = (parseFloat(row.design_charges) || 0) + (parseFloat(row.rivet_charges) || 0) + (parseFloat(row.framing_charges) || 0) + (parseFloat(row.other_charges) || 0);
    row.total_amount = Math.round((row.base_amount + extra) * 100) / 100;

    // Update computed display cells in place (NEVER wipe tbody on oninput so focus/typing multi-digits works smoothly!)
    const sqftEl = document.getElementById(`flex_sqft_${idx}`);
    if (sqftEl) sqftEl.innerText = row.total_sqft;
    const totEl = document.getElementById(`flex_total_${idx}`);
    if (totEl) totEl.innerText = '₹' + row.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2});
    const unitEl = document.getElementById(`flex_unit_badge_${idx}`);
    if (unitEl) unitEl.innerText = row.unit === 'in' ? 'Inch → SqFt' : (row.unit === 'cm' ? 'CM → SqFt' : '');

    recalculateGrandTotal();
}

function renderFlexRows() {
    const tbody = document.getElementById('flex_items_tbody');
    const emptyState = document.getElementById('flex_empty_state');
    const badge = document.getElementById('badge_flex_count');

    badge.innerText = flexRows.length;
    if (flexRows.length === 0) {
        tbody.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
    }
    emptyState.classList.add('hidden');

    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    let html = '';
    flexRows.forEach((r, idx) => {
        if (!r.stock_item_id && r.media_name) {
            r.stock_item_id = getDefaultStockRollForMedia(r.media_name);
        }
        let mediaOptions = FLEX_MEDIAS.map(m => `<option value="${escAttr(m.name)}" ${m.name === r.media_name ? 'selected' : ''}>${escAttr(m.name)}</option>`).join('');
        let rollOptions = `<option value="">-- Auto / None --</option>` + rollsList.map(st =>
            `<option value="${st.id}" ${String(st.id) === String(r.stock_item_id || '') ? 'selected' : ''}>${escAttr(st.name)} (${st.balance} sqft)</option>`
        ).join('');

        let unitBadgeText = r.unit === 'in' ? 'Inch → SqFt' : (r.unit === 'cm' ? 'CM → SqFt' : '');

        const extraVal = (r.rivet_charges || 0) + (r.framing_charges || 0) + (r.other_charges || 0);

        html += `
        <tr class="hover:bg-slate-50/70 border-b border-slate-100">
            <td class="p-1.5">
                <select onchange="updateFlexRow(${r.id}, 'media_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
                    ${mediaOptions}
                </select>
            </td>
            <td class="p-1.5">
                <select id="flex_stock_${idx}" onchange="updateFlexRow(${r.id}, 'stock_item_id', this.value)" class="w-full text-[11px] p-1 bg-teal-50/70 border border-teal-200 rounded font-semibold text-teal-900">
                    ${rollOptions}
                </select>
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="Job/Board title" value="${escAttr(r.job_name || '')}" oninput="updateFlexRow(${r.id}, 'job_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" value="${r.width}" oninput="updateFlexRow(${r.id}, 'width', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" value="${r.height}" oninput="updateFlexRow(${r.id}, 'height', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5">
                <select onchange="updateFlexRow(${r.id}, 'unit', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-semibold text-indigo-700">
                    <option value="ft" ${r.unit === 'ft' ? 'selected' : ''}>Feet (ft)</option>
                    <option value="in" ${r.unit === 'in' ? 'selected' : ''}>Inch (in)</option>
                    <option value="cm" ${r.unit === 'cm' ? 'selected' : ''}>CM (cm)</option>
                </select>
                <span id="flex_unit_badge_${idx}" class="text-[9px] text-pink-600 block">${unitBadgeText}</span>
            </td>
            <td class="p-1.5">
                <input type="number" min="1" value="${r.quantity}" oninput="updateFlexRow(${r.id}, 'quantity', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5 text-center">
                <span id="flex_sqft_${idx}" class="font-bold text-slate-800 text-xs">${r.total_sqft}</span>
                <span class="text-[9px] text-slate-400 block">sq.ft</span>
            </td>
            <td class="p-1.5">
                <input id="flex_rate_${idx}" type="number" step="any" value="${r.rate_per_sqft}" oninput="updateFlexRow(${r.id}, 'rate_per_sqft', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right font-bold text-indigo-600">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="Extra" value="${extraVal}" oninput="updateFlexRow(${r.id}, 'other_charges', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="Design" value="${r.design_charges || 0}" oninput="updateFlexRow(${r.id}, 'design_charges', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right" data-field="design">
            </td>
            <td id="flex_total_${idx}" class="p-1.5 text-right font-bold text-slate-900 text-xs whitespace-nowrap">
                ₹${r.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}
            </td>
            <td class="p-1.5 text-center">
                <button type="button" onclick="removeFlexRow(${r.id})" class="text-slate-400 hover:text-rose-600 transition"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        </tr>
        `;
    });
    tbody.innerHTML = html;
}

// ----------------- 2. DIGITAL ITEMS ENGINE -----------------
function addDigitalRow() {
    const defaultMedia = DIGITAL_MEDIAS.length > 0 ? DIGITAL_MEDIAS[0].name : "108 GSM Maplitho Paper";
    const row = {
        id: Date.now() + Math.random(),
        media_name: defaultMedia,
        job_name: "",
        paper_size: "18x23",
        print_side: "single", // 'single' or 'both'
        color_type: "color",
        quantity: 25,
        machine_impressions: 25,
        rate_per_unit: 15.0,
        design_charges: 0.0,
        total_amount: 375.0
    };
    digitalRows.push(row);
    calculateDigitalRow(row);
    renderDigitalRows();
    recalculateGrandTotal();
}

function removeDigitalRow(id) {
    digitalRows = digitalRows.filter(r => r.id !== id);
    renderDigitalRows();
    recalculateGrandTotal();
}

function calculateDigitalRow(row) {
    const q = parseInt(row.quantity) || 1;
    row.machine_impressions = row.print_side === 'both' ? q * 2 : q;

    let rate = parseFloat(row.rate_per_unit) || 0;
    if (!row._manual_rate) {
        if (typeof currentCustomerMediaRates !== 'undefined' && currentCustomerMediaRates && currentCustomerMediaRates[row.media_name]) {
            rate = parseFloat(currentCustomerMediaRates[row.media_name]);
        } else {
            rate = 15.0;
            const matchingSlabs = DIGITAL_SLABS.filter(s => s.media_name === row.media_name);
            if (matchingSlabs.length > 0) {
                const found = matchingSlabs.find(s => q >= s.min_qty && q <= s.max_qty);
                if (found) {
                    rate = row.print_side === 'both' ? found.both : found.single;
                } else {
                    const last = matchingSlabs[matchingSlabs.length - 1];
                    rate = row.print_side === 'both' ? last.both : last.single;
                }
            } else {
                const m = DIGITAL_MEDIAS.find(item => item.name === row.media_name);
                rate = m ? m.rate : 15.0;
                if (row.print_side === 'both') rate = rate * 1.6;
            }
        }
        row.rate_per_unit = rate;
    }

    const des = parseFloat(row.design_charges) || 0;
    row.total_amount = Math.round((q * (parseFloat(row.rate_per_unit) || 0) + des) * 100) / 100;
}

function updateDigitalRow(id, field, value) {
    const idx = digitalRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = digitalRows[idx];

    if (field === 'quantity') {
        row.quantity = parseInt(value) || 1;
        row._manual_rate = false;
    } else if (field === 'media_name' || field === 'print_side') {
        row[field] = value;
        row._manual_rate = false;
    } else if (field === 'rate_per_unit') {
        row.rate_per_unit = parseFloat(value) || 0;
        row._manual_rate = true;
    } else if (field === 'design_charges') {
        row.design_charges = parseFloat(value) || 0;
    } else {
        row[field] = value;
    }

    calculateDigitalRow(row);
    const clkEl = document.getElementById(`digital_clicks_${idx}`);
    if (clkEl) clkEl.innerText = row.machine_impressions;
    const rtEl = document.getElementById(`digital_rate_${idx}`);
    if (rtEl && field !== 'rate_per_unit') rtEl.value = row.rate_per_unit.toFixed(2);
    const totEl = document.getElementById(`digital_total_${idx}`);
    if (totEl) totEl.innerText = '₹' + row.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2});
    recalculateGrandTotal();
}

function renderDigitalRows() {
    const tbody = document.getElementById('digital_items_tbody');
    const emptyState = document.getElementById('digital_empty_state');
    const badge = document.getElementById('badge_digital_count');

    badge.innerText = digitalRows.length;
    if (digitalRows.length === 0) {
        tbody.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
    }
    emptyState.classList.add('hidden');

    let html = '';
    digitalRows.forEach((r, idx) => {
        let mediaOptions = DIGITAL_MEDIAS.map(m => `<option value="${escAttr(m.name)}" ${m.name === r.media_name ? 'selected' : ''}>${escAttr(m.name)}</option>`).join('');

        html += `
        <tr class="hover:bg-slate-50/70 border-b border-slate-100">
            <td class="p-1.5">
                <select onchange="updateDigitalRow(${r.id}, 'media_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
                    ${mediaOptions}
                </select>
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="Title" value="${escAttr(r.job_name || '')}" oninput="updateDigitalRow(${r.id}, 'job_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded">
            </td>
            <td class="p-1.5">
                <select onchange="updateDigitalRow(${r.id}, 'paper_size', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
                    <option value="18x23" ${r.paper_size === '18x23' ? 'selected' : ''}>18x23</option>
                    <option value="12x18" ${r.paper_size === '12x18' ? 'selected' : ''}>12x18</option>
                    <option value="13x19" ${r.paper_size === '13x19' ? 'selected' : ''}>13x19</option>
                    <option value="A4" ${r.paper_size === 'A4' ? 'selected' : ''}>A4</option>
                </select>
            </td>
            <td class="p-1.5">
                <select onchange="updateDigitalRow(${r.id}, 'print_side', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-semibold text-indigo-700">
                    <option value="single" ${r.print_side === 'single' ? 'selected' : ''}>Single Side</option>
                    <option value="both" ${r.print_side === 'both' ? 'selected' : ''}>Both Sides (2x)</option>
                </select>
            </td>
            <td class="p-1.5">
                <input type="number" min="1" value="${r.quantity}" oninput="updateDigitalRow(${r.id}, 'quantity', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5 text-center">
                <span id="digital_clicks_${idx}" class="font-bold text-indigo-700 text-xs">${r.machine_impressions}</span>
                <span class="text-[9px] text-slate-400 block">clicks</span>
            </td>
            <td class="p-1.5">
                <input id="digital_rate_${idx}" type="number" step="any" value="${(r.rate_per_unit || 0).toFixed(2)}" oninput="updateDigitalRow(${r.id}, 'rate_per_unit', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right font-bold text-indigo-600">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="Design" value="${r.design_charges || 0}" oninput="updateDigitalRow(${r.id}, 'design_charges', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right" data-field="design">
            </td>
            <td id="digital_total_${idx}" class="p-1.5 text-right font-bold text-slate-900 text-xs whitespace-nowrap">
                ₹${r.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}
            </td>
            <td class="p-1.5 text-center">
                <button type="button" onclick="removeDigitalRow(${r.id})" class="text-slate-400 hover:text-rose-600 transition"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        </tr>
        `;
    });
    tbody.innerHTML = html;
}

// ----------------- 3. OFFSET ITEMS ENGINE -----------------
function addOffsetRow() {
    const row = {
        id: Date.now() + Math.random(),
        item_name: "Leaflet / Pamphlet",
        job_name: "",
        paper_gsm: "100 GSM Art",
        size: "A4",
        quantity: 1000,
        base_amount: 1200.0,
        design_charges: 0.0,
        total_amount: 1200.0
    };
    offsetRows.push(row);
    renderOffsetRows();
    recalculateGrandTotal();
}

function removeOffsetRow(id) {
    offsetRows = offsetRows.filter(r => r.id !== id);
    renderOffsetRows();
    recalculateGrandTotal();
}

function updateOffsetRow(id, field, value) {
    const idx = offsetRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = offsetRows[idx];
    if (row.base_amount === undefined) {
        row.base_amount = Math.max(0, (parseFloat(row.total_amount) || 0) - (parseFloat(row.design_charges) || 0));
    }

    if (field === 'quantity') {
        row.quantity = parseInt(value) || 1000;
        const found = OFFSET_BULK_DATA.find(o => o.item_name === row.item_name && (o.qty === row.quantity || o.quantity === row.quantity));
        row.base_amount = found ? found.price : (row.quantity / 1000) * 1100;
    } else if (field === 'item_name') {
        row.item_name = value;
        const found = OFFSET_BULK_DATA.find(o => o.item_name === row.item_name && (o.qty === row.quantity || o.quantity === row.quantity));
        if (found) row.base_amount = found.price;
    } else if (field === 'design_charges') {
        row.design_charges = parseFloat(value) || 0;
    } else {
        row[field] = value;
    }

    row.total_amount = Math.round(((parseFloat(row.base_amount) || 0) + (parseFloat(row.design_charges) || 0)) * 100) / 100;
    const totEl = document.getElementById(`offset_total_${idx}`);
    if (totEl) totEl.innerText = '₹' + row.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2});
    recalculateGrandTotal();
}

function renderOffsetRows() {
    const tbody = document.getElementById('offset_items_tbody');
    const emptyState = document.getElementById('offset_empty_state');
    const badge = document.getElementById('badge_offset_count');

    badge.innerText = offsetRows.length;
    if (offsetRows.length === 0) {
        tbody.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
    }
    emptyState.classList.add('hidden');

    let html = '';
    offsetRows.forEach((r, idx) => {
        if (r.base_amount === undefined) {
            r.base_amount = Math.max(0, (parseFloat(r.total_amount) || 0) - (parseFloat(r.design_charges) || 0));
        }
        html += `
        <tr class="hover:bg-slate-50/70 border-b border-slate-100">
            <td class="p-1.5">
                <select onchange="updateOffsetRow(${r.id}, 'item_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
                    <option value="Leaflet / Pamphlet" ${r.item_name === 'Leaflet / Pamphlet' ? 'selected' : ''}>Leaflet / Pamphlet</option>
                    <option value="Brochure Tri-fold" ${r.item_name === 'Brochure Tri-fold' ? 'selected' : ''}>Brochure Tri-fold</option>
                    <option value="Visiting Card Premium" ${r.item_name === 'Visiting Card Premium' ? 'selected' : ''}>Visiting Card Box</option>
                    <option value="Bill Book" ${r.item_name === 'Bill Book' ? 'selected' : ''}>Bill Book</option>
                </select>
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="Title" value="${escAttr(r.job_name || '')}" oninput="updateOffsetRow(${r.id}, 'job_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded">
            </td>
            <td class="p-1.5">
                <input type="text" value="${escAttr(r.paper_gsm || '')}" oninput="updateOffsetRow(${r.id}, 'paper_gsm', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
            </td>
            <td class="p-1.5">
                <input type="text" value="${escAttr(r.size || '')}" oninput="updateOffsetRow(${r.id}, 'size', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-medium">
            </td>
            <td class="p-1.5">
                <select onchange="updateOffsetRow(${r.id}, 'quantity', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-bold text-slate-800">
                    <option value="1000" ${r.quantity === 1000 ? 'selected' : ''}>1,000 Pcs</option>
                    <option value="2000" ${r.quantity === 2000 ? 'selected' : ''}>2,000 Pcs</option>
                    <option value="4000" ${r.quantity === 4000 ? 'selected' : ''}>4,000 Pcs</option>
                    <option value="10000" ${r.quantity === 10000 ? 'selected' : ''}>10,000 Pcs</option>
                </select>
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="Design" value="${r.design_charges || 0}" oninput="updateOffsetRow(${r.id}, 'design_charges', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right" data-field="design">
            </td>
            <td id="offset_total_${idx}" class="p-1.5 text-right font-bold text-slate-900 text-xs whitespace-nowrap">
                ₹${r.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}
            </td>
            <td class="p-1.5 text-center">
                <button type="button" onclick="removeOffsetRow(${r.id})" class="text-slate-400 hover:text-rose-600 transition"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        </tr>
        `;
    });
    tbody.innerHTML = html;
}

// ----------------- 4. OTHER ITEMS ENGINE -----------------
function addOtherRow() {
    const row = {
        id: Date.now() + Math.random(),
        item_name: "Trophy Wooden Base (Small)",
        job_name: "",
        specification: "Standard Event Size",
        quantity: 10,
        rate_per_unit: 250.0,
        design_charges: 0.0,
        total_amount: 2500.0
    };
    otherRows.push(row);
    renderOtherRows();
    recalculateGrandTotal();
}

function removeOtherRow(id) {
    otherRows = otherRows.filter(r => r.id !== id);
    renderOtherRows();
    recalculateGrandTotal();
}

function updateOtherRow(id, field, value) {
    const idx = otherRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = otherRows[idx];

    if (field === 'quantity') {
        row.quantity = parseInt(value) || 0;
    } else if (field === 'rate_per_unit') {
        row.rate_per_unit = parseFloat(value) || 0;
        row._manual_rate = true;
    } else if (field === 'design_charges') {
        row.design_charges = parseFloat(value) || 0;
    } else if (field === 'item_name') {
        row.item_name = value;
        const matched = getCustomOrOtherRate(value);
        if (matched !== null && !row._manual_rate) {
            row.rate_per_unit = matched;
            const rtEl = document.getElementById(`other_rate_${idx}`);
            if (rtEl) rtEl.value = matched;
        }
    } else {
        row[field] = value;
    }

    row.total_amount = Math.round(((row.quantity || 0) * (row.rate_per_unit || 0) + (parseFloat(row.design_charges) || 0)) * 100) / 100;
    const totEl = document.getElementById(`other_total_${idx}`);
    if (totEl) totEl.innerText = '₹' + row.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2});
    recalculateGrandTotal();
}

function renderOtherRows() {
    const tbody = document.getElementById('other_items_tbody');
    const emptyState = document.getElementById('other_empty_state');
    const badge = document.getElementById('badge_other_count');

    badge.innerText = otherRows.length;
    if (otherRows.length === 0) {
        tbody.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
    }
    emptyState.classList.add('hidden');

    let html = '';
    otherRows.forEach((r, idx) => {
        html += `
        <tr class="hover:bg-slate-50/70 border-b border-slate-100">
            <td class="p-1.5">
                <input type="text" list="otherMediaDatalist" placeholder="Item Name" value="${escAttr(r.item_name || '')}" oninput="updateOtherRow(${r.id}, 'item_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="Event / Client Ref" value="${escAttr(r.job_name || '')}" oninput="updateOtherRow(${r.id}, 'job_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded">
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="Specification" value="${escAttr(r.specification || '')}" oninput="updateOtherRow(${r.id}, 'specification', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
            </td>
            <td class="p-1.5">
                <input type="number" min="1" value="${r.quantity}" oninput="updateOtherRow(${r.id}, 'quantity', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5">
                <input id="other_rate_${idx}" type="number" step="any" value="${r.rate_per_unit}" oninput="updateOtherRow(${r.id}, 'rate_per_unit', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right font-bold text-indigo-700">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="Design" value="${r.design_charges || 0}" oninput="updateOtherRow(${r.id}, 'design_charges', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right" data-field="design">
            </td>
            <td id="other_total_${idx}" class="p-1.5 text-right font-bold text-slate-900 text-xs whitespace-nowrap">
                ₹${r.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2})}
            </td>
            <td class="p-1.5 text-center">
                <button type="button" onclick="removeOtherRow(${r.id})" class="text-slate-400 hover:text-rose-600 transition"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        </tr>
        `;
    });
    tbody.innerHTML = html;
}

// ----------------- GRAND TOTAL & SETTLEMENT ENGINE -----------------
function addMultipleFlexRows(n) {
    for (let i = 0; i < (n || 5); i++) addFlexRow();
}
function addMultipleDigitalRows(n) {
    for (let i = 0; i < (n || 5); i++) addDigitalRow();
}
function onOrderBookChange(co) {
    const gstSel = document.getElementById('calc_gst_percent');
    if (gstSel) {
        if (co === 'CASH') {
            gstSel.value = '0';
        } else if (parseFloat(gstSel.value || 0) === 0) {
            gstSel.value = String(typeof DEFAULT_GST_RATE !== 'undefined' ? DEFAULT_GST_RATE : 18);
        }
    }
    recalculateGrandTotal();
}

function recalculateGrandTotal() {
    const flexSum = flexRows.reduce((acc, r) => acc + (r.total_amount || 0), 0);
    const digitalSum = digitalRows.reduce((acc, r) => acc + (r.total_amount || 0), 0);
    const offsetSum = offsetRows.reduce((acc, r) => acc + (r.total_amount || 0), 0);
    const otherSum = otherRows.reduce((acc, r) => acc + (r.total_amount || 0), 0);

    // Update section summary indicators
    document.getElementById('summary_flex_total').innerText = `₹${flexSum.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
    document.getElementById('summary_digital_total').innerText = `₹${digitalSum.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
    document.getElementById('summary_offset_total').innerText = `₹${offsetSum.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
    document.getElementById('summary_other_total').innerText = `₹${otherSum.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;

    const subtotal = flexSum + digitalSum + offsetSum + otherSum;
    document.getElementById('calc_subtotal').value = subtotal.toFixed(2);

    const billDesignInp = document.getElementById('calc_bill_design');
    const billDesign = billDesignInp ? (parseFloat(billDesignInp.value) || 0.0) : 0.0;

    const discInp = document.getElementById('calc_discount');
    const discount = discInp ? (parseFloat(discInp.value) || 0.0) : 0.0;
    const netAmount = Math.max(0, subtotal + billDesign - discount);

    const gstEl = document.getElementById('calc_gst_percent');
    const gstPercent = gstEl ? (parseFloat(gstEl.value) || 0.0) : 0.0;
    const treatSel = document.getElementById('calc_gst_treatment');
    const treatment = treatSel ? treatSel.value : 'Exclusive';
    const kindSel = document.getElementById('calc_gst_kind');
    const gstKind = kindSel ? kindSel.value : 'CGST-SGST';

    let taxableAmount = netAmount;
    let gstAmount = 0.0;
    let grandTotal = netAmount;

    if (gstPercent > 0) {
        if (treatment === 'Inclusive') {
            taxableAmount = Math.round((netAmount / (1.0 + gstPercent / 100.0)) * 100) / 100;
            gstAmount = Math.round((netAmount - taxableAmount) * 100) / 100;
            grandTotal = Math.round(netAmount * 100) / 100;
        } else {
            taxableAmount = Math.round(netAmount * 100) / 100;
            gstAmount = Math.round((taxableAmount * (gstPercent / 100.0)) * 100) / 100;
            grandTotal = Math.round((taxableAmount + gstAmount) * 100) / 100;
        }
    }

    const taxInp = document.getElementById('calc_taxable_amount');
    if (taxInp) taxInp.value = taxableAmount.toFixed(2);

    const splitPreview = document.getElementById('gst_split_preview');
    if (splitPreview) {
        if (gstAmount > 0) {
            if (gstKind === 'IGST') {
                splitPreview.innerText = `IGST (${gstPercent}%): ₹${gstAmount.toFixed(2)}`;
            } else {
                const half = (gstAmount / 2.0).toFixed(2);
                splitPreview.innerText = `CGST (${gstPercent/2}%): ₹${half} + SGST (${gstPercent/2}%): ₹${half}`;
            }
        } else {
            splitPreview.innerText = 'Non-GST / 0% Tax';
        }
    }

    const gstAmtEl = document.getElementById('calc_gst_amount');
    if (gstAmtEl) gstAmtEl.value = gstAmount.toFixed(2);
    const grandEl = document.getElementById('calc_grand_total');
    if (grandEl) grandEl.value = grandTotal.toFixed(2);

    recalculateBalance();
}

function recalculateBalance() {
    const grandEl = document.getElementById('calc_grand_total');
    const grandTotal = grandEl ? (parseFloat(grandEl.value) || 0.0) : 0.0;
    const advInp = document.getElementById('calc_advance_paid');
    const depInp = document.getElementById('calc_deposit_adjusted');
    const balBadge = document.getElementById('calc_balance_badge');
    if (!advInp || !balBadge) return;

    let directPaid = 0.0;
    if (splitReceipts.length > 0) {
        directPaid = splitReceipts.reduce((acc, r) => acc + (parseFloat(r.amount) || 0), 0);
        advInp.value = directPaid.toFixed(2);
    } else {
        directPaid = parseFloat(advInp.value) || 0.0;
    }

    const depAdj = depInp ? Math.min(currentCustomerAdvance, parseFloat(depInp.value) || 0.0) : 0.0;
    let balance = grandTotal - directPaid - depAdj;
    if (balance < 0) balance = 0.0;

    balBadge.innerText = `₹${balance.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
}

function addSplitReceiptRow() {
    splitReceipts.push({ id: Date.now() + Math.random(), payment_mode: 'Cash', amount: 0, reference_no: '' });
    renderSplitReceipts();
}
function removeSplitReceiptRow(id) {
    splitReceipts = splitReceipts.filter(r => r.id !== id);
    renderSplitReceipts();
    recalculateBalance();
}
function updateSplitReceipt(id, field, val) {
    const r = splitReceipts.find(x => x.id === id);
    if (!r) return;
    r[field] = field === 'amount' ? (parseFloat(val) || 0) : val;
    recalculateBalance();
}
function renderSplitReceipts() {
    const box = document.getElementById('split_receipts_container');
    if (!box) return;
    if (splitReceipts.length === 0) {
        box.classList.add('hidden');
        box.innerHTML = '';
        return;
    }
    box.classList.remove('hidden');
    box.innerHTML = splitReceipts.map(r => `
        <div class="flex items-center gap-2 p-2 bg-indigo-50/50 border border-indigo-100 rounded-xl text-xs">
            <select onchange="updateSplitReceipt(${r.id}, 'payment_mode', this.value)" class="px-2 py-1.5 bg-white border border-slate-200 rounded-lg font-bold">
                <option value="Cash" ${r.payment_mode==='Cash'?'selected':''}>Cash</option>
                <option value="UPI" ${r.payment_mode==='UPI'?'selected':''}>UPI</option>
                <option value="Bank Transfer" ${r.payment_mode==='Bank Transfer'?'selected':''}>Bank</option>
                <option value="Cheque" ${r.payment_mode==='Cheque'?'selected':''}>Cheque</option>
                <option value="Card" ${r.payment_mode==='Card'?'selected':''}>Card</option>
            </select>
            <input type="number" step="0.01" value="${r.amount}" placeholder="Amount" oninput="updateSplitReceipt(${r.id}, 'amount', this.value)" class="w-24 px-2 py-1.5 bg-white border border-slate-200 rounded-lg font-black text-right">
            <input type="text" value="${r.reference_no || ''}" placeholder="Ref / UTR" oninput="updateSplitReceipt(${r.id}, 'reference_no', this.value)" class="flex-1 px-2 py-1.5 bg-white border border-slate-200 rounded-lg">
            <button type="button" onclick="removeSplitReceiptRow(${r.id})" class="text-rose-500 hover:text-rose-700 px-1"><i class="fa-solid fa-xmark"></i></button>
        </div>
    `).join('');
}

function acceptFullPayment() {
    const grandTotal = parseFloat(document.getElementById('calc_grand_total').value) || 0.0;
    const depInp = document.getElementById('calc_deposit_adjusted');
    const depAdj = depInp ? Math.min(currentCustomerAdvance, parseFloat(depInp.value) || 0.0) : 0.0;
    splitReceipts = [];
    renderSplitReceipts();
    const advInp = document.getElementById('calc_advance_paid');
    if (advInp) advInp.value = Math.max(0, grandTotal - depAdj).toFixed(2);
    recalculateBalance();
}

function onPaymentModeChange(mode) {
    const bankDiv = document.getElementById('bank_details_div');
    if (!bankDiv) return;
    if (mode === 'Cash') {
        bankDiv.classList.add('hidden');
    } else {
        bankDiv.classList.remove('hidden');
    }
}

// ----------------- FORM SUBMIT PACKER -----------------
const mainOrderForm = document.getElementById('orderForm');
if (mainOrderForm) {
    mainOrderForm.addEventListener('submit', function(e) {
        const customerId = document.getElementById('customer_id').value;
        if (!customerId) {
            e.preventDefault();
            alert("Please select a customer first.");
            return;
        }

        const totalItems = flexRows.length + digitalRows.length + offsetRows.length + otherRows.length;
        if (totalItems === 0) {
            e.preventDefault();
            alert("Please add at least one item (Flex, Digital, Offset, or Other).");
            return;
        }

        // Pack into hidden inputs
        document.getElementById('flex_items_json').value = JSON.stringify(flexRows);
        document.getElementById('digital_items_json').value = JSON.stringify(digitalRows);
        document.getElementById('offset_items_json').value = JSON.stringify(offsetRows);
        document.getElementById('other_items_json').value = JSON.stringify(otherRows);
        const srInp = document.getElementById('split_receipts_json');
        if (srInp) srInp.value = JSON.stringify(splitReceipts);
    });
}

// Reset helper + BFCache guard so Back navigation or reloads never show an older filled bill
function resetNewBillForm(skipDefaultRow) {
    const form = document.getElementById('orderForm');
    if (form) form.reset();
    flexRows = [];
    digitalRows = [];
    offsetRows = [];
    otherRows = [];
    splitReceipts = [];
    ['flex_items_json', 'digital_items_json', 'offset_items_json', 'other_items_json', 'split_receipts_json'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.value = '[]';
    });
    const sel = document.getElementById('customer_id');
    if (sel) sel.value = '';
    onCustomerSelected('');
    if (!skipDefaultRow) addFlexRow();
    renderDigitalRows();
    renderOffsetRows();
    renderOtherRows();
    renderSplitReceipts();
    recalculateGrandTotal();
}

window.addEventListener('pageshow', function(e) {
    if (e.persisted && typeof PRELOAD_DATA !== 'undefined' && !PRELOAD_DATA) {
        window.location.reload();
    }
});

// Initialize on page load (handles Edit Order, Credit Work Preload, or Fresh Order)
document.addEventListener('DOMContentLoaded', function() {
    if (!document.getElementById('otherMediaDatalist') && typeof OTHER_MEDIAS !== 'undefined' && OTHER_MEDIAS.length) {
        const dl = document.createElement('datalist');
        dl.id = 'otherMediaDatalist';
        dl.innerHTML = OTHER_MEDIAS.map(m => `<option value="${escAttr(m.name)}">`).join('');
        document.body.appendChild(dl);
    }
    if (typeof PRELOAD_DATA !== 'undefined' && PRELOAD_DATA) {
        if (typeof PRELOAD_CUSTOMER_ID !== 'undefined' && PRELOAD_CUSTOMER_ID) {
            const sel = document.getElementById('customer_id');
            if (sel) {
                sel.value = String(PRELOAD_CUSTOMER_ID);
                onCustomerSelected(PRELOAD_CUSTOMER_ID);
            }
        }
        flexRows = PRELOAD_DATA.flex || [];
        digitalRows = PRELOAD_DATA.digital || [];
        offsetRows = PRELOAD_DATA.offset || [];
        otherRows = PRELOAD_DATA.other || [];
        renderFlexRows();
        renderDigitalRows();
        renderOffsetRows();
        renderOtherRows();
        recalculateGrandTotal();
    } else {
        resetNewBillForm(false);
        if (typeof PRELOAD_CUSTOMER_ID !== 'undefined' && PRELOAD_CUSTOMER_ID) {
            const sel = document.getElementById('customer_id');
            if (sel) {
                sel.value = String(PRELOAD_CUSTOMER_ID);
                onCustomerSelected(PRELOAD_CUSTOMER_ID);
            }
        }
    }
});
