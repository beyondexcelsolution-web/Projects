// Purchase Entry — Sale-Style 4-Category Tabbed Grid + Multi-Unit (ft / in / m / sqf) Calculator

let purActiveTab = 'Roll';

function openQuickSupModal() {
    document.getElementById('quickSupModal')?.classList.remove('hidden');
}

function closeQuickSupModal() {
    document.getElementById('quickSupModal')?.classList.add('hidden');
}

function onSupplierChange() {
    const sel = document.getElementById('pur_sup_id');
    const sid = sel ? sel.value : '';
    const meta = (window.PUR_SUP_META && sid && window.PUR_SUP_META[sid]) ? window.PUR_SUP_META[sid] : null;
    const payEl = document.getElementById('pur_sup_payable');
    const gstEl = document.getElementById('pur_sup_gstin');
    const stEl = document.getElementById('p_state');
    if (payEl) {
        const pay = meta ? Number(meta.payable || 0) : 0;
        payEl.textContent = '₹' + pay.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }
    if (gstEl) {
        gstEl.textContent = (meta && meta.gstin) ? meta.gstin : 'Not Provided';
    }
    if (stEl && meta && meta.state) {
        stEl.value = meta.state;
    }
}

function switchPurTab(tab) {
    purActiveTab = tab;
    const activeColors = {
        Roll: 'border-pink-500 text-pink-700 bg-pink-50/70',
        Sheet: 'border-emerald-500 text-emerald-700 bg-emerald-50/70',
        Piece: 'border-violet-500 text-violet-700 bg-violet-50/70',
        Liquid: 'border-amber-500 text-amber-700 bg-amber-50/70',
    };
    document.querySelectorAll('.pur-tab-btn').forEach(btn => {
        const t = btn.dataset.tab;
        const isActive = (t === tab);
        btn.className = isActive
            ? `pur-tab-btn px-3.5 py-2.5 text-xs font-extrabold border-b-2 rounded-t-xl flex items-center gap-1.5 transition ${activeColors[t] || 'border-indigo-500 text-indigo-700 bg-indigo-50/60'}`
            : 'pur-tab-btn px-3.5 py-2.5 text-xs font-bold text-slate-600 hover:text-slate-900 border-b-2 border-transparent rounded-t-xl flex items-center gap-1.5 transition';
    });
    document.querySelectorAll('.pur-tab-panel').forEach(p => {
        p.classList.toggle('hidden', p.id !== `purPanel_${tab}`);
    });
    const tbody = document.getElementById(`purRows_${tab}`);
    if (tbody && tbody.children.length === 0) {
        addPurRow(tab);
    }
}

function addActivePurRow() {
    addPurRow(purActiveTab);
}

function addActivePurRows(n) {
    for (let i = 0; i < (n || 1); i++) addPurRow(purActiveTab);
}

