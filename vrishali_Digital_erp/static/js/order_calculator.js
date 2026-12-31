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
    const m = FLEX_MEDIAS.find(item => item.name === mediaName);
    // Generic fallback custom_flex_rate ONLY applies to basic Normal Flex OR when media has no own selling rate!
    // Never overwrite Combo products or Star/Backlit/Vinyl selling rates with a generic Rs.10 fallback.
    if (currentCustomerCustomRate && (!m || !(parseFloat(m.rate) > 0) || /^normal\s*flex/i.test(mediaName || ''))) {
        return parseFloat(currentCustomerCustomRate);
    }
    return m ? parseFloat(m.rate) : (currentCustomerCustomRate ? parseFloat(currentCustomerCustomRate) : 10.0);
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
        const hasDims = r.media_name && (parseFloat(r.width) || 0) > 0 && (parseFloat(r.height) || 0) > 0;
        if (!r._manual_rate && hasDims) {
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

// ----------------- CUSTOMER HANDLER & WALK-IN MODE -----------------
function toggleWalkinMode(forceState) {
    const inp = document.getElementById('is_walkin_input');
    const sel = document.getElementById('customer_id');
    const chip = document.getElementById('walkin_ca_chip');
    const panel = document.getElementById('walkin_buyer_panel');
    const btn = document.getElementById('walkinModeBtn');
    if (!inp || !panel) return;
    const next = typeof forceState === 'boolean' ? forceState : (inp.value !== '1');
    inp.value = next ? '1' : '0';
    panel.classList.toggle('hidden', !next);
    if (chip) chip.classList.toggle('hidden', !next);
    if (sel) {
        sel.classList.toggle('hidden', next);
        sel.required = !next;
        if (next) {
            sel.value = '';
            onCustomerSelected('');
        }
    }
    if (btn) {
        btn.className = next
            ? 'px-2 py-0.5 rounded-lg text-[10px] font-extrabold border bg-amber-500 text-white border-amber-600 shadow-sm'
            : 'px-2 py-0.5 rounded-lg text-[10px] font-extrabold border bg-amber-50 text-amber-800 border-amber-300 hover:bg-amber-100';
    }
    if (next) {
        const nm = document.getElementById('walkin_customer_name');
        if (nm) nm.focus();
    }
}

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
            const balBadge = document.getElementById('cust_balance_badge');
            const otherBal = parseFloat(cust.other_balance || 0);
            const balStr = `₹${(cust.balance || 0).toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
            if (otherBal > 0) {
                balBadge.innerHTML = `${balStr} <span class="text-[9px] font-bold text-amber-700">(${cust.other_book === 'CASH' ? 'Cash' : 'GST'}: ₹${otherBal.toLocaleString('en-IN', {minimumFractionDigits: 2})})</span>`;
            } else {
                balBadge.innerText = balStr;
            }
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
    const dob = (document.getElementById('modal_cust_dob')?.value || '').trim();

    if (!name || !phone) {
        alert("Please provide both Name and Mobile Number.");
        return;
    }

    fetch('/api/customers/quick-add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, phone, group_id, custom_flex_rate, gstin, dob })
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
            if (window.showErpToast) window.showErpToast(`Customer "${data.customer.name}" saved successfully!`, 'success');
        } else {
            if (window.showErpToast) window.showErpToast(data.message || "Failed to add customer", 'danger');
            else alert(data.message || "Failed to add customer");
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
            if (window.showErpToast) window.showErpToast('Customer custom media rates saved & applied!', 'success');
        } else {
            if (window.showErpToast) window.showErpToast(res.message || "Could not save rates.", 'danger');
            else alert(res.message || "Could not save rates.");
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

function getMediaRecipeList(mediaName) {
    if (typeof MEDIA_RECIPES === 'undefined' || !MEDIA_RECIPES || !mediaName) return [];
    if (MEDIA_RECIPES[mediaName]) return MEDIA_RECIPES[mediaName];
    const aliasMap = {
        'visiting card box': 'visiting card premium (1000 pcs)',
        'visiting card premium': 'visiting card premium (1000 pcs)',
        'leaflet / pamphlet': 'pamphlet / leaflet a4',
        'bill book': 'bill book (carbonless)',
    };
    const target = String(mediaName).trim().toLowerCase();
    const altTarget = aliasMap[target] || target;
    for (const k of Object.keys(MEDIA_RECIPES)) {
        const kl = k.trim().toLowerCase();
        if (kl === target || kl === altTarget) return MEDIA_RECIPES[k];
    }
    return [];
}

function getRecipeBadgeHtml(mediaName) {
    const rec = getMediaRecipeList(mediaName);
    if (rec.length <= 1) return '';
    const extraNames = rec.slice(1).map(x => x.stock_name).join(' + ');
    return `<span class="inline-block mt-0.5 px-1.5 py-0.5 rounded bg-purple-100 text-purple-800 text-[9px] font-extrabold truncate max-w-full" title="Combo Recipe: ${escAttr(rec.map(x => x.stock_name).join(' + '))}">+${rec.length - 1} Kit: ${escAttr(extraNames)}</span>`;
}

function _pickBestRollCandidateJS(candIds, rollsList, wFt, hFt) {
    const cands = [];
    const seen = new Set();
    (candIds || []).forEach(cid => {
        const s = String(cid || '').trim();
        if (!s || seen.has(s)) return;
        const found = rollsList.find(r => String(r.id) === s);
        if (found) { cands.push(found); seen.add(s); }
    });
    if (!cands.length) return null;
    if (cands.length === 1) return cands[0];
    const rollCands = cands.filter(c => c.type === 'Roll');
    if (!rollCands.length) return cands[0];
    const minSide = (wFt > 0 && hFt > 0) ? Math.min(wFt, hFt) : Math.max(wFt, hFt);
    const fitsFn = r => (!r.roll_width_ft || minSide <= 0 || r.roll_width_ft >= minSide - 0.02);
    const fitStock = rollCands.filter(r => fitsFn(r) && (parseFloat(r.balance || 0) > 0)).sort((a, b) => (a.roll_width_ft || 9999) - (b.roll_width_ft || 9999));
    if (fitStock.length) return fitStock[0];
    const fitAny = rollCands.filter(fitsFn).sort((a, b) => (a.roll_width_ft || 9999) - (b.roll_width_ft || 9999));
    if (fitAny.length) return fitAny[0];
    const hasStock = rollCands.filter(r => parseFloat(r.balance || 0) > 0).sort((a, b) => (b.roll_width_ft || 0) - (a.roll_width_ft || 0));
    if (hasStock.length) return hasStock[0];
    return cands[0];
}

function getDefaultStockRollForMedia(mediaName, wFt, hFt) {
    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    const w = parseFloat(wFt || 0) || 0;
    const h = parseFloat(hFt || 0) || 0;

    const rec = getMediaRecipeList(mediaName);
    if (rec.length > 0) {
        const candIds = [];
        if (rec[0].stock_item_id) candIds.push(rec[0].stock_item_id);
        (rec[0].alt_stock_ids || []).forEach(id => candIds.push(id));
        const best = _pickBestRollCandidateJS(candIds, rollsList, w, h);
        if (best) return String(best.id);
    }

    let mappedRoll = null;
    if (typeof ROLL_MAPPINGS !== 'undefined' && ROLL_MAPPINGS && ROLL_MAPPINGS[mediaName]) {
        const mappedId = String(ROLL_MAPPINGS[mediaName]);
        mappedRoll = rollsList.find(r => String(r.id) === mappedId) || null;
        if (mappedRoll && (w <= 0 || !mappedRoll.roll_width_ft || mappedRoll.roll_width_ft >= w || (h > 0 && mappedRoll.roll_width_ft >= h))) {
            return mappedId;
        }
    }
    if (rollsList.length) {
        const lower = (mediaName || '').toLowerCase();
        const tokens = lower.replace(/[()]/g, ' ').split(/\s+/).filter(t => t.length >= 3 && !['gsm', 'print', 'printing', 'media', 'sqft'].includes(t));
        let candidates = rollsList.filter(r => {
            const rn = ((r.name || '') + ' ' + (r.category || '')).toLowerCase();
            return lower && (rn.includes(lower) || lower.includes((r.name || '').toLowerCase()) || ((r.category || '').trim() && lower.includes(r.category.toLowerCase())));
        });
        if (!candidates.length && tokens.length) {
            let bestScore = 0;
            for (const r of rollsList) {
                const rn = ((r.name || '') + ' ' + (r.category || '')).toLowerCase();
                const score = tokens.reduce((acc, t) => acc + (rn.includes(t) ? 1 : 0), 0);
                if (score > bestScore) { bestScore = score; candidates = [r]; }
                else if (score > 0 && score === bestScore) { candidates.push(r); }
            }
        }
        if (!candidates.length) {
            if (rollsList.length === 1) candidates = [rollsList[0]];
            else if (/(flex|regular|hoarding|banner|frontlit|backlit|star)/.test(lower)) {
                const normals = rollsList.filter(r => (r.name || '').toLowerCase().includes('normal') && (r.name || '').toLowerCase().includes('flex'));
                const nonVinyl = rollsList.filter(r => r.type === 'Roll' && !(r.name || '').toLowerCase().includes('vinyl'));
                candidates = normals.length ? normals : (nonVinyl.length ? nonVinyl : rollsList.filter(r => r.type === 'Roll'));
            } else if (/(vinyl|sunboard)/.test(lower)) {
                candidates = rollsList.filter(r => (r.name || '').toLowerCase().includes('vinyl'));
            } else {
                const nonVinyl = rollsList.filter(r => r.type === 'Roll' && !(r.name || '').toLowerCase().includes('vinyl'));
                candidates = nonVinyl.length ? nonVinyl : rollsList.filter(r => r.type === 'Roll');
            }
        }
        if (candidates.length) {
            const inStock = candidates.filter(r => (parseFloat(r.balance || 0) > 0));
            const pool = inStock.length ? inStock : candidates;
            if (w <= 0 && h <= 0) return String(pool[0].id);

            const scored = pool.map(r => {
                const rw = parseFloat(r.roll_width_ft || 0) || ((parseFloat(r.roll_width_m || 0) || 0) * 3.28084);
                if (rw <= 0) return { tier: 2, waste: 999, r };
                if (Math.abs(rw - w) <= 0.05) return { tier: 0, waste: 0, r };
                if (rw > w) return { tier: 1, waste: rw - w, r };
                if (h > 0 && rw >= h) return { tier: 2, waste: rw - h, r };
                return { tier: 3, waste: -rw, r };
            });
            scored.sort((a, b) => (a.tier - b.tier) || (a.waste - b.waste) || (b.r.id - a.r.id));
            return String(scored[0].r.id);
        }
    }
    return mappedRoll ? String(mappedRoll.id) : '';
}

function calcFlexRowRollUsage(row, st) {
    const w = parseFloat(row.width) || 0;
    const h = parseFloat(row.height) || 0;
    const q = parseInt(row.quantity) || 1;
    const wFt = row.unit === 'in' ? w / 12.0 : (row.unit === 'cm' ? w / 30.48 : w);
    const hFt = row.unit === 'in' ? h / 12.0 : (row.unit === 'cm' ? h / 30.48 : h);
    const printedSqft = Math.round((wFt * hFt * q) * 100) / 100;
    if (!st || st.type !== 'Roll' || wFt <= 0 || hFt <= 0) {
        return { wFt, hFt, printedSqft, consumedSqft: printedSqft, trimWasteSqft: 0, gapSqft: 0, wasteSqft: 0, fitsRoll: true, rollWidthFt: 0 };
    }
    const rw = parseFloat(st.roll_width_ft || 0) || ((parseFloat(st.roll_width_m || 0) || 0) * 3.28084);
    let wAcross = wFt, runH = hFt, effectiveW = wFt, fitsRoll = true;
    if (rw > 0) {
        if (wFt > rw && hFt <= rw) {
            wAcross = hFt;
            runH = wFt;
        } else if (wFt > rw && hFt > rw) {
            fitsRoll = false;
        }
        if ((rw - wAcross) > 0.001 && (rw - wAcross) <= 3.0) {
            effectiveW = rw;
        } else {
            effectiveW = wAcross;
        }
    }
    const rollStrip = Math.round((effectiveW * runH * q) * 100) / 100;
    const trimWasteSqft = Math.max(0, Math.round((rollStrip - printedSqft) * 100) / 100);
    const gapIn = parseFloat(st.gap || 0);
    const gapSqft = gapIn > 0 ? Math.round(((gapIn / 12.0) * runH * q) * 100) / 100 : 0;
    const consumedSqft = Math.round((rollStrip + gapSqft) * 100) / 100;
    const wasteSqft = Math.round((trimWasteSqft + gapSqft) * 100) / 100;
    return { wFt, hFt, printedSqft, consumedSqft, trimWasteSqft, gapSqft, wasteSqft, fitsRoll, rollWidthFt: rw };
}

function _buildMaterialOptionsHtml(rollsList, selectedId, placeholderLabel) {
    return `<option value="">${escAttr(placeholderLabel || '-- Select Roll / Sheet --')}</option>` + rollsList.map(st => {
        const stype = st.type || 'Roll';
        let szTag = '';
        let rateTag = '';
        if (stype === 'Roll') {
            const mTag = st.roll_width_m > 0 && Math.abs((st.roll_width_ft || 0) - Math.round(st.roll_width_ft || 0)) > 0.08 ? `${st.roll_width_m}M/` : '';
            szTag = st.roll_width_ft ? `${mTag}${st.roll_width_ft}ft · ` : '';
            const sfCost = (st.cost_per_sqft > 0 ? st.cost_per_sqft : st.cost);
            rateTag = (sfCost > 0) ? ` · ₹${Number(sfCost).toFixed(2)}/sf` : '';
        } else if (stype === 'Sheet') {
            szTag = st.area_per_sheet > 0 ? `Sheet ${st.area_per_sheet}sf · ` : 'Sheet · ';
            rateTag = (st.cost > 0) ? ` · ₹${Number(st.cost).toFixed(2)}/Sh` : '';
        } else if (stype === 'Liquid') {
            szTag = 'Ink · ';
            rateTag = (st.cost > 0) ? ` · ₹${Number(st.cost).toFixed(2)}/Ltr` : '';
        } else {
            szTag = 'Piece · ';
            rateTag = (st.cost > 0) ? ` · ₹${Number(st.cost).toFixed(2)}/Pc` : '';
        }
        return `<option value="${st.id}" ${String(st.id) === String(selectedId || '') ? 'selected' : ''}>${escAttr(st.name)} (${szTag}Bal: ${st.balance} ${st.unit || 'sqft'}${rateTag})</option>`;
    }).join('');
}

function calcLayerUsageAndCost(row, layer, stObj) {
    const w = parseFloat(row.width) || 0;
    const h = parseFloat(row.height) || 0;
    const q = Math.max(1, parseInt(row.quantity) || 1);
    const wFt = row.unit === 'in' ? w / 12.0 : (row.unit === 'cm' ? w / 30.48 : w);
    const hFt = row.unit === 'in' ? h / 12.0 : (row.unit === 'cm' ? h / 30.48 : h);
    const printSqft = Math.round((wFt * hFt * q) * 100) / 100;
    const ovrRaw = layer ? layer.media_cost_override : null;
    const ovrRate = (ovrRaw !== null && ovrRaw !== undefined && parseFloat(ovrRaw) > 0) ? parseFloat(ovrRaw) : 0;

    if (stObj && stObj.type === 'Piece') {
        const unitCost = ovrRate > 0 ? ovrRate : parseFloat(stObj.cost || 0);
        const matCost = Math.round((q * unitCost) * 100) / 100;
        const pr = parseFloat(layer.print_rate) || 0;
        const ir = parseFloat(layer.ink_rate) || 0;
        const procCost = Math.round((q * (pr + ir)) * 100) / 100;
        return { deductSqft: q, deductUnitLabel: `${q} pc`, wasteSqft: 0, wasteCost: 0, matCost, procCost, totalCost: Math.round((matCost + procCost) * 100) / 100 };
    }

    const cw = parseFloat(layer.cut_w) > 0 ? parseFloat(layer.cut_w) : w;
    const ch = parseFloat(layer.cut_h) > 0 ? parseFloat(layer.cut_h) : h;
    const cutU = layer.unit || row.unit || 'ft';
    const cwFt = cutU === 'in' ? cw / 12.0 : (cutU === 'cm' ? cw / 30.48 : cw);
    const chFt = cutU === 'in' ? ch / 12.0 : (cutU === 'cm' ? ch / 30.48 : ch);
    const rawCutSqft = Math.round((cwFt * chFt * q) * 100) / 100;

    if (!stObj) {
        const wasteSqft = (printSqft > 0) ? Math.max(0, Math.round((rawCutSqft - printSqft) * 100) / 100) : 0;
        const matCost = ovrRate > 0 ? Math.round((rawCutSqft * ovrRate) * 100) / 100 : 0;
        const wasteCost = ovrRate > 0 ? Math.round((wasteSqft * ovrRate) * 100) / 100 : 0;
        const pr = parseFloat(layer.print_rate) || 0;
        const ir = parseFloat(layer.ink_rate) || 0;
        const procCost = Math.round(((printSqft > 0 ? printSqft : rawCutSqft) * (pr + ir)) * 100) / 100;
        return { deductSqft: rawCutSqft, deductUnitLabel: `${rawCutSqft.toFixed(1)} sf`, wasteSqft, wasteCost, matCost, procCost, totalCost: Math.round((matCost + procCost) * 100) / 100 };
    }
    const usage = calcFlexRowRollUsage({ width: cw, height: ch, unit: cutU, quantity: q }, stObj);
    const consumedSqft = (stObj.type === 'Roll') ? usage.consumedSqft : rawCutSqft;
    const wasteSqft = (printSqft > 0) ? Math.max(0, Math.round((consumedSqft - printSqft) * 100) / 100) : 0;

    let unitSqftCost = 0;
    if (ovrRate > 0) {
        unitSqftCost = ovrRate;
    } else if (parseFloat(stObj.cost_per_sqft || 0) > 0) {
        unitSqftCost = parseFloat(stObj.cost_per_sqft || 0);
    } else {
        unitSqftCost = parseFloat(stObj.cost || 0);
        if (stObj.type === 'Sheet' && stObj.area_per_sheet > 0 && unitSqftCost > 0) {
            unitSqftCost = unitSqftCost / stObj.area_per_sheet;
        } else if (stObj.type === 'Roll' && stObj.unit === 'Meter' && stObj.roll_width_m > 0 && unitSqftCost > 0) {
            unitSqftCost = unitSqftCost / (stObj.roll_width_m * 3.28084);
        }
    }
    const matCost = Math.round((consumedSqft * unitSqftCost) * 100) / 100;
    const wasteCost = Math.round((wasteSqft * unitSqftCost) * 100) / 100;
    const pr = parseFloat(layer.print_rate) || 0;
    const ir = parseFloat(layer.ink_rate) || 0;
    const procCost = Math.round(((printSqft > 0 ? printSqft : consumedSqft) * (pr + ir)) * 100) / 100;
    return { deductSqft: consumedSqft, deductUnitLabel: `${consumedSqft.toFixed(1)} sf`, wasteSqft, wasteCost, matCost, procCost, totalCost: Math.round((matCost + procCost) * 100) / 100 };
}

function initFlexMaterialLayersFromMedia(row) {
    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    const w0 = parseFloat(row.width) || 0, h0 = parseFloat(row.height) || 0;
    const wFt0 = row.unit === 'in' ? w0 / 12.0 : (row.unit === 'cm' ? w0 / 30.48 : w0);
    const hFt0 = row.unit === 'in' ? h0 / 12.0 : (row.unit === 'cm' ? h0 / 30.48 : h0);
    const rec = getMediaRecipeList(row.media_name);
    if (rec.length > 0) {
        row.material_layers = rec.map((layer, lIdx) => {
            const cands = [];
            if (layer.stock_item_id) cands.push(layer.stock_item_id);
            (layer.alt_stock_ids || []).forEach(id => cands.push(id));
            const picked = _pickBestRollCandidateJS(cands, rollsList, wFt0, hFt0);
            const hasRateOverride = layer.media_cost_override !== null && layer.media_cost_override !== undefined && parseFloat(layer.media_cost_override) > 0;
            const sid = picked ? String(picked.id) : (layer.stock_item_id ? String(layer.stock_item_id) : ((lIdx === 0 && !hasRateOverride) ? getDefaultStockRollForMedia(row.media_name, wFt0, hFt0) : ''));
            return {
                stock_item_id: sid || '',
                cut_w: row.width || '',
                cut_h: row.height || '',
                unit: row.unit || 'ft',
                print_rate: parseFloat(layer.print_charge || 0) || 0,
                ink_rate: parseFloat(layer.ink_cost_rate || 0) || 0,
                media_cost_override: layer.media_cost_override ?? null,
                manual_size: false,
                manual_stock: false
            };
        });
        row.stock_item_id = row.material_layers[0] ? row.material_layers[0].stock_item_id : '';
        if (rec.length > 1 || (row.media_name || '').includes('+')) row._show_materials = true;
    } else {
        const autoSid = getDefaultStockRollForMedia(row.media_name, wFt0, hFt0) || '';
        row.stock_item_id = autoSid;
        row.material_layers = autoSid ? [{
            stock_item_id: autoSid,
            cut_w: row.width || '',
            cut_h: row.height || '',
            unit: row.unit || 'ft',
            print_rate: 0,
            ink_rate: 0,
            manual_size: false,
            manual_stock: false
        }] : [];
        if ((row.media_name || '').includes('+')) row._show_materials = true;
    }
}

function syncMaterialLayersWithPrintDims(row) {
    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    const w0 = parseFloat(row.width) || 0, h0 = parseFloat(row.height) || 0;
    const wFt0 = row.unit === 'in' ? w0 / 12.0 : (row.unit === 'cm' ? w0 / 30.48 : w0);
    const hFt0 = row.unit === 'in' ? h0 / 12.0 : (row.unit === 'cm' ? h0 / 30.48 : h0);
    if (!Array.isArray(row.material_layers)) row.material_layers = [];
    const rec = getMediaRecipeList(row.media_name);

    row.material_layers.forEach((l, lIdx) => {
        if (!l.manual_size) {
            l.cut_w = row.width || '';
            l.cut_h = row.height || '';
            l.unit = row.unit || 'ft';
        }
        if (!l.manual_stock && w0 > 0 && h0 > 0) {
            if (lIdx < rec.length) {
                const cands = [];
                if (rec[lIdx].stock_item_id) cands.push(rec[lIdx].stock_item_id);
                (rec[lIdx].alt_stock_ids || []).forEach(id => cands.push(id));
                const picked = _pickBestRollCandidateJS(cands, rollsList, wFt0, hFt0);
                if (picked) l.stock_item_id = String(picked.id);
            } else if (lIdx === 0 && row.media_name) {
                const autoSid = getDefaultStockRollForMedia(row.media_name, wFt0, hFt0);
                if (autoSid) l.stock_item_id = String(autoSid);
            }
        }
    });
    if (row.material_layers[0]) {
        row.stock_item_id = row.material_layers[0].stock_item_id || '';
    }
}

function addFlexRow() {
    const row = {
        id: Date.now() + Math.random(),
        media_name: "",
        stock_item_id: "",
        material_layers: [],
        _show_materials: false,
        _add_waste_to_bill: false,
        _manual_extra: 0.0,
        _waste_charge: 0.0,
        job_name: "",
        width: "",
        height: "",
        unit: 'ft',
        quantity: 1,
        total_sqft: 0.0,
        rate_per_sqft: "",
        base_amount: 0.0,
        design_charges: 0.0,
        rivet_charges: 0.0,
        framing_charges: 0.0,
        other_charges: 0.0,
        total_amount: 0.0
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

function toggleFlexMaterialsDrawer(id) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = flexRows[idx];
    row._show_materials = !row._show_materials;
    if (row._show_materials && (!row.material_layers || row.material_layers.length === 0)) {
        const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
        row.material_layers = [{
            stock_item_id: row.stock_item_id || (rollsList[0] ? String(rollsList[0].id) : ''),
            cut_w: row.width || '',
            cut_h: row.height || '',
            unit: row.unit || 'ft',
            print_rate: 0,
            ink_rate: 0,
            manual_size: false,
            manual_stock: !!row.stock_item_id
        }];
    }
    renderFlexRows();
    recalculateGrandTotal();
}

function addFlexMaterialLayer(id) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = flexRows[idx];
    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    if (!Array.isArray(row.material_layers)) row.material_layers = [];
    row.material_layers.push({
        stock_item_id: rollsList[0] ? String(rollsList[0].id) : '',
        cut_w: row.width || '',
        cut_h: row.height || '',
        unit: row.unit || 'ft',
        print_rate: 0,
        ink_rate: 0,
        manual_size: false,
        manual_stock: true
    });
    row._show_materials = true;
    renderFlexRows();
    recalculateGrandTotal();
}

function removeFlexMaterialLayer(id, lIdx) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = flexRows[idx];
    row.material_layers.splice(lIdx, 1);
    row.stock_item_id = row.material_layers[0] ? row.material_layers[0].stock_item_id : '';
    renderFlexRows();
    recalculateGrandTotal();
}

function toggleFlexWasteToBill(id, checked) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = flexRows[idx];
    row._add_waste_to_bill = !!checked;
    refreshFlexRowNumbersInPlace(row, idx);
    recalculateGrandTotal();
}

function toggleFlexProcessRates(id) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    flexRows[idx]._show_process_rates = !flexRows[idx]._show_process_rates;
    renderFlexRows();
}

function updateFlexMaterialLayer(id, lIdx, field, val) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = flexRows[idx];
    const layer = (row.material_layers || [])[lIdx];
    if (!layer) return;

    if (field === 'stock_item_id') {
        layer.stock_item_id = val;
        layer.manual_stock = !!val;
        if (lIdx === 0) {
            row.stock_item_id = val;
            const mainSel = document.getElementById(`flex_stock_${idx}`);
            if (mainSel) mainSel.value = val;
        }
    } else if (field === 'cut_w') {
        layer.cut_w = val === "" ? "" : (parseFloat(val) || 0);
        layer.manual_size = true;
        if (lIdx === 0 && (row.width === "" || parseFloat(row.width) === 0) && val !== "") {
            row.width = layer.cut_w;
            const topW = document.getElementById(`flex_w_${idx}`);
            if (topW) topW.value = row.width;
        }
    } else if (field === 'cut_h') {
        layer.cut_h = val === "" ? "" : (parseFloat(val) || 0);
        layer.manual_size = true;
        if (lIdx === 0 && (row.height === "" || parseFloat(row.height) === 0) && val !== "") {
            row.height = layer.cut_h;
            const topH = document.getElementById(`flex_h_${idx}`);
            if (topH) topH.value = row.height;
        }
    } else if (field === 'print_rate' || field === 'ink_rate') {
        layer[field] = val === "" ? 0 : (parseFloat(val) || 0);
    }

    // Recompute top Customer Print SqFt & Rate if Cut W/H auto-filled an empty top W/H
    const w = parseFloat(row.width) || 0;
    const h = parseFloat(row.height) || 0;
    const q = parseInt(row.quantity) || 1;
    let singleSqft = 0.0;
    if (row.unit === 'ft') singleSqft = w * h;
    else if (row.unit === 'in') singleSqft = (w / 12.0) * (h / 12.0);
    else if (row.unit === 'cm') singleSqft = (w / 30.48) * (h / 30.48);
    row.total_sqft = Math.round((singleSqft * q) * 100) / 100;
    const sqftEl = document.getElementById(`flex_sqft_${idx}`);
    if (sqftEl) sqftEl.innerText = row.total_sqft;
    if (row.media_name && w > 0 && h > 0 && !row._manual_rate && (row.rate_per_sqft === "" || row.rate_per_sqft === null)) {
        row.rate_per_sqft = getFlexRateForMedia(row.media_name);
        const rateInp = document.getElementById(`flex_rate_${idx}`);
        if (rateInp) rateInp.value = row.rate_per_sqft;
    }

    refreshFlexRowNumbersInPlace(row, idx);
    recalculateGrandTotal();
}

function refreshFlexRowNumbersInPlace(row, idx) {
    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    const layers = row.material_layers || [];
    let totalRowWasteRs = 0;

    layers.forEach((l, lIdx) => {
        const stObj = rollsList.find(x => String(x.id) === String(l.stock_item_id || ''));
        const st = calcLayerUsageAndCost(row, l, stObj);
        totalRowWasteRs += st.wasteCost;
        const dEl = document.getElementById(`fl_ded_${idx}_${lIdx}`);
        const wEl = document.getElementById(`fl_wst_${idx}_${lIdx}`);
        const cEl = document.getElementById(`fl_cst_${idx}_${lIdx}`);
        if (dEl) dEl.innerText = st.deductUnitLabel || `${st.deductSqft.toFixed(1)} sf`;
        if (wEl) wEl.innerText = st.wasteSqft > 0 ? `+${st.wasteSqft.toFixed(1)}sf (₹${st.wasteCost.toFixed(0)})` : '0';
        if (cEl) cEl.innerText = `₹${st.totalCost.toFixed(0)}`;
    });

    row._waste_charge = Math.round(totalRowWasteRs * 100) / 100;
    const wasteBadgeSpan = document.getElementById(`fl_waste_amt_${idx}`);
    if (wasteBadgeSpan) wasteBadgeSpan.innerText = `₹${row._waste_charge.toFixed(2)}`;

    row.other_charges = Math.round(((parseFloat(row._manual_extra) || 0) + (row._add_waste_to_bill ? row._waste_charge : 0)) * 100) / 100;
    const extInp = document.getElementById(`flex_extra_${idx}`);
    if (extInp && document.activeElement !== extInp) {
        extInp.value = row.other_charges;
    }

    const activeRate = parseFloat(row.rate_per_sqft) || 0;
    row.base_amount = Math.round((row.total_sqft * activeRate) * 100) / 100;
    const extra = (parseFloat(row.design_charges) || 0) + (parseFloat(row.rivet_charges) || 0) + (parseFloat(row.framing_charges) || 0) + (parseFloat(row.other_charges) || 0);
    row.total_amount = Math.round((row.base_amount + extra) * 100) / 100;

    const totEl = document.getElementById(`flex_total_${idx}`);
    if (totEl) totEl.innerText = '₹' + row.total_amount.toLocaleString('en-IN', {minimumFractionDigits: 2});

    const missingTopDims = !(parseFloat(row.width) > 0 && parseFloat(row.height) > 0);
    [`flex_w_${idx}`, `flex_h_${idx}`].forEach(elId => {
        const inp = document.getElementById(elId);
        if (!inp) return;
        inp.classList.toggle('bg-amber-50', missingTopDims);
        inp.classList.toggle('border-amber-400', missingTopDims);
        inp.classList.toggle('bg-white', !missingTopDims);
        inp.classList.toggle('border-slate-200', !missingTopDims);
    });

    const wasteEl = document.getElementById(`flex_waste_${idx}`);
    if (wasteEl) {
        const stObj0 = rollsList.find(x => String(x.id) === String(row.stock_item_id || ''));
        const usage = calcFlexRowRollUsage(row, stObj0);
        if (!usage.fitsRoll && usage.rollWidthFt > 0 && row.total_sqft > 0) {
            wasteEl.innerHTML = `<span class="text-[9px] font-black text-rose-600 inline-block whitespace-nowrap leading-tight">${usage.wFt}×${usage.hFt}&gt;${usage.rollWidthFt}ft!</span>`;
        } else if (row._waste_charge > 0 && row.total_sqft > 0) {
            wasteEl.innerHTML = `<span class="text-[9px] font-bold text-amber-700 bg-amber-50 px-1 rounded inline-block whitespace-nowrap leading-tight">Waste ₹${row._waste_charge.toFixed(0)}</span>`;
        } else if (usage.wasteSqft > 0 && row.total_sqft > 0) {
            wasteEl.innerHTML = `<span class="text-[9px] font-bold text-amber-700 bg-amber-50 px-1 rounded inline-block whitespace-nowrap leading-tight">Roll ${usage.consumedSqft}</span>`;
        } else {
            wasteEl.innerHTML = '';
        }
    }
}

function updateFlexRow(id, field, value) {
    const idx = flexRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = flexRows[idx];

    if (field === 'media_name') {
        row.media_name = value;
        initFlexMaterialLayersFromMedia(row);
        if (!value || !(parseFloat(row.width) > 0 && parseFloat(row.height) > 0)) {
            if (!row._manual_rate) row.rate_per_sqft = "";
        } else if (!row._manual_rate) {
            row.rate_per_sqft = getFlexRateForMedia(value);
        }
        renderFlexRows();
        recalculateGrandTotal();
        return;
    } else if (field === 'stock_item_id') {
        if (!row.material_layers || !row.material_layers.length) {
            row.material_layers = [{
                stock_item_id: value, cut_w: row.width || '', cut_h: row.height || '',
                unit: row.unit || 'ft', print_rate: 0, ink_rate: 0, manual_size: false, manual_stock: !!value
            }];
        } else {
            row.material_layers[0].stock_item_id = value;
            row.material_layers[0].manual_stock = !!value;
        }
        row.stock_item_id = value;
        const subSel = document.getElementById(`fl_sel_${idx}_0`);
        if (subSel) subSel.value = value;
    } else if (field === 'rate_per_sqft') {
        row.rate_per_sqft = value === "" ? "" : (parseFloat(value) || 0);
        row._manual_rate = value !== "";
    } else if (field === 'other_charges') {
        const entered = parseFloat(value) || 0;
        row._manual_extra = Math.max(0, entered - (row._add_waste_to_bill ? (parseFloat(row._waste_charge) || 0) : 0));
        row.rivet_charges = 0;
        row.framing_charges = 0;
        row.other_charges = entered;
    } else if (field === 'unit' || field === 'job_name') {
        row[field] = value;
    } else if (field === 'width' || field === 'height') {
        row[field] = value === "" ? "" : (parseFloat(value) || 0);
    } else {
        row[field] = parseFloat(value) || 0;
    }

    const w = parseFloat(row.width) || 0;
    const h = parseFloat(row.height) || 0;
    const q = parseInt(row.quantity) || 1;

    if (field === 'width' || field === 'height' || field === 'unit') {
        syncMaterialLayersWithPrintDims(row);
        (row.material_layers || []).forEach((l, lIdx) => {
            if (!l.manual_size) {
                const cwEl = document.getElementById(`fl_cw_${idx}_${lIdx}`);
                const chEl = document.getElementById(`fl_ch_${idx}_${lIdx}`);
                if (cwEl) cwEl.value = l.cut_w;
                if (chEl) chEl.value = l.cut_h;
            }
            const sEl = document.getElementById(`fl_sel_${idx}_${lIdx}`);
            if (sEl && l.stock_item_id) sEl.value = l.stock_item_id;
        });
        const mainSel = document.getElementById(`flex_stock_${idx}`);
        if (mainSel && row.stock_item_id) mainSel.value = row.stock_item_id;
    }

    if (row.media_name && w > 0 && h > 0 && !row._manual_rate && (row.rate_per_sqft === "" || row.rate_per_sqft === null)) {
        row.rate_per_sqft = getFlexRateForMedia(row.media_name);
        const rateInp = document.getElementById(`flex_rate_${idx}`);
        if (rateInp) rateInp.value = row.rate_per_sqft;
    }

    let singleSqft = 0.0;
    if (row.unit === 'ft') singleSqft = w * h;
    else if (row.unit === 'in') singleSqft = (w / 12.0) * (h / 12.0);
    else if (row.unit === 'cm') singleSqft = (w / 30.48) * (h / 30.48);

    row.total_sqft = Math.round((singleSqft * q) * 100) / 100;
    const sqftEl = document.getElementById(`flex_sqft_${idx}`);
    if (sqftEl) sqftEl.innerText = row.total_sqft;

    refreshFlexRowNumbersInPlace(row, idx);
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
    const hasStockUi = rollsList.length > 0;
    let html = '';
    flexRows.forEach((r, idx) => {
        if ((!Array.isArray(r.material_layers) || !r.material_layers.length) && r.media_name) {
            initFlexMaterialLayersFromMedia(r);
        }
        let mediaOptions = `<option value="">-- Select Product / Media --</option>` + FLEX_MEDIAS.map(m => `<option value="${escAttr(m.name)}" ${m.name === r.media_name ? 'selected' : ''}>${escAttr(m.name)}</option>`).join('');
        let rollOptions = _buildMaterialOptionsHtml(rollsList, r.stock_item_id || '', '-- Select Stock Roll --');

        const layers = r.material_layers || [];
        const isComboDrawerOpen = !!(hasStockUi && r._show_materials);
        const showProcRates = !!r._show_process_rates;
        let rowWasteRs = 0;
        const layerRowsHtml = layers.map((l, lIdx) => {
            const lSt = rollsList.find(x => String(x.id) === String(l.stock_item_id || ''));
            const st = calcLayerUsageAndCost(r, l, lSt);
            rowWasteRs += st.wasteCost;
            return `
            <tr class="bg-white">
                <td class="p-1">
                    <select id="fl_sel_${idx}_${lIdx}" onchange="updateFlexMaterialLayer(${r.id}, ${lIdx}, 'stock_item_id', this.value)" class="w-full text-[11px] py-1 px-1.5 bg-teal-50/60 border border-teal-200 rounded font-semibold text-teal-900">
                        ${_buildMaterialOptionsHtml(rollsList, l.stock_item_id, '-- Select Roll / Sheet --')}
                    </select>
                </td>
                <td class="p-1 w-16"><input id="fl_cw_${idx}_${lIdx}" type="number" step="any" placeholder="W" value="${escAttr(l.cut_w)}" oninput="updateFlexMaterialLayer(${r.id}, ${lIdx}, 'cut_w', this.value)" class="w-full text-[11px] py-1 px-1 border border-slate-300 rounded text-center font-bold bg-white"></td>
                <td class="p-1 w-16"><input id="fl_ch_${idx}_${lIdx}" type="number" step="any" placeholder="H" value="${escAttr(l.cut_h)}" oninput="updateFlexMaterialLayer(${r.id}, ${lIdx}, 'cut_h', this.value)" class="w-full text-[11px] py-1 px-1 border border-slate-300 rounded text-center font-bold bg-white"></td>
                ${showProcRates ? `<td class="p-1 w-16"><input type="number" step="any" placeholder="0" value="${l.print_rate || 0}" oninput="updateFlexMaterialLayer(${r.id}, ${lIdx}, 'print_rate', this.value)" class="w-full text-[11px] py-1 px-1 border border-slate-200 rounded text-right bg-white"></td>
                <td class="p-1 w-16"><input type="number" step="any" placeholder="0" value="${l.ink_rate || 0}" oninput="updateFlexMaterialLayer(${r.id}, ${lIdx}, 'ink_rate', this.value)" class="w-full text-[11px] py-1 px-1 border border-slate-200 rounded text-right bg-white"></td>` : ''}
                <td id="fl_ded_${idx}_${lIdx}" class="p-1 text-right font-bold text-slate-800 whitespace-nowrap text-[11px]">${st.deductUnitLabel || (st.deductSqft.toFixed(1) + ' sf')}</td>
                <td id="fl_wst_${idx}_${lIdx}" class="p-1 text-right font-semibold text-amber-700 whitespace-nowrap text-[11px]">${st.wasteSqft > 0 ? `+${st.wasteSqft.toFixed(1)}sf (₹${st.wasteCost.toFixed(0)})` : '0'}</td>
                <td id="fl_cst_${idx}_${lIdx}" class="p-1 text-right font-bold text-slate-900 whitespace-nowrap text-[11px]">₹${st.totalCost.toFixed(0)}</td>
                <td class="p-1 text-center w-7">${layers.length > 1 ? `<button type="button" onclick="removeFlexMaterialLayer(${r.id}, ${lIdx})" class="text-rose-500 hover:text-rose-700 font-black">×</button>` : ''}</td>
            </tr>`;
        }).join('');

        r._waste_charge = Math.round(rowWasteRs * 100) / 100;
        const stObj0 = rollsList.find(x => String(x.id) === String(r.stock_item_id || ''));
        const usage = calcFlexRowRollUsage(r, stObj0);
        let wasteBadgeHtml = '';
        if (!usage.fitsRoll && usage.rollWidthFt > 0 && r.total_sqft > 0) {
            wasteBadgeHtml = `<span class="text-[9px] font-black text-rose-600 inline-block whitespace-nowrap leading-tight">${usage.wFt}×${usage.hFt}&gt;${usage.rollWidthFt}ft!</span>`;
        } else if (r._waste_charge > 0 && r.total_sqft > 0) {
            wasteBadgeHtml = `<span class="text-[9px] font-bold text-amber-700 bg-amber-50 px-1 rounded inline-block whitespace-nowrap leading-tight">Waste ₹${r._waste_charge.toFixed(0)}</span>`;
        } else if (usage.wasteSqft > 0 && r.total_sqft > 0) {
            wasteBadgeHtml = `<span class="text-[9px] font-bold text-amber-700 bg-amber-50 px-1 rounded inline-block whitespace-nowrap leading-tight">Roll ${usage.consumedSqft}</span>`;
        }
        const extraVal = (r.rivet_charges || 0) + (r.framing_charges || 0) + (r.other_charges || 0);
        const layersBtnBadge = layers.length > 1 ? `Combo (${layers.length})` : '+ Combo / Cut Size';
        const needsTopDims = !(parseFloat(r.width) > 0 && parseFloat(r.height) > 0);

        html += `
        <tr class="hover:bg-slate-50/70 border-b border-slate-100 align-middle">
            <td class="p-1.5">
                <select onchange="updateFlexRow(${r.id}, 'media_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
                    ${mediaOptions}
                </select>
                ${hasStockUi ? `<button type="button" onclick="toggleFlexMaterialsDrawer(${r.id})" class="mt-1 inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] font-extrabold ${r._show_materials ? 'bg-indigo-600 text-white border-indigo-600' : 'bg-indigo-50 text-indigo-700 border-indigo-200 hover:bg-indigo-100'} transition"><i class="fa-solid fa-layer-group"></i>${layersBtnBadge}</button>` : ''}
            </td>
            <td class="p-1.5">
                ${(isComboDrawerOpen && layers.length > 1)
                    ? `<div class="px-2 py-1.5 rounded bg-purple-50 border border-purple-200 text-purple-800 text-[10px] font-extrabold text-center leading-tight">Combo (${layers.length} Rolls Below ↓)</div>`
                    : `<select id="flex_stock_${idx}" onchange="updateFlexRow(${r.id}, 'stock_item_id', this.value)" class="w-full text-[11px] p-1 bg-teal-50/70 border border-teal-200 rounded font-semibold text-teal-900">${rollOptions}</select><div id="flex_recipe_${idx}" class="leading-tight">${getRecipeBadgeHtml(r.media_name)}</div>`
                }
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="Job/Board title" value="${escAttr(r.job_name || '')}" oninput="updateFlexRow(${r.id}, 'job_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded">
            </td>
            <td class="p-1.5">
                <input id="flex_w_${idx}" type="number" step="any" placeholder="Bill W" value="${escAttr(r.width)}" oninput="updateFlexRow(${r.id}, 'width', this.value)" class="w-full text-xs p-1 ${needsTopDims ? 'bg-amber-50 border-amber-400' : 'bg-white border-slate-200'} border rounded text-center font-bold">
            </td>
            <td class="p-1.5">
                <input id="flex_h_${idx}" type="number" step="any" placeholder="Bill H" value="${escAttr(r.height)}" oninput="updateFlexRow(${r.id}, 'height', this.value)" class="w-full text-xs p-1 ${needsTopDims ? 'bg-amber-50 border-amber-400' : 'bg-white border-slate-200'} border rounded text-center font-bold">
            </td>
            <td class="p-1.5">
                <input type="number" min="1" value="${r.quantity}" oninput="updateFlexRow(${r.id}, 'quantity', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5 text-center align-middle whitespace-nowrap">
                <div class="inline-flex items-baseline justify-center gap-0.5 leading-tight"><span id="flex_sqft_${idx}" class="font-extrabold text-slate-900 text-xs">${r.total_sqft}</span><span class="text-[9px] text-slate-500 font-semibold">sq.ft</span></div>
                <div id="flex_waste_${idx}" class="leading-none mt-0.5">${wasteBadgeHtml}</div>
            </td>
            <td class="p-1.5">
                <input id="flex_rate_${idx}" type="number" step="any" value="${r.rate_per_sqft}" oninput="updateFlexRow(${r.id}, 'rate_per_sqft', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right font-bold text-indigo-600">
            </td>
            <td class="p-1.5">
                <input id="flex_extra_${idx}" type="number" step="any" placeholder="Extra" value="${extraVal}" oninput="updateFlexRow(${r.id}, 'other_charges', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right">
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
        ${isComboDrawerOpen ? `
        <tr class="bg-indigo-50/40 border-b border-indigo-200">
            <td colspan="12" class="px-3 py-2">
                <div class="rounded-xl border border-indigo-200 bg-white overflow-hidden">
                    <div class="px-2.5 py-1.5 bg-indigo-50/70 border-b border-indigo-100 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <span class="font-extrabold text-indigo-900"><i class="fa-solid fa-scissors mr-1"></i>Rolls / Sheets Used <span class="font-normal text-slate-600">(1. Upar Customer Size <b>W×H</b> daalein &rarr; 2. Neeche sirf alag sheet/roll <b>Cut W×H</b> ho to badlein)</span></span>
                        <div class="flex items-center gap-2">
                            <button type="button" onclick="toggleFlexProcessRates(${r.id})" class="px-2 py-0.5 rounded border text-[10px] font-bold ${showProcRates ? 'bg-slate-800 text-white border-slate-800' : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'}">⚙ Print/Ink ₹</button>
                            <label class="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 border border-amber-300 text-amber-900 font-bold cursor-pointer">
                                <input type="checkbox" ${r._add_waste_to_bill ? 'checked' : ''} onchange="toggleFlexWasteToBill(${r.id}, this.checked)" class="w-3 h-3 rounded text-amber-600">
                                <span>Add Waste (<span id="fl_waste_amt_${idx}">₹${r._waste_charge.toFixed(2)}</span>) to Bill</span>
                            </label>
                            <button type="button" onclick="addFlexMaterialLayer(${r.id})" class="px-2.5 py-0.5 rounded bg-indigo-600 hover:bg-indigo-700 text-white font-extrabold">+ Add Material</button>
                        </div>
                    </div>
                    <table class="w-full text-left border-collapse">
                        <thead>
                            <tr class="bg-slate-50 border-b border-slate-200 text-[9px] font-extrabold text-slate-600 uppercase">
                                <th class="py-1 px-2">Material (Roll / Sheet)</th>
                                <th class="py-1 px-1 text-center">Cut W</th>
                                <th class="py-1 px-1 text-center">Cut H</th>
                                ${showProcRates ? `<th class="py-1 px-1 text-right">Print ₹/sf</th><th class="py-1 px-1 text-right">Ink ₹/sf</th>` : ''}
                                <th class="py-1 px-1 text-right">Deduct</th>
                                <th class="py-1 px-1 text-right">Waste</th>
                                <th class="py-1 px-1 text-right">Cost ₹</th>
                                <th class="py-1 px-1 text-center"></th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-100">${layerRowsHtml}</tbody>
                    </table>
                </div>
            </td>
        </tr>` : ''}
        `;
    });
    tbody.innerHTML = html;
}

// ----------------- 2. DIGITAL ITEMS ENGINE -----------------
function addDigitalRow() {
    const row = {
        id: Date.now() + Math.random(),
        media_name: "",
        job_name: "",
        paper_size: "18x23",
        print_side: "single", // 'single' or 'both'
        color_type: "color",
        quantity: 1,
        machine_impressions: 1,
        rate_per_unit: "",
        design_charges: 0.0,
        total_amount: 0.0
    };
    digitalRows.push(row);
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

    if (!row.media_name) {
        if (!row._manual_rate) row.rate_per_unit = "";
        const des = parseFloat(row.design_charges) || 0;
        row.total_amount = Math.round((q * (parseFloat(row.rate_per_unit) || 0) + des) * 100) / 100;
        return;
    }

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
        row.rate_per_unit = value === "" ? "" : (parseFloat(value) || 0);
        row._manual_rate = value !== "";
    } else if (field === 'design_charges') {
        row.design_charges = parseFloat(value) || 0;
    } else {
        row[field] = value;
    }

    calculateDigitalRow(row);
    const clkEl = document.getElementById(`digital_clicks_${idx}`);
    if (clkEl) clkEl.innerText = row.machine_impressions;
    const rtEl = document.getElementById(`digital_rate_${idx}`);
    if (rtEl && field !== 'rate_per_unit') rtEl.value = row.rate_per_unit === "" ? "" : Number(row.rate_per_unit).toFixed(2);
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
        let mediaOptions = `<option value="">-- Select Media / Paper --</option>` + DIGITAL_MEDIAS.map(m => `<option value="${escAttr(m.name)}" ${m.name === r.media_name ? 'selected' : ''}>${escAttr(m.name)}</option>`).join('');
        const rateDisp = (r.rate_per_unit === "" || r.rate_per_unit === null || r.rate_per_unit === undefined) ? "" : Number(r.rate_per_unit).toFixed(2);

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
                <input id="digital_rate_${idx}" type="number" step="any" placeholder="Rate" value="${rateDisp}" oninput="updateDigitalRow(${r.id}, 'rate_per_unit', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right font-bold text-indigo-600">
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
        item_name: "",
        job_name: "",
        paper_gsm: "",
        size: "",
        quantity: 1000,
        rate_per_unit: 0.0,
        base_amount: 0.0,
        design_charges: 0.0,
        total_amount: 0.0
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

function _findOffsetBulkMatch(itemName, qty) {
    const list = (typeof OFFSET_BULK_DATA !== 'undefined' && Array.isArray(OFFSET_BULK_DATA)) ? OFFSET_BULK_DATA : [];
    const target = (itemName || '').trim().toLowerCase();
    return list.find(o => {
        const nm = (o.item_name || '').trim().toLowerCase();
        const sameName = nm === target || (target === 'visiting card box' && nm === 'visiting card premium') || (target === 'visiting card premium' && nm === 'visiting card box');
        return sameName && ((o.qty === qty) || (o.quantity === qty));
    });
}

function updateOffsetRow(id, field, value) {
    const idx = offsetRows.findIndex(r => r.id === id);
    if (idx === -1) return;
    const row = offsetRows[idx];
    if (row.base_amount === undefined) {
        row.base_amount = Math.max(0, (parseFloat(row.total_amount) || 0) - (parseFloat(row.design_charges) || 0));
    }
    if (row.rate_per_unit === undefined) {
        row.rate_per_unit = row.base_amount || 0;
    }

    if (field === 'quantity') {
        row.quantity = parseInt(value) || 1000;
        const found = _findOffsetBulkMatch(row.item_name, row.quantity);
        if (found && (parseFloat(found.price) || 0) > 0) {
            row.rate_per_unit = parseFloat(found.price);
            row.base_amount = row.rate_per_unit;
            const rateEl = document.getElementById(`offset_rate_${idx}`);
            if (rateEl) rateEl.value = row.rate_per_unit;
        }
    } else if (field === 'item_name') {
        row.item_name = value;
        const found = _findOffsetBulkMatch(row.item_name, row.quantity);
        if (found && (parseFloat(found.price) || 0) > 0) {
            row.rate_per_unit = parseFloat(found.price);
            row.base_amount = row.rate_per_unit;
            const rateEl = document.getElementById(`offset_rate_${idx}`);
            if (rateEl) rateEl.value = row.rate_per_unit;
        }
    } else if (field === 'rate_per_unit') {
        const r = parseFloat(value) || 0;
        row.rate_per_unit = r;
        row.base_amount = r;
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

    const presetNames = ['Leaflet / Pamphlet', 'Brochure Tri-fold', 'Visiting Card Box', 'Bill Book'];
    const dbNames = (typeof OFFSET_BULK_DATA !== 'undefined' && Array.isArray(OFFSET_BULK_DATA))
        ? OFFSET_BULK_DATA.map(o => o.item_name).filter(Boolean)
        : [];
    const allItemNames = Array.from(new Set([...presetNames, ...dbNames]));

    let html = '';
    offsetRows.forEach((r, idx) => {
        if (r.base_amount === undefined) {
            r.base_amount = Math.max(0, (parseFloat(r.total_amount) || 0) - (parseFloat(r.design_charges) || 0));
        }
        if (r.rate_per_unit === undefined) {
            r.rate_per_unit = r.base_amount || 0;
        }
        const curName = (r.item_name === 'Visiting Card Premium') ? 'Visiting Card Box' : (r.item_name || '');
        const itemOpts = [
            `<option value="">-- Select Offset Item --</option>`,
            ...allItemNames.map(nm => `<option value="${escAttr(nm)}" ${curName === nm ? 'selected' : ''}>${escAttr(nm)}</option>`)
        ];
        if (curName && !allItemNames.includes(curName)) {
            itemOpts.push(`<option value="${escAttr(curName)}" selected>${escAttr(curName)}</option>`);
        }

        html += `
        <tr class="hover:bg-slate-50/70 border-b border-slate-100">
            <td class="p-1.5">
                <select onchange="updateOffsetRow(${r.id}, 'item_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
                    ${itemOpts.join('')}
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
                <input id="offset_rate_${idx}" type="number" step="any" placeholder="Rate ₹" value="${r.rate_per_unit || 0}" oninput="updateOffsetRow(${r.id}, 'rate_per_unit', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right font-bold text-indigo-700" data-field="rate">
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
        item_name: "",
        stock_item_id: "",
        job_name: "",
        specification: "",
        width: "",
        height: "",
        unit: "ft",
        total_sqft: 0.0,
        quantity: 1,
        rate_per_unit: "",
        design_charges: 0.0,
        discount: 0.0,
        total_amount: 0.0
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
    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];

    if (field === 'quantity') {
        row.quantity = parseInt(value) || 0;
    } else if (field === 'stock_item_id') {
        row.stock_item_id = value;
        row._manual_stock = !!value;
    } else if (field === 'rate_per_unit') {
        row.rate_per_unit = value === "" ? "" : (parseFloat(value) || 0);
        row._manual_rate = value !== "";
    } else if (field === 'design_charges' || field === 'discount') {
        row[field] = parseFloat(value) || 0;
    } else if (field === 'width' || field === 'height') {
        row[field] = value === "" ? "" : (parseFloat(value) || 0);
    } else if (field === 'item_name') {
        row.item_name = value;
        const matched = getCustomOrOtherRate(value);
        if (matched !== null && !row._manual_rate) {
            row.rate_per_unit = matched;
            const rtEl = document.getElementById(`other_rate_${idx}`);
            if (rtEl) rtEl.value = matched;
        }
        if (!row._manual_stock) {
            const vLower = String(value || '').trim().toLowerCase();
            let autoSid = '';
            if (vLower) {
                const stMatch = rollsList.find(s => (s.name || '').trim().toLowerCase() === vLower);
                if (stMatch) {
                    autoSid = String(stMatch.id);
                } else {
                    const rec = getMediaRecipeList(value);
                    if (rec.length > 0 && rec[0].stock_item_id) autoSid = String(rec[0].stock_item_id);
                }
            }
            row.stock_item_id = autoSid;
            const stEl = document.getElementById(`other_stock_${idx}`);
            if (stEl) stEl.value = autoSid;
        }
    } else {
        row[field] = value;
    }

    const w = parseFloat(row.width) || 0;
    const h = parseFloat(row.height) || 0;
    const q = parseInt(row.quantity) || 0;
    const rt = parseFloat(row.rate_per_unit) || 0;
    const des = parseFloat(row.design_charges) || 0;
    const disc = parseFloat(row.discount) || 0;
    let base = 0;
    if (w > 0 && h > 0) {
        const uLow = String(row.unit || 'ft').trim().toLowerCase();
        const wFt = (uLow === 'in' || uLow === 'inch' || uLow === 'inches') ? (w / 12.0) : (uLow === 'cm' ? (w / 30.48) : w);
        const hFt = (uLow === 'in' || uLow === 'inch' || uLow === 'inches') ? (h / 12.0) : (uLow === 'cm' ? (h / 30.48) : h);
        row.total_sqft = Math.round((wFt * hFt * q) * 100) / 100;
        base = row.total_sqft * rt;
    } else {
        row.total_sqft = 0;
        base = q * rt;
    }
    row.total_amount = Math.max(0, Math.round((base + des - disc) * 100) / 100);
    const sqftHintEl = document.getElementById(`other_sqft_hint_${idx}`);
    if (sqftHintEl) sqftHintEl.innerText = row.total_sqft > 0 ? `${row.total_sqft} sq.ft` : '';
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

    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    let html = '';
    otherRows.forEach((r, idx) => {
        const sqftTxt = (parseFloat(r.total_sqft) || 0) > 0 ? `${r.total_sqft} sq.ft` : '';
        const stockOpts = _buildMaterialOptionsHtml(rollsList, r.stock_item_id || '', '-- Optional Stock --');
        html += `
        <tr class="hover:bg-slate-50/70 border-b border-slate-100">
            <td class="p-1.5">
                <input type="text" list="otherMediaDatalist" placeholder="Item Name" value="${escAttr(r.item_name || '')}" oninput="updateOtherRow(${r.id}, 'item_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
            </td>
            <td class="p-1.5">
                <select id="other_stock_${idx}" onchange="updateOtherRow(${r.id}, 'stock_item_id', this.value)" class="w-full text-[11px] p-1 bg-teal-50/70 border border-teal-200 rounded font-semibold text-teal-900">
                    ${stockOpts}
                </select>
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="Event / Client Ref" value="${escAttr(r.job_name || '')}" oninput="updateOtherRow(${r.id}, 'job_name', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded">
            </td>
            <td class="p-1.5">
                <input type="text" placeholder="e.g. 3 x 2 ft" value="${escAttr(r.specification || '')}" oninput="updateOtherRow(${r.id}, 'specification', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded font-medium">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="W" value="${escAttr(r.width ?? '')}" oninput="updateOtherRow(${r.id}, 'width', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="H" value="${escAttr(r.height ?? '')}" oninput="updateOtherRow(${r.id}, 'height', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
            </td>
            <td class="p-1.5 text-center">
                <input type="number" min="1" value="${r.quantity}" oninput="updateOtherRow(${r.id}, 'quantity', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-center font-bold">
                <div id="other_sqft_hint_${idx}" class="text-[9px] text-indigo-700 font-bold leading-tight">${sqftTxt}</div>
            </td>
            <td class="p-1.5">
                <input id="other_rate_${idx}" type="number" step="any" value="${escAttr(r.rate_per_unit ?? '')}" oninput="updateOtherRow(${r.id}, 'rate_per_unit', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right font-bold text-indigo-700">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="Design" value="${r.design_charges || 0}" oninput="updateOtherRow(${r.id}, 'design_charges', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right" data-field="design">
            </td>
            <td class="p-1.5">
                <input type="number" step="any" placeholder="Disc" value="${r.discount || 0}" oninput="updateOtherRow(${r.id}, 'discount', this.value)" class="w-full text-xs p-1 bg-white border border-slate-200 rounded text-right text-emerald-700">
            </td>
            <td id="other_total_${idx}" class="p-1.5 text-right font-bold text-slate-900 text-xs whitespace-nowrap">
                ₹${(r.total_amount || 0).toLocaleString('en-IN', {minimumFractionDigits: 2})}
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

function onRoundOffToggle() {
    const cb = document.getElementById('calc_auto_round');
    const roInp = document.getElementById('calc_round_off');
    if (cb && !cb.checked && roInp) {
        roInp.value = '0.00';
    }
    recalculateGrandTotal();
}

function onManualRoundOffInput() {
    const cb = document.getElementById('calc_auto_round');
    if (cb) cb.checked = false;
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

    const autoRoundCb = document.getElementById('calc_auto_round');
    const roundOffInp = document.getElementById('calc_round_off');
    let roundOffVal = 0.0;
    if (autoRoundCb && autoRoundCb.checked) {
        roundOffVal = Math.round((Math.round(grandTotal) - grandTotal) * 100) / 100;
        if (roundOffInp) roundOffInp.value = roundOffVal.toFixed(2);
    } else if (roundOffInp) {
        roundOffVal = parseFloat(roundOffInp.value) || 0.0;
    }
    const finalGrandTotal = Math.max(0, Math.round((grandTotal + roundOffVal) * 100) / 100);

    const gstAmtEl = document.getElementById('calc_gst_amount');
    if (gstAmtEl) gstAmtEl.value = gstAmount.toFixed(2);
    const grandEl = document.getElementById('calc_grand_total');
    if (grandEl) grandEl.value = finalGrandTotal.toFixed(2);

    recalculateLiveCosting(taxableAmount);
    recalculateBalance();
}

function recalculateLiveCosting(taxableAmount) {
    const strip = document.getElementById('calc_costing_strip');
    if (!strip) return;
    const rollsList = (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS) ? STOCK_ROLLS : [];
    const printPerSqft = (typeof SHOP_PRINT_COST !== 'undefined') ? parseFloat(SHOP_PRINT_COST || 0) : 0;
    const inkPerSqft = (typeof SHOP_INK_COST !== 'undefined') ? parseFloat(SHOP_INK_COST || 0) : 0;

    let printedSqft = 0, totalRollUsed = 0, totalWasteSqft = 0;
    let rawMedia = 0, wasteCost = 0, purGst = 0, explicitInkCost = 0, fallbackInkSqft = 0, explicitPrintCost = 0, fallbackPrintSqft = 0, highRateWarn = false, hasAnyRecipeCost = false;

    function _applyRecipeCost(rowItem, matSpecs, areaSqft, isFlexRow) {
        let rowHasCustomPrint = false;
        let rowHasCustomInk = false;
        const w0 = parseFloat(rowItem.width || 0), h0 = parseFloat(rowItem.height || 0);
        const wFt = rowItem.unit === 'in' ? w0 / 12.0 : (rowItem.unit === 'cm' ? w0 / 30.48 : w0);
        const hFt = rowItem.unit === 'in' ? h0 / 12.0 : (rowItem.unit === 'cm' ? h0 / 30.48 : h0);

        const rowUsesExcelRates = matSpecs.some(x =>
            parseFloat(x.print_charge || 0) > 0 || parseFloat(x.ink_cost_rate || 0) > 0 || (x.media_cost_override !== null && x.media_cost_override !== undefined)
        );
        if (rowUsesExcelRates) {
            rowHasCustomPrint = true;
            rowHasCustomInk = true;
            hasAnyRecipeCost = true;
        }

        matSpecs.forEach((mSpec, mIdx) => {
            const basisVal = (mSpec.basis || 'per_sqft');
            const qtyMult = (basisVal === 'per_sqft' && areaSqft > 0) ? areaSqft : (parseInt(rowItem.quantity) || 1);
            const pChg = parseFloat(mSpec.print_charge || 0);
            const iChg = parseFloat(mSpec.ink_cost_rate || 0);
            if (pChg > 0) explicitPrintCost += qtyMult * pChg;
            if (iChg > 0) explicitInkCost += qtyMult * iChg;

            // Resolve best-fit stock item when layer has alternate roll widths
            let resolvedSid = mSpec.stock_item_id;
            if ((!isFlexRow || mIdx > 0) && Array.isArray(mSpec.alt_stock_ids) && mSpec.alt_stock_ids.length > 0) {
                const cList = [];
                if (resolvedSid) cList.push(resolvedSid);
                mSpec.alt_stock_ids.forEach(aid => cList.push(aid));
                const picked = _pickBestRollCandidateJS(cList, rollsList, wFt, hFt);
                if (picked) resolvedSid = picked.id;
            }

            const st = resolvedSid ? rollsList.find(x => String(x.id) === String(resolvedSid)) : null;
            if (!st) {
                if (mSpec.media_cost_override !== null && mSpec.media_cost_override !== undefined && parseFloat(mSpec.media_cost_override) > 0) {
                    rawMedia += qtyMult * parseFloat(mSpec.media_cost_override);
                    hasAnyRecipeCost = true;
                }
                return;
            }
            hasAnyRecipeCost = true;
            const unitCost = parseFloat(st.cost || mSpec.unit_cost || 0);
            const isInk = !!mSpec.is_ink || st.type === 'Liquid';
            const gstPct = parseFloat(st.gst_rate ?? 18);
            const scale = Math.max(0.00001, parseFloat(mSpec.qty_per_unit ?? 1) || 0);
            const wPct = Math.max(0, parseFloat(mSpec.waste_percent ?? 0) || 0) / 100.0;
            const wMult = 1 + wPct;

            if (isInk) {
                rowHasCustomInk = true;
                const baseUnits = (basisVal === 'per_sqft' && areaSqft > 0)
                    ? (areaSqft * scale)
                    : ((parseInt(rowItem.quantity) || 1) * scale);
                const rowInk = baseUnits * wMult * unitCost;
                explicitInkCost += rowInk;
                purGst += rowInk * (gstPct / 100.0);
                return;
            }

            if (st.type === 'Roll' && unitCost >= 200) highRateWarn = true;
            let rowBaseMedia = 0, rowWasteCost = 0;
            if (basisVal === 'per_qty' || areaSqft <= 0) {
                const qUnits = (parseInt(rowItem.quantity) || 1) * scale;
                rowBaseMedia = qUnits * unitCost;
                rowWasteCost = qUnits * wPct * unitCost;
            } else {
                const usage = isFlexRow
                    ? calcFlexRowRollUsage(rowItem, st)
                    : { consumedSqft: areaSqft, wasteSqft: 0, printedSqft: areaSqft };
                const baseConsSqft = usage.consumedSqft * scale;
                const extraWasteSqft = baseConsSqft * wPct;
                const rollWasteSqft = (st.type === 'Roll' ? usage.wasteSqft * scale : 0);
                const totWasteSqft = rollWasteSqft + extraWasteSqft;
                const consSqft = baseConsSqft + extraWasteSqft;
                if (isFlexRow && mIdx === 0) {
                    totalRollUsed += consSqft;
                    totalWasteSqft += totWasteSqft;
                }
                const printedScaled = (st.type === 'Roll' ? usage.printedSqft : areaSqft) * scale;
                if (st.type === 'Sheet' && st.area_per_sheet > 0) {
                    rowBaseMedia = (printedScaled / st.area_per_sheet) * unitCost;
                    rowWasteCost = (totWasteSqft / st.area_per_sheet) * unitCost;
                } else if (st.type === 'Roll' && st.unit === 'Meter' && st.roll_width_m > 0) {
                    const factor = st.roll_width_m * 3.28084;
                    rowBaseMedia = (printedScaled / factor) * unitCost;
                    rowWasteCost = (totWasteSqft / factor) * unitCost;
                } else {
                    rowBaseMedia = printedScaled * unitCost;
                    rowWasteCost = totWasteSqft * unitCost;
                }
            }
            rawMedia += rowBaseMedia;
            wasteCost += rowWasteCost;
            purGst += (rowBaseMedia + rowWasteCost) * (gstPct / 100.0);
        });
        return { rowHasCustomPrint, rowHasCustomInk };
    }

    flexRows.forEach(r => {
        const sqft = parseFloat(r.total_sqft || 0);
        if (sqft <= 0) return;
        printedSqft += sqft;
        const layers = Array.isArray(r.material_layers) ? r.material_layers : [];
        if (layers.length > 0) {
            let rowHasExplicitRates = layers.some(l => (parseFloat(l.print_rate) || 0) > 0 || (parseFloat(l.ink_rate) || 0) > 0 || (l.media_cost_override !== null && l.media_cost_override !== undefined && parseFloat(l.media_cost_override) > 0));
            let usedAny = false;
            layers.forEach((l, lIdx) => {
                const st = l.stock_item_id ? rollsList.find(x => String(x.id) === String(l.stock_item_id)) : null;
                const hasOvr = l.media_cost_override !== null && l.media_cost_override !== undefined && parseFloat(l.media_cost_override) > 0;
                const hasLayerRates = (parseFloat(l.print_rate) || 0) > 0 || (parseFloat(l.ink_rate) || 0) > 0;
                if (!st && !hasOvr && !hasLayerRates) return;
                usedAny = true;
                hasAnyRecipeCost = true;
                const usage = calcLayerUsageAndCost(r, l, st);
                if (lIdx === 0) {
                    totalRollUsed += usage.deductSqft;
                    totalWasteSqft += usage.wasteSqft;
                }
                rawMedia += Math.max(0, usage.matCost - usage.wasteCost);
                wasteCost += usage.wasteCost;
                if (st) {
                    const gstPct = parseFloat(st.gst_rate ?? 18);
                    purGst += usage.matCost * (gstPct / 100.0);
                }
                if (rowHasExplicitRates) {
                    explicitPrintCost += sqft * (parseFloat(l.print_rate) || 0);
                    explicitInkCost += sqft * (parseFloat(l.ink_rate) || 0);
                }
            });
            if (usedAny) {
                if (!rowHasExplicitRates) {
                    fallbackPrintSqft += sqft;
                    fallbackInkSqft += sqft;
                }
                return;
            }
        }
        const w0 = parseFloat(r.width) || 0, h0 = parseFloat(r.height) || 0;
        const wFt0 = r.unit === 'in' ? w0 / 12.0 : (r.unit === 'cm' ? w0 / 30.48 : w0);
        const hFt0 = r.unit === 'in' ? h0 / 12.0 : (r.unit === 'cm' ? h0 / 30.48 : h0);
        const explicitId = r.stock_item_id || getDefaultStockRollForMedia(r.media_name, wFt0, hFt0);
        const recipe = getMediaRecipeList(r.media_name);

        let matSpecs = [];
        if (recipe.length > 0) {
            matSpecs = recipe;
        } else if (explicitId) {
            matSpecs.push({ stock_item_id: explicitId, qty_per_unit: 1, waste_percent: 0, basis: 'per_sqft', is_ink: false });
        }

        const res = _applyRecipeCost(r, matSpecs, sqft, true);
        if (!res.rowHasCustomPrint) fallbackPrintSqft += sqft;
        if (!res.rowHasCustomInk) fallbackInkSqft += sqft;
    });

    digitalRows.forEach(d => {
        const rec = getMediaRecipeList(d.media_name);
        if (rec.length > 0) _applyRecipeCost(d, rec, 0, false);
    });
    offsetRows.forEach(o => {
        const rec = getMediaRecipeList(o.item_name);
        if (rec.length > 0) _applyRecipeCost(o, rec, 0, false);
    });
    otherRows.forEach(oth => {
        const w = parseFloat(oth.width || 0), h = parseFloat(oth.height || 0), q = parseInt(oth.quantity || 1);
        const uLow = String(oth.unit || 'ft').trim().toLowerCase();
        const wFt = (uLow === 'in' || uLow === 'inch' || uLow === 'inches') ? (w / 12.0) : (uLow === 'cm' ? (w / 30.48) : w);
        const hFt = (uLow === 'in' || uLow === 'inch' || uLow === 'inches') ? (h / 12.0) : (uLow === 'cm' ? (h / 30.48) : h);
        const a = (w > 0 && h > 0) ? (wFt * hFt * q) : 0;
        if (a > 0) printedSqft += a;
        const rec = getMediaRecipeList(oth.item_name);
        if (rec.length > 0) {
            const specs = rec.map((m, idx) => (idx === 0 && oth.stock_item_id) ? Object.assign({}, m, { stock_item_id: oth.stock_item_id }) : m);
            _applyRecipeCost(oth, specs, a, false);
        } else {
            const oNameLow = String(oth.item_name || '').trim().toLowerCase();
            const stObj = oth.stock_item_id
                ? rollsList.find(x => String(x.id) === String(oth.stock_item_id))
                : (oNameLow ? rollsList.find(x => (x.name || '').trim().toLowerCase() === oNameLow) : null);
            if (stObj) {
                const useSqft = (a > 0 && (stObj.type === 'Roll' || stObj.type === 'Sheet'));
                _applyRecipeCost(oth, [{
                    stock_item_id: stObj.id,
                    qty_per_unit: 1,
                    waste_percent: 0,
                    basis: useSqft ? 'per_sqft' : 'per_qty',
                    is_ink: stObj.type === 'Liquid'
                }], a, false);
            }
        }
    });

    if (printedSqft <= 0 && !hasAnyRecipeCost && taxableAmount <= 0) {
        strip.classList.add('hidden');
        return;
    }

    const inkCost = explicitInkCost + (fallbackInkSqft * inkPerSqft);
    const printCost = explicitPrintCost + (fallbackPrintSqft * printPerSqft);
    const baseTotalCost = rawMedia + wasteCost + inkCost + printCost;
    const inclGstTotalCost = baseTotalCost + purGst;
    const coBook = (document.getElementById('order_company_id')?.value || document.getElementById('company_id')?.value || 'CASH').toUpperCase();
    const grandTotal = parseFloat(document.getElementById('calc_grand_total')?.value || taxableAmount || 0);
    // Cash/Non-GST book cannot claim Input GST, so landed Purchase GST is part of real cash cost; GST book recovers Input GST via ITC
    const effectiveCost = (coBook === 'CASH') ? inclGstTotalCost : baseTotalCost;
    const revenueRef = (coBook === 'CASH') ? grandTotal : taxableAmount;
    const margin = revenueRef - effectiveCost;
    const isProfit = margin >= 0;

    strip.classList.remove('hidden');
    strip.className = `px-2.5 py-1.5 rounded-xl border text-[10px] font-bold flex flex-wrap items-center justify-between gap-2 ${
        isProfit ? 'bg-emerald-50/90 border-emerald-300 text-emerald-950' : 'bg-rose-50/95 border-rose-300 text-rose-950'
    }`;
    const rollTag = totalRollUsed > 0
        ? `<span>Roll Used: <strong>${totalRollUsed.toFixed(2)} sq.ft</strong>${totalWasteSqft > 0 ? ` <span class="text-amber-800">(${printedSqft.toFixed(0)} + ${totalWasteSqft.toFixed(2)} waste)</span>` : ''}</span>`
        : '';
    strip.innerHTML = `
        <div class="flex flex-wrap items-center gap-2.5">
            ${rollTag}
            <span><i class="fa-solid fa-calculator mr-1"></i>Material: <strong>₹${rawMedia.toFixed(2)}</strong></span>
            <span>Waste/Gap: <strong>₹${wasteCost.toFixed(2)}</strong></span>
            <span>Pur.GST: <strong>₹${purGst.toFixed(2)}</strong></span>
            <span>Ink: <strong>₹${inkCost.toFixed(2)}</strong>${printCost > 0 ? ` · Print: <strong>₹${printCost.toFixed(2)}</strong>` : ''}</span>
            <span>Total Cost${coBook === 'CASH' ? ' (Incl.GST)' : ''}: <strong>₹${effectiveCost.toFixed(2)}</strong></span>
            ${highRateWarn ? '<span class="px-2 py-0.5 rounded bg-amber-200 text-amber-950 font-black">⚠ Check Roll Cost/Sq.Ft in Stock!</span>' : ''}
        </div>
        <span class="px-2 py-0.5 rounded-lg font-black ${isProfit ? 'bg-emerald-600 text-white' : 'bg-rose-600 text-white'}">
            ${isProfit ? 'PROFIT ✓' : 'LOSS ⚠'} ₹${margin.toFixed(2)}
        </span>
    `;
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
        const isWalkin = (document.getElementById('is_walkin_input') && document.getElementById('is_walkin_input').value === '1');
        const customerId = document.getElementById('customer_id').value;
        if (isWalkin) {
            const wName = (document.getElementById('walkin_customer_name') ? document.getElementById('walkin_customer_name').value.trim() : '');
            if (!wName) {
                e.preventDefault();
                alert("Please enter the Walk-in Customer Name for the printed bill.");
                if (document.getElementById('walkin_customer_name')) document.getElementById('walkin_customer_name').focus();
                return;
            }
        } else if (!customerId) {
            e.preventDefault();
            alert("Please select a customer first (or click 'Walk-in Bill').");
            return;
        }

        const validFlex = flexRows.filter(r => r.media_name || parseFloat(r.width) > 0 || parseFloat(r.height) > 0 || parseFloat(r.total_amount) > 0).map(r => {
            const copy = Object.assign({}, r);
            if (Array.isArray(r.material_layers) && r.material_layers.length > 0) {
                copy.material_layers = r.material_layers.map(l => ({
                    stock_item_id: l.stock_item_id || '',
                    cut_w: parseFloat(l.cut_w) || parseFloat(r.width) || 0,
                    cut_h: parseFloat(l.cut_h) || parseFloat(r.height) || 0,
                    unit: l.unit || r.unit || 'ft',
                    print_rate: parseFloat(l.print_rate) || 0,
                    ink_rate: parseFloat(l.ink_rate) || 0,
                    media_cost_override: l.media_cost_override ?? null
                }));
            }
            return copy;
        });
        const validDigital = digitalRows.filter(r => r.media_name || parseFloat(r.total_amount) > 0);
        const validOffset = offsetRows.filter(r => r.item_name || parseFloat(r.total_amount) > 0);
        const validOther = otherRows.filter(r => r.item_name || parseFloat(r.total_amount) > 0);
        const incompleteFlex = validFlex.find(r => r.media_name && (!(parseFloat(r.width) > 0) || !(parseFloat(r.height) > 0)));
        if (incompleteFlex) {
            e.preventDefault();
            alert("Please enter Width & Height for Flex item: " + incompleteFlex.media_name);
            return;
        }
        const totalItems = validFlex.length + validDigital.length + validOffset.length + validOther.length;
        if (totalItems === 0) {
            e.preventDefault();
            alert("Please enter at least one complete item (Flex, Digital, Offset, or Other).");
            return;
        }

        // Pack into hidden inputs
        document.getElementById('flex_items_json').value = JSON.stringify(validFlex);
        document.getElementById('digital_items_json').value = JSON.stringify(validDigital);
        document.getElementById('offset_items_json').value = JSON.stringify(validOffset);
        document.getElementById('other_items_json').value = JSON.stringify(validOther);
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
    const sw = document.getElementById('send_whatsapp');
    if (sw) sw.checked = false;
    if (document.getElementById('is_walkin_input')) toggleWalkinMode(false);
    ['walkin_customer_name', 'walkin_customer_phone', 'walkin_customer_address', 'walkin_customer_gstin'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.value = '';
    });
    onCustomerSelected('');
    if (skipDefaultRow === false) addFlexRow();
    renderFlexRows();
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
    if (!document.getElementById('otherMediaDatalist')) {
        const seenNames = new Set();
        const opts = [];
        if (typeof OTHER_MEDIAS !== 'undefined' && OTHER_MEDIAS.length) {
            OTHER_MEDIAS.forEach(m => {
                const nm = String(m.name || '').trim();
                if (nm && !seenNames.has(nm.toLowerCase())) {
                    seenNames.add(nm.toLowerCase());
                    opts.push(`<option value="${escAttr(nm)}">`);
                }
            });
        }
        if (typeof STOCK_ROLLS !== 'undefined' && STOCK_ROLLS.length) {
            STOCK_ROLLS.forEach(st => {
                const nm = String(st.name || '').trim();
                if (nm && !seenNames.has(nm.toLowerCase())) {
                    seenNames.add(nm.toLowerCase());
                    opts.push(`<option value="${escAttr(nm)}">`);
                }
            });
        }
        if (opts.length) {
            const dl = document.createElement('datalist');
            dl.id = 'otherMediaDatalist';
            dl.innerHTML = opts.join('');
            document.body.appendChild(dl);
        }
    }
    if (typeof PRELOAD_DATA !== 'undefined' && PRELOAD_DATA) {
        if (typeof PRELOAD_WALKIN !== 'undefined' && PRELOAD_WALKIN && document.getElementById('is_walkin_input')) {
            toggleWalkinMode(true);
            const wn = document.getElementById('walkin_customer_name');
            const wp = document.getElementById('walkin_customer_phone');
            if (wn && typeof PRELOAD_WALKIN_NAME !== 'undefined' && PRELOAD_WALKIN_NAME) wn.value = PRELOAD_WALKIN_NAME;
            if (wp && typeof PRELOAD_WALKIN_PHONE !== 'undefined' && PRELOAD_WALKIN_PHONE) wp.value = PRELOAD_WALKIN_PHONE;
        } else if (typeof PRELOAD_CUSTOMER_ID !== 'undefined' && PRELOAD_CUSTOMER_ID) {
            const sel = document.getElementById('customer_id');
            if (sel) {
                sel.value = String(PRELOAD_CUSTOMER_ID);
                onCustomerSelected(PRELOAD_CUSTOMER_ID);
            }
        }
        flexRows = (PRELOAD_DATA.flex || []).map(r => {
            const copy = Object.assign({}, r);
            if (Array.isArray(r.recipe_rolls) && r.recipe_rolls.length > 0 && typeof r.recipe_rolls[0] === 'object') {
                const rec = getMediaRecipeList(r.media_name);
                copy.material_layers = r.recipe_rolls.map((l, lIdx) => ({
                    stock_item_id: l.stock_item_id ? String(l.stock_item_id) : '',
                    cut_w: l.cut_w || r.width || '',
                    cut_h: l.cut_h || r.height || '',
                    unit: l.unit || r.unit || 'ft',
                    print_rate: parseFloat(l.print_rate) || 0,
                    ink_rate: parseFloat(l.ink_rate) || 0,
                    media_cost_override: (l.media_cost_override !== undefined && l.media_cost_override !== null) ? l.media_cost_override : (rec[lIdx] ? rec[lIdx].media_cost_override ?? null : null),
                    manual_size: (parseFloat(l.cut_w || 0) !== parseFloat(r.width || 0) || parseFloat(l.cut_h || 0) !== parseFloat(r.height || 0)),
                    manual_stock: !!l.stock_item_id
                }));
                if (copy.material_layers.length > 1 || copy.material_layers.some(l => l.manual_size)) {
                    copy._show_materials = true;
                }
            }
            copy._manual_extra = (parseFloat(r.other_charges) || 0);
            return copy;
        });
        digitalRows = PRELOAD_DATA.digital || [];
        offsetRows = PRELOAD_DATA.offset || [];
        otherRows = PRELOAD_DATA.other || [];
        renderFlexRows();
        renderDigitalRows();
        renderOffsetRows();
        renderOtherRows();
        recalculateGrandTotal();
        if (flexRows.length === 0) {
            if (digitalRows.length > 0) switchSection('digital');
            else if (offsetRows.length > 0) switchSection('offset');
            else if (otherRows.length > 0) switchSection('other');
        }
    } else {
        resetNewBillForm(true);
        if (typeof PRELOAD_CUSTOMER_ID !== 'undefined' && PRELOAD_CUSTOMER_ID) {
            const sel = document.getElementById('customer_id');
            if (sel) {
                sel.value = String(PRELOAD_CUSTOMER_ID);
                onCustomerSelected(PRELOAD_CUSTOMER_ID);
            }
        }
    }
});