function _escHtml(s) {
    return String(s || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function _purGstOptionsHtml(selectedPct) {
    const opts = [0, 5, 12, 18, 28];
    return opts.map(v => `<option value="${v}" ${Number(selectedPct) === v ? 'selected' : ''}>${v}%</option>`).join('');
}

function _toFt(val, unit) {
    const v = parseFloat(val || 0);
    if (v <= 0) return 0;
    if (unit === 'in') return v / 12.0;
    if (unit === 'm') return v * 3.28084;
    return v; // 'ft'
}

function addPurRow(stype, prefill) {
    const tbody = document.getElementById(`purRows_${stype}`);
    if (!tbody) return;
    const defGap = parseFloat(document.getElementById('p_def_gap')?.value || 2);
    const defMin = parseFloat(document.getElementById('p_def_min')?.value || (stype === 'Roll' ? 200 : (stype === 'Sheet' ? 50 : 10)));
    const p = prefill || {};
    const tr = document.createElement('tr');
    tr.className = 'pur-item-row hover:bg-slate-50/70 transition align-top';
    tr.dataset.stype = stype;

    if (stype === 'Roll') {
        tr.innerHTML = `
            <td class="py-2 pl-2.5 pr-1">
                <input type="hidden" class="p-sid" value="${p.stock_item_id || 0}">
                <input type="text" list="dl_Roll" value="${_escHtml(p.name)}" placeholder="Type / select roll name..." oninput="onPurNameInput(this)" class="p-name w-full px-2 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-slate-900 text-xs outline-none focus:border-pink-500">
                <div class="flex gap-1 mt-1">
                    <input type="text" value="${_escHtml(p.category || 'Flex Roll')}" placeholder="Group" class="p-cat w-1/2 px-1.5 py-0.5 bg-slate-50 border border-slate-200 rounded text-[10px] font-semibold text-slate-600 outline-none">
                    <input type="text" value="${_escHtml(p.hsn_sac || '')}" placeholder="HSN" class="p-hsn w-1/2 px-1.5 py-0.5 bg-slate-50 border border-slate-200 rounded text-[10px] font-mono text-slate-600 outline-none">
                </div>
                <input type="hidden" class="p-gap" value="${p.roll_gap_inches ?? defGap}">
                <input type="hidden" class="p-min" value="${p.min_stock ?? defMin}">
                <input type="hidden" class="p-spec" value="${_escHtml(p.specification || '')}">
            </td>
            <td class="py-2 px-1">
                <div class="flex">
                    <input type="number" step="0.01" min="0" value="${p.roll_width_ft ?? 10}" oninput="recalcPurAll()" class="p-rw w-12 px-1 py-1.5 bg-white border border-slate-300 rounded-l-lg font-bold text-center text-xs outline-none">
                    <select onchange="onPurRowUnitChange(this); recalcPurAll()" class="p-rw-u px-1 py-1.5 bg-slate-100 border border-l-0 border-slate-300 rounded-r-lg font-extrabold text-[11px] text-slate-700 outline-none">
                        <option value="ft" ${(p.roll_width_unit || 'ft') === 'ft' ? 'selected' : ''}>ft</option>
                        <option value="in" ${p.roll_width_unit === 'in' ? 'selected' : ''}>in</option>
                        <option value="m" ${p.roll_width_unit === 'm' ? 'selected' : ''}>M</option>
                        <option value="sqf" ${p.roll_width_unit === 'sqf' ? 'selected' : ''}>sqf</option>
                    </select>
                </div>
            </td>
            <td class="py-2 px-1">
                <div class="flex p-rl-wrap">
                    <input type="number" step="0.01" min="0" value="${p.roll_length_m ?? 70}" oninput="recalcPurAll()" class="p-rl w-12 px-1 py-1.5 bg-white border border-slate-300 rounded-l-lg font-bold text-center text-xs outline-none">
                    <select onchange="recalcPurAll()" class="p-rl-u px-1 py-1.5 bg-slate-100 border border-l-0 border-slate-300 rounded-r-lg font-extrabold text-[11px] text-slate-700 outline-none">
                        <option value="m" ${(p.roll_length_unit || 'm') === 'm' ? 'selected' : ''}>M</option>
                        <option value="ft" ${p.roll_length_unit === 'ft' ? 'selected' : ''}>ft</option>
                        <option value="in" ${p.roll_length_unit === 'in' ? 'selected' : ''}>in</option>
                    </select>
                </div>
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.01" min="0" value="${p.qty ?? 1}" oninput="recalcPurAll()" class="p-qty w-11 px-1 py-1.5 bg-white border border-slate-300 rounded-lg font-extrabold text-center text-xs outline-none">
            </td>
            <td class="py-2 px-1 text-right whitespace-nowrap">
                <div class="p-sqft-disp font-extrabold text-emerald-700 text-xs">0 sq.ft</div>
                <div class="p-persqf-disp text-[10px] text-slate-400 font-semibold">₹0.00/sf</div>
            </td>
            <td class="py-2 px-1">
                <div class="flex">
                    <input type="number" step="0.01" min="0" value="${p.unit_price ?? 0}" oninput="recalcPurAll()" class="p-rate w-14 px-1.5 py-1.5 bg-white border border-slate-300 rounded-l-lg font-bold text-right text-xs outline-none">
                    <select onchange="recalcPurAll()" class="p-pper px-1 py-1.5 bg-slate-100 border border-l-0 border-slate-300 rounded-r-lg font-extrabold text-[11px] text-slate-700 outline-none">
                        <option value="sqf" ${(p.price_per || 'sqf') === 'sqf' ? 'selected' : ''}>sq.ft</option>
                        <option value="roll" ${(p.price_per || 'sqf') === 'roll' ? 'selected' : ''}>Roll</option>
                    </select>
                </div>
            </td>
            <td class="py-2 px-1 text-right">
                <input type="number" step="0.01" min="0" value="0" oninput="onPurBaseTotalInput(this)" onblur="recalcPurAll()" title="Taxable Roll Total Price (Excl. GST) - edit to auto-calc Rate" class="p-base-tot w-20 px-1.5 py-1.5 bg-slate-50 border border-slate-300 rounded-lg font-extrabold text-right text-slate-800 text-xs outline-none focus:bg-white focus:border-pink-500">
                <div class="p-unit-tot-disp text-[10px] text-slate-400 font-semibold whitespace-nowrap"></div>
            </td>
            <td class="py-2 px-1">
                <select onchange="recalcPurAll()" class="p-gst w-14 px-1 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-center text-xs outline-none">
                    ${_purGstOptionsHtml(p.gst_rate ?? 18)}
                </select>
            </td>
            <td class="py-2 px-1 text-right font-black text-slate-900 whitespace-nowrap p-tot-disp">₹0.00</td>
            <td class="py-2 pl-1 pr-2 text-center">
                <button type="button" onclick="removePurRow(this)" class="p-1 text-slate-400 hover:text-rose-600 transition" title="Remove row"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        `;
    } else if (stype === 'Sheet') {
        tr.innerHTML = `
            <td class="py-2 pl-2.5 pr-1">
                <input type="hidden" class="p-sid" value="${p.stock_item_id || 0}">
                <input type="text" list="dl_Sheet" value="${_escHtml(p.name)}" placeholder="Type / select sheet name..." oninput="onPurNameInput(this)" class="p-name w-full px-2 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-slate-900 text-xs outline-none focus:border-emerald-500">
                <div class="flex gap-1 mt-1">
                    <input type="text" value="${_escHtml(p.category || 'Sheet Stock')}" placeholder="Group" class="p-cat w-1/2 px-1.5 py-0.5 bg-slate-50 border border-slate-200 rounded text-[10px] font-semibold text-slate-600 outline-none">
                    <input type="number" step="0.1" value="${p.thickness_mm || 0}" placeholder="mm" class="p-thick w-1/4 px-1 py-0.5 bg-slate-50 border border-slate-200 rounded text-[10px] text-center outline-none" title="Thickness mm">
                    <input type="text" value="${_escHtml(p.hsn_sac || '')}" placeholder="HSN" class="p-hsn w-1/4 px-1 py-0.5 bg-slate-50 border border-slate-200 rounded text-[10px] font-mono text-slate-600 outline-none">
                </div>
                <input type="hidden" class="p-min" value="${p.min_stock ?? defMin}">
                <input type="hidden" class="p-spec" value="${_escHtml(p.specification || '')}">
            </td>
            <td class="py-2 px-1">
                <div class="flex">
                    <input type="number" step="0.01" min="0" value="${p.sheet_width_ft ?? 8}" oninput="recalcPurAll()" class="p-shw w-12 px-1 py-1.5 bg-white border border-slate-300 rounded-l-lg font-bold text-center text-xs outline-none">
                    <select onchange="onPurSheetUnitChange(this); recalcPurAll()" class="p-shu px-1 py-1.5 bg-slate-100 border border-l-0 border-slate-300 rounded-r-lg font-extrabold text-[11px] text-slate-700 outline-none">
                        <option value="ft" ${(p.sheet_unit || 'ft') === 'ft' ? 'selected' : ''}>ft</option>
                        <option value="in" ${p.sheet_unit === 'in' ? 'selected' : ''}>in</option>
                        <option value="m" ${p.sheet_unit === 'm' ? 'selected' : ''}>M</option>
                        <option value="sqf" ${p.sheet_unit === 'sqf' ? 'selected' : ''}>sqf</option>
                    </select>
                </div>
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.01" min="0" value="${p.sheet_length_ft ?? 4}" oninput="recalcPurAll()" class="p-shl w-12 px-1 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-center text-xs outline-none">
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.01" min="0" value="${p.qty ?? 1}" oninput="recalcPurAll()" class="p-qty w-11 px-1 py-1.5 bg-white border border-slate-300 rounded-lg font-extrabold text-center text-xs outline-none">
            </td>
            <td class="py-2 px-1 text-right whitespace-nowrap">
                <div class="p-sqft-disp font-extrabold text-emerald-700 text-xs">0 sq.ft</div>
                <div class="p-persqf-disp text-[10px] text-slate-400 font-semibold">₹0.00/sf</div>
            </td>
            <td class="py-2 px-1">
                <div class="flex">
                    <input type="number" step="0.01" min="0" value="${p.unit_price ?? 0}" oninput="recalcPurAll()" class="p-rate w-14 px-1.5 py-1.5 bg-white border border-slate-300 rounded-l-lg font-bold text-right text-xs outline-none">
                    <select onchange="recalcPurAll()" class="p-pper px-1 py-1.5 bg-slate-100 border border-l-0 border-slate-300 rounded-r-lg font-extrabold text-[11px] text-slate-700 outline-none">
                        <option value="sqf" ${(p.price_per || 'sqf') === 'sqf' ? 'selected' : ''}>sq.ft</option>
                        <option value="sheet" ${(p.price_per || 'sqf') === 'sheet' ? 'selected' : ''}>Sheet</option>
                    </select>
                </div>
            </td>
            <td class="py-2 px-1 text-right">
                <input type="number" step="0.01" min="0" value="0" oninput="onPurBaseTotalInput(this)" onblur="recalcPurAll()" title="Taxable Sheet Total Price (Excl. GST) - edit to auto-calc Rate" class="p-base-tot w-20 px-1.5 py-1.5 bg-slate-50 border border-slate-300 rounded-lg font-extrabold text-right text-slate-800 text-xs outline-none focus:bg-white focus:border-emerald-500">
                <div class="p-unit-tot-disp text-[10px] text-slate-400 font-semibold whitespace-nowrap"></div>
            </td>
            <td class="py-2 px-1">
                <select onchange="recalcPurAll()" class="p-gst w-14 px-1 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-center text-xs outline-none">
                    ${_purGstOptionsHtml(p.gst_rate ?? 18)}
                </select>
            </td>
            <td class="py-2 px-1 text-right font-black text-slate-900 whitespace-nowrap p-tot-disp">₹0.00</td>
            <td class="py-2 pl-1 pr-2 text-center">
                <button type="button" onclick="removePurRow(this)" class="p-1 text-slate-400 hover:text-rose-600 transition" title="Remove row"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        `;
    } else if (stype === 'Piece') {
        tr.innerHTML = `
            <td class="py-2 pl-2.5 pr-1">
                <input type="hidden" class="p-sid" value="${p.stock_item_id || 0}">
                <input type="text" list="dl_Piece" value="${_escHtml(p.name)}" placeholder="Type / select piece item..." oninput="onPurNameInput(this)" class="p-name w-full px-2 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-slate-900 text-xs outline-none focus:border-violet-500">
                <input type="hidden" class="p-min" value="${p.min_stock ?? defMin}">
            </td>
            <td class="py-2 px-1">
                <input type="text" value="${_escHtml(p.specification || p.category || '')}" placeholder="Spec / Category" class="p-spec w-full px-2 py-1.5 bg-white border border-slate-300 rounded-lg text-xs outline-none">
                <input type="hidden" class="p-cat" value="${_escHtml(p.category || 'Piece')}">
            </td>
            <td class="py-2 px-1">
                <input type="text" value="${_escHtml(p.hsn_sac || '')}" placeholder="HSN" class="p-hsn w-16 px-1.5 py-1.5 bg-slate-50 border border-slate-300 rounded-lg font-mono text-xs outline-none">
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.01" min="0" value="${p.qty ?? 1}" oninput="recalcPurAll()" class="p-qty w-14 px-1.5 py-1.5 bg-white border border-slate-300 rounded-lg font-extrabold text-center text-xs outline-none">
            </td>
            <td class="py-2 px-1">
                <select class="p-unit w-16 px-1 py-1.5 bg-slate-50 border border-slate-300 rounded-lg font-bold text-xs outline-none">
                    <option value="Piece" ${(p.unit || 'Piece') === 'Piece' ? 'selected' : ''}>Piece</option>
                    <option value="Box" ${p.unit === 'Box' ? 'selected' : ''}>Box</option>
                    <option value="Set" ${p.unit === 'Set' ? 'selected' : ''}>Set</option>
                    <option value="Roll" ${p.unit === 'Roll' ? 'selected' : ''}>Roll</option>
                    <option value="Kg" ${p.unit === 'Kg' ? 'selected' : ''}>Kg</option>
                </select>
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.01" min="0" value="${p.unit_price ?? 0}" oninput="recalcPurAll()" class="p-rate w-20 px-1.5 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-right text-xs outline-none">
            </td>
            <td class="py-2 px-1">
                <select onchange="recalcPurAll()" class="p-gst w-14 px-1 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-center text-xs outline-none">
                    ${_purGstOptionsHtml(p.gst_rate ?? 18)}
                </select>
            </td>
            <td class="py-2 px-1 text-right font-black text-slate-900 whitespace-nowrap p-tot-disp">₹0.00</td>
            <td class="py-2 pl-1 pr-2 text-center">
                <button type="button" onclick="removePurRow(this)" class="p-1 text-slate-400 hover:text-rose-600 transition" title="Remove row"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        `;
    } else {
        // Liquid / Ink Stock
        tr.innerHTML = `
            <td class="py-2 pl-2.5 pr-1">
                <input type="hidden" class="p-sid" value="${p.stock_item_id || 0}">
                <input type="text" list="dl_Liquid" value="${_escHtml(p.name)}" placeholder="Type / select ink name..." oninput="onPurNameInput(this)" class="p-name w-full px-2 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-slate-900 text-xs outline-none focus:border-amber-500">
                <input type="hidden" class="p-min" value="${p.min_stock ?? defMin}">
            </td>
            <td class="py-2 px-1">
                <input type="text" value="${_escHtml(p.specification || p.category || '')}" placeholder="e.g. Eco Solvent C/M/Y/K" class="p-spec w-full px-2 py-1.5 bg-white border border-slate-300 rounded-lg text-xs outline-none">
                <div class="flex gap-1 mt-1">
                    <input type="text" value="${_escHtml(p.category || 'Ink Stock')}" placeholder="Group" class="p-cat w-1/2 px-1.5 py-0.5 bg-slate-50 border border-slate-200 rounded text-[10px] font-semibold text-slate-600 outline-none">
                    <input type="text" value="${_escHtml(p.hsn_sac || '')}" placeholder="HSN" class="p-hsn w-1/2 px-1.5 py-0.5 bg-slate-50 border border-slate-200 rounded text-[10px] font-mono text-slate-600 outline-none">
                </div>
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.1" min="0" value="${p.pack_size_ltr ?? 1}" oninput="recalcPurAll()" class="p-pack w-16 px-1.5 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-center text-xs outline-none">
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.01" min="0" value="${p.qty ?? 1}" oninput="recalcPurAll()" class="p-qty w-14 px-1.5 py-1.5 bg-white border border-slate-300 rounded-lg font-extrabold text-center text-xs outline-none">
            </td>
            <td class="py-2 px-1 text-right whitespace-nowrap">
                <div class="p-sqft-disp font-extrabold text-amber-700 text-xs">1.00 Ltr</div>
                <div class="p-persqf-disp text-[10px] text-slate-400 font-semibold">₹0.00/Ltr</div>
            </td>
            <td class="py-2 px-1">
                <input type="number" step="0.01" min="0" value="${p.unit_price ?? 0}" oninput="recalcPurAll()" class="p-rate w-20 px-1.5 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-right text-xs outline-none">
            </td>
            <td class="py-2 px-1">
                <select onchange="recalcPurAll()" class="p-gst w-14 px-1 py-1.5 bg-white border border-slate-300 rounded-lg font-bold text-center text-xs outline-none">
                    ${_purGstOptionsHtml(p.gst_rate ?? 18)}
                </select>
            </td>
            <td class="py-2 px-1 text-right font-black text-slate-900 whitespace-nowrap p-tot-disp">₹0.00</td>
            <td class="py-2 pl-1 pr-2 text-center">
                <button type="button" onclick="removePurRow(this)" class="p-1 text-slate-400 hover:text-rose-600 transition" title="Remove row"><i class="fa-solid fa-trash-can"></i></button>
            </td>
        `;
    }

    tbody.appendChild(tr);
    if (stype === 'Roll') {
        const uSel = tr.querySelector('.p-rw-u');
        if (uSel) onPurRowUnitChange(uSel);
    } else if (stype === 'Sheet') {
        const uSel = tr.querySelector('.p-shu');
        if (uSel) onPurSheetUnitChange(uSel);
    }
    recalcPurAll();
}

function removePurRow(btn) {
    const tr = btn.closest('tr');
    const tbody = tr?.parentElement;
    if (!tr || !tbody) return;
    tr.remove();
    if (tbody.children.length === 0) {
        addPurRow(tr.dataset.stype || purActiveTab);
    } else {
        recalcPurAll();
    }
}

function onPurRowUnitChange(sel) {
    const tr = sel.closest('tr');
    if (!tr) return;
    const isSqf = (sel.value === 'sqf');
    const rlWrap = tr.querySelector('.p-rl-wrap');
    const rlInp = tr.querySelector('.p-rl');
    const rlU = tr.querySelector('.p-rl-u');
    if (rlWrap) rlWrap.classList.toggle('opacity-40', isSqf);
    if (rlInp) rlInp.disabled = isSqf;
    if (rlU) rlU.disabled = isSqf;
}

function onPurSheetUnitChange(sel) {
    const tr = sel.closest('tr');
    if (!tr) return;
    const isSqf = (sel.value === 'sqf');
    const shl = tr.querySelector('.p-shl');
    if (shl) {
        shl.disabled = isSqf;
        shl.classList.toggle('opacity-40', isSqf);
    }
}

function onPurNameInput(inp) {
    const tr = inp.closest('tr');
    if (!tr) return;
    const stype = tr.dataset.stype;
    const raw = (inp.value || '').trim().toLowerCase();
    const sidEl = tr.querySelector('.p-sid');
    if (!raw || !Array.isArray(window.PUR_STOCK_META)) {
        if (sidEl) sidEl.value = '0';
        recalcPurAll();
        return;
    }
    const match = window.PUR_STOCK_META.find(x => x.stock_type === stype && x.name.toLowerCase() === raw);
    if (!match) {
        if (sidEl) sidEl.value = '0';
        recalcPurAll();
        return;
    }
    if (sidEl) sidEl.value = String(match.id);
    const catEl = tr.querySelector('.p-cat');
    const hsnEl = tr.querySelector('.p-hsn');
    const minEl = tr.querySelector('.p-min');
    const specEl = tr.querySelector('.p-spec');
    const rateEl = tr.querySelector('.p-rate');
    const gstEl = tr.querySelector('.p-gst');
    const pperEl = tr.querySelector('.p-pper');
    if (catEl && match.category) catEl.value = match.category;
    if (hsnEl && match.hsn_sac) hsnEl.value = match.hsn_sac;
    if (minEl) minEl.value = String(match.min_stock || 100);
    if (specEl && match.specification) specEl.value = match.specification;
    if ((stype === 'Roll' || stype === 'Sheet') && pperEl) {
        if ((match.purchase_rate || 0) > 0) {
            pperEl.value = 'sqf';
            if (rateEl) rateEl.value = String(match.purchase_rate);
        } else if ((match.unit_price || 0) > 0) {
            pperEl.value = (stype === 'Roll') ? 'roll' : 'sheet';
            if (rateEl) rateEl.value = String(match.unit_price);
        } else if (rateEl) {
            rateEl.value = '0';
        }
    } else if (rateEl) {
        rateEl.value = String(match.unit_price || match.purchase_rate || 0);
    }
    if (gstEl) gstEl.value = String(Math.round(match.gst_rate ?? 18));

    if (stype === 'Roll') {
        const wFt = match.roll_width_m ? (match.roll_width_m * 3.28084) : 10;
        const isMetric = match.roll_width_m > 0 && Math.abs(wFt - Math.round(wFt)) > 0.08;
        const rwEl = tr.querySelector('.p-rw');
        const rwUEl = tr.querySelector('.p-rw-u');
        const rlEl = tr.querySelector('.p-rl');
        const rlUEl = tr.querySelector('.p-rl-u');
        const gapEl = tr.querySelector('.p-gap');
        if (rwUEl) {
            rwUEl.value = isMetric ? 'm' : 'ft';
            onPurRowUnitChange(rwUEl);
        }
        if (rwEl) rwEl.value = isMetric ? Number(match.roll_width_m).toFixed(2) : wFt.toFixed(2);
        if (rlEl) rlEl.value = String(match.roll_length_m || 70);
        if (rlUEl) rlUEl.value = 'm';
        if (gapEl) gapEl.value = String(match.roll_gap_inches || 2);
    } else if (stype === 'Sheet') {
        const shw = tr.querySelector('.p-shw');
        const shl = tr.querySelector('.p-shl');
        const shu = tr.querySelector('.p-shu');
        const thk = tr.querySelector('.p-thick');
        if (shu) {
            shu.value = 'ft';
            onPurSheetUnitChange(shu);
        }
        if (shw) shw.value = String(match.sheet_width_ft || 8);
        if (shl) shl.value = String(match.sheet_length_ft || 4);
        if (thk) thk.value = String(match.thickness_mm || 0);
    } else if (stype === 'Piece') {
        const unitEl = tr.querySelector('.p-unit');
        if (unitEl && match.unit) unitEl.value = match.unit;
    } else if (stype === 'Liquid') {
        const pkEl = tr.querySelector('.p-pack');
        if (pkEl) pkEl.value = String(match.pack_size_ltr || 1);
    }
    recalcPurAll();
}

function onPurBaseTotalInput(inp) {
    const tr = inp.closest('tr');
    if (!tr) return;
    const bookId = document.getElementById('pur_book_id')?.value || 'CASH';
    const baseTotal = Math.max(0, parseFloat(inp.value || 0) || 0);
    const qty = parseFloat(tr.querySelector('.p-qty')?.value || 0) || 0;
    const info = _readPurRow(tr, bookId);
    const denom = (info.pricePer === 'sqf') ? (info.totalSqft || info.nativeStock || 0) : qty;
    let newRate = 0;
    if (denom > 0) {
        newRate = baseTotal / denom;
    }
    const rateInp = tr.querySelector('.p-rate');
    if (rateInp) {
        if (newRate <= 0) {
            rateInp.value = '0';
        } else {
            const r2 = Number(newRate.toFixed(2));
            const r4 = Number(newRate.toFixed(4));
            rateInp.value = String(Math.abs(r2 * denom - baseTotal) > 0.02 ? r4 : r2);
        }
    }
    recalcPurAll();
}

function _readPurRow(tr, bookId) {
    const stype = tr.dataset.stype;
    const name = (tr.querySelector('.p-name')?.value || '').trim();
    const sid = parseInt(tr.querySelector('.p-sid')?.value || '0');
    const qty = parseFloat(tr.querySelector('.p-qty')?.value || 0);
    const rate = parseFloat(tr.querySelector('.p-rate')?.value || 0);
    const gstPct = (bookId === 'GST') ? parseFloat(tr.querySelector('.p-gst')?.value || 0) : 0;
    const cat = (tr.querySelector('.p-cat')?.value || '').trim();
    const hsn = (tr.querySelector('.p-hsn')?.value || '').trim();
    const minStk = parseFloat(tr.querySelector('.p-min')?.value || 100);
    let spec = (tr.querySelector('.p-spec')?.value || '').trim();

    let nativeStock = qty;
    let totalSqft = 0;
    let baseAmt = rate * qty;
    let pricePer = 'roll';
    let stockDisp = '';
    let perUnitDisp = '';
    let unitBaseDisp = '';
    const extra = {};

    if (stype === 'Roll') {
        const rw = parseFloat(tr.querySelector('.p-rw')?.value || 0);
        const rwU = tr.querySelector('.p-rw-u')?.value || 'ft';
        const rl = parseFloat(tr.querySelector('.p-rl')?.value || 0);
        const rlU = tr.querySelector('.p-rl-u')?.value || 'm';
        const gap = parseFloat(tr.querySelector('.p-gap')?.value || 2);
        pricePer = tr.querySelector('.p-pper')?.value || 'roll';

        let oneSqft = 0;
        if (rwU === 'sqf') {
            oneSqft = rw > 0 ? rw : 0;
        } else if (rw > 0 && rl > 0) {
            if (rwU === 'm' && rlU === 'm') {
                oneSqft = Math.round(rw * rl * 10.76391);
            } else {
                oneSqft = _toFt(rw, rwU) * _toFt(rl, rlU);
            }
        }
        totalSqft = oneSqft * qty;
        nativeStock = totalSqft;
        baseAmt = (pricePer === 'sqf') ? (rate * totalSqft) : (rate * qty);
        const costPerSqft = (pricePer === 'sqf') ? rate : (oneSqft > 0 ? rate / oneSqft : 0);
        stockDisp = `${nativeStock.toLocaleString('en-IN', { maximumFractionDigits: 2 })} sq.ft`;
        perUnitDisp = `₹${costPerSqft.toFixed(2)}/sf`;
        if (qty > 1) {
            unitBaseDisp = `1 Roll: ₹${(baseAmt / qty).toFixed(2)}`;
        } else if (pricePer === 'sqf') {
            unitBaseDisp = `1 Roll: ₹${baseAmt.toFixed(2)}`;
        }
        if (!spec && oneSqft > 0) {
            spec = (rwU === 'sqf') ? `${rw} Sq.Ft Roll` : `${rw} ${rwU} x ${rl} ${rlU}`;
        }
        Object.assign(extra, {
            unit: 'Sq.ft.',
            roll_width_ft: rw,
            roll_width_unit: rwU,
            roll_length_m: rl,
            roll_length_unit: rlU,
            roll_gap_inches: gap,
        });
    } else if (stype === 'Sheet') {
        const shw = parseFloat(tr.querySelector('.p-shw')?.value || 0);
        const shl = parseFloat(tr.querySelector('.p-shl')?.value || 0);
        const shu = tr.querySelector('.p-shu')?.value || 'ft';
        const thk = parseFloat(tr.querySelector('.p-thick')?.value || 0);
        pricePer = tr.querySelector('.p-pper')?.value || 'sheet';

        let oneSqft = 0;
        if (shu === 'sqf') {
            oneSqft = shw > 0 ? shw : 0;
        } else if (shw > 0 && shl > 0) {
            oneSqft = _toFt(shw, shu) * _toFt(shl, shu);
        }
        totalSqft = oneSqft * qty;
        nativeStock = qty; // Sheet balance is stored in sheets, metrics convert to sqft
        baseAmt = (pricePer === 'sqf') ? (rate * totalSqft) : (rate * qty);
        const costPerSqft = (pricePer === 'sqf') ? rate : (oneSqft > 0 ? rate / oneSqft : 0);
        stockDisp = `${totalSqft.toLocaleString('en-IN', { maximumFractionDigits: 2 })} sq.ft`;
        perUnitDisp = `₹${costPerSqft.toFixed(2)}/sf`;
        if (qty > 1) {
            unitBaseDisp = `1 Sheet: ₹${(baseAmt / qty).toFixed(2)}`;
        } else if (pricePer === 'sqf') {
            unitBaseDisp = `1 Sheet: ₹${baseAmt.toFixed(2)}`;
        }
        if (!spec && oneSqft > 0) {
            spec = (shu === 'sqf') ? `${shw} Sq.Ft Sheet` : `${shw} x ${shl} ${shu}`;
        }
        Object.assign(extra, {
            unit: 'Sheet',
            sheet_width_ft: shw,
            sheet_length_ft: shl,
            sheet_unit: shu,
            thickness_mm: thk,
        });
    } else if (stype === 'Liquid') {
        const pack = parseFloat(tr.querySelector('.p-pack')?.value || 1);
        nativeStock = pack * qty;
        baseAmt = rate * qty;
        pricePer = 'bottle';
        const perLtr = pack > 0 ? (rate / pack) : rate;
        stockDisp = `${nativeStock.toFixed(2)} Ltr`;
        perUnitDisp = `₹${perLtr.toFixed(2)}/Ltr`;
        Object.assign(extra, {
            unit: 'Litre',
            pack_size_ltr: pack,
        });
    } else {
        const u = tr.querySelector('.p-unit')?.value || 'Piece';
        nativeStock = qty;
        baseAmt = rate * qty;
        pricePer = 'piece';
        Object.assign(extra, { unit: u });
    }

    const gstAmt = baseAmt * (gstPct / 100.0);
    const lineTot = baseAmt + gstAmt;
    const isFilled = Boolean(name || sid > 0 || rate > 0);

    return {
        isFilled,
        stockDisp,
        perUnitDisp,
        unitBaseDisp,
        pricePer,
        totalSqft,
        nativeStock,
        baseAmt,
        gstAmt,
        lineTot,
        payload: {
            stock_item_id: sid,
            name,
            stock_type: stype,
            category: cat,
            specification: spec,
            qty,
            unit_price: rate,
            price_per: pricePer,
            gst_rate: gstPct,
            hsn_sac: hsn,
            min_stock: minStk,
            ...extra,
        },
    };
}

function recalcPurAll() {
    const bookId = document.getElementById('pur_book_id')?.value || 'CASH';
    const isGst = (bookId === 'GST');
    const types = ['Roll', 'Sheet', 'Piece', 'Liquid'];
    const tabSums = { Roll: 0, Sheet: 0, Piece: 0, Liquid: 0 };
    const tabCounts = { Roll: 0, Sheet: 0, Piece: 0, Liquid: 0 };
    let subTot = 0;
    let gstTot = 0;
    let totalSqftAdded = 0;
    let totalLtrAdded = 0;
    let totalPcsAdded = 0;

    types.forEach(stype => {
        const tbody = document.getElementById(`purRows_${stype}`);
        if (!tbody) return;
        Array.from(tbody.querySelectorAll('tr.pur-item-row')).forEach(tr => {
            const gstSel = tr.querySelector('.p-gst');
            if (gstSel) {
                gstSel.disabled = !isGst;
                gstSel.classList.toggle('opacity-50', !isGst);
            }
            const info = _readPurRow(tr, bookId);
            const sqEl = tr.querySelector('.p-sqft-disp');
            const psEl = tr.querySelector('.p-persqf-disp');
            const baseInp = tr.querySelector('.p-base-tot');
            const unitTotEl = tr.querySelector('.p-unit-tot-disp');
            const totEl = tr.querySelector('.p-tot-disp');
            if (sqEl) sqEl.textContent = info.stockDisp || '—';
            if (psEl) psEl.textContent = info.perUnitDisp || '';
            if (baseInp && document.activeElement !== baseInp) {
                baseInp.value = info.baseAmt > 0 ? info.baseAmt.toFixed(2) : '0.00';
            }
            if (unitTotEl) unitTotEl.textContent = info.unitBaseDisp || '';
            if (totEl) totEl.textContent = '₹' + info.lineTot.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

            if (info.isFilled) {
                tabCounts[stype] += 1;
                tabSums[stype] += info.lineTot;
                subTot += info.baseAmt;
                gstTot += info.gstAmt;
                if (stype === 'Roll') totalSqftAdded += info.nativeStock;
                else if (stype === 'Sheet') {
                    const shw = info.payload.sheet_width_ft || 0;
                    const shl = info.payload.sheet_length_ft || 0;
                    const shu = info.payload.sheet_unit || 'ft';
                    const oneSf = shu === 'sqf' ? shw : _toFt(shw, shu) * _toFt(shl, shu);
                    totalSqftAdded += oneSf * (info.payload.qty || 0);
                } else if (stype === 'Liquid') totalLtrAdded += info.nativeStock;
                else totalPcsAdded += info.nativeStock;
            }
        });
        const cntEl = document.getElementById(`purTabCount_${stype}`);
        if (cntEl) cntEl.textContent = String(tabCounts[stype]);
        const sumEl = document.getElementById(`purSum_${stype}`);
        if (sumEl) sumEl.textContent = '₹' + tabSums[stype].toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    });

    const stkSummaryParts = [];
    if (totalSqftAdded > 0) stkSummaryParts.push(`${totalSqftAdded.toLocaleString('en-IN', { maximumFractionDigits: 2 })} sq.ft`);
    if (totalLtrAdded > 0) stkSummaryParts.push(`${totalLtrAdded.toFixed(2)} Ltr`);
    if (totalPcsAdded > 0) stkSummaryParts.push(`${totalPcsAdded.toFixed(0)} Pcs`);
    const purStkEl = document.getElementById('purSum_Stock');
    if (purStkEl) purStkEl.textContent = stkSummaryParts.length ? stkSummaryParts.join(' + ') : '0 units';

    const otherC = parseFloat(document.getElementById('p_other_charges')?.value || 0);
    const discIn = parseFloat(document.getElementById('p_discount')?.value || 0);
    const taxable = Math.max(0, subTot - discIn);
    const gstAmt = isGst ? gstTot : 0;
    const gstKind = document.getElementById('p_gst_kind')?.value || 'CGST-SGST';

    const rawGrand = taxable + gstAmt + otherC;
    const autoRoundEl = document.getElementById('p_auto_round');
    const roundInp = document.getElementById('p_round_off');
    let ro = parseFloat(roundInp?.value || 0);
    if (autoRoundEl && autoRoundEl.checked) {
        ro = Math.round(rawGrand) - rawGrand;
        if (roundInp) roundInp.value = ro.toFixed(2);
    }
    const grand = Math.max(0, rawGrand + ro);
    const paidNow = parseFloat(document.getElementById('p_paid_now')?.value || 0);
    const due = Math.max(0, grand - paidNow);

    const setTxt = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
    setTxt('p_disp_subtotal', subTot.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
    setTxt('p_disp_taxable', taxable.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
    setTxt('p_disp_gst', gstAmt.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
    setTxt('p_bill_grand_disp', grand.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
    setTxt('p_disp_due', '₹' + due.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

    const taxHdr = document.getElementById('p_tax_header_info');
    if (taxHdr) {
        if (!isGst) {
            taxHdr.textContent = 'Non-GST / 0% Tax';
        } else if (gstKind === 'IGST') {
            taxHdr.textContent = `IGST: ₹${gstAmt.toFixed(2)}`;
        } else {
            const half = gstAmt / 2.0;
            taxHdr.textContent = `CGST: ₹${half.toFixed(2)} + SGST: ₹${half.toFixed(2)}`;
        }
    }
    const gstBadge = document.getElementById('p_disp_gst_badge');
    if (gstBadge) gstBadge.textContent = isGst ? 'Row-wise GST' : '0% (Cash Book)';
}

function setPurFullPaid() {
    const gTxt = (document.getElementById('p_bill_grand_disp')?.textContent || '0').replace(/,/g, '');
    const gVal = parseFloat(gTxt || '0');
    const paidInp = document.getElementById('p_paid_now');
    if (paidInp) {
        paidInp.value = gVal.toFixed(2);
        recalcPurAll();
    }
}

function clearPurForm() {
    ['Roll', 'Sheet', 'Piece', 'Liquid'].forEach(t => {
        const tb = document.getElementById(`purRows_${t}`);
        if (tb) tb.innerHTML = '';
    });
    const resetVal = (id, v) => { const e = document.getElementById(id); if (e) e.value = v; };
    resetVal('p_other_charges', '0');
    resetVal('p_discount', '0');
    resetVal('p_round_off', '0');
    resetVal('p_paid_now', '0');
    addPurRow(purActiveTab);
    recalcPurAll();
}

function collectPurchaseItems() {
    const bookId = document.getElementById('pur_book_id')?.value || 'CASH';
    const items = [];
    ['Roll', 'Sheet', 'Piece', 'Liquid'].forEach(stype => {
        const tbody = document.getElementById(`purRows_${stype}`);
        if (!tbody) return;
        Array.from(tbody.querySelectorAll('tr.pur-item-row')).forEach(tr => {
            const info = _readPurRow(tr, bookId);
            if (info.isFilled) items.push(info.payload);
        });
    });
    return items;
}

document.getElementById('unifiedPurchaseForm')?.addEventListener('submit', function (e) {
    if (!document.getElementById('pur_sup_id')?.value) {
        e.preventDefault();
        alert('Please select a Supplier first.');
        return;
    }
    const items = collectPurchaseItems();
    if (!items.length) {
        e.preventDefault();
        alert('Please enter at least one item name in Roll / Sheet / Piece / Ink.');
        return;
    }
    const missingName = items.find(it => !it.name && !it.stock_item_id);
    if (missingName) {
        e.preventDefault();
        alert('Please enter an Item Name for every filled row.');
        return;
    }
    document.getElementById('purchase_items_json').value = JSON.stringify(items);
});

document.addEventListener('DOMContentLoaded', () => {
    switchPurTab('Roll');
    onSupplierChange();
    recalcPurAll();
});
