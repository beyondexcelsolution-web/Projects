// =============================================================================
// AMPACK RIGID PRO — Frontend Controller (Dashboard, Simulator, Masters, Charts)
// =============================================================================

let allProducts = [];
let allDanas = [];
let allPackagings = [];
let allMachines = [];
let allSavedCostings = [];

let activeProductId = null;
let currentMetrics = null;
let activeSavedCostingId = null;
let activeSavedMeta = null;
let viewMode = 'single'; // 'single' (1 Machine) | 'plant' (Full Plant N Machines)

let shareDonutChart = null;
let expenseBarChart = null;

// -----------------------------------------------------------------------------
// Formatting & Utilities
// -----------------------------------------------------------------------------

function fmtINR(val, decimals = 2) {
    const n = Number(val || 0);
    const sign = n < 0 ? '-' : '';
    const abs = Math.abs(n);
    return sign + '₹' + abs.toLocaleString('en-IN', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
    });
}

function fmtNum(val, decimals = 0) {
    const n = Number(val || 0);
    return n.toLocaleString('en-IN', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
    });
}

function fmtLakh(val) {
    const n = Number(val || 0);
    if (Math.abs(n) >= 10000000) return '₹' + (n / 10000000).toFixed(2) + ' Cr';
    if (Math.abs(n) >= 100000) return '₹' + (n / 100000).toFixed(2) + ' L';
    return fmtINR(n, 0);
}

function escHtml(str) {
    return String(str ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function showToast(message, type = 'success') {
    const container = document.getElementById('toastContainer');
    const colors = {
        success: 'bg-emerald-700 text-white',
        info: 'bg-blue-800 text-white',
        error: 'bg-rose-700 text-white',
    };
    const el = document.createElement('div');
    el.className = `pointer-events-auto px-4 py-2.5 rounded-xl shadow-lg text-xs font-bold flex items-center space-x-2 transition transform ${colors[type] || colors.info}`;
    el.innerHTML = `<i class="fa-solid ${type === 'error' ? 'fa-circle-exclamation' : 'fa-circle-check'}"></i><span>${escHtml(message)}</span>`;
    container.appendChild(el);
    setTimeout(() => {
        el.style.opacity = '0';
        setTimeout(() => el.remove(), 300);
    }, 3000);
}

function openModal(id) {
    document.getElementById(id).classList.remove('hidden');
}

function closeModal(id) {
    document.getElementById(id).classList.add('hidden');
}

// -----------------------------------------------------------------------------
// Navigation Tabs
// -----------------------------------------------------------------------------

function switchTab(tabId) {
    document.querySelectorAll('.tab-content').forEach(el => el.classList.add('hidden'));
    document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
    const target = document.getElementById(tabId);
    const btn = document.getElementById('tabBtn-' + tabId);
    if (target) target.classList.remove('hidden');
    if (btn) btn.classList.add('active');

    if (tabId === 'priceListTab') loadPriceList();
    if (tabId === 'savedCostingsTab') loadSavedCostings();
    if (tabId === 'productMasterTab') renderProductMasterTable();
    if (tabId === 'danaMasterTab') renderDanaMasterTable();
    if (tabId === 'packagingMasterTab') renderPackagingMasterTable();
    if (tabId === 'machineMasterTab') renderMachineMasterTable();
    if (tabId === 'updatesTab') {
        checkAppUpdates(false);
        loadLicenseStatus();
    }
}

// -----------------------------------------------------------------------------
// Initial Boot & Master Loading
// -----------------------------------------------------------------------------

async function bootstrapApp() {
    await Promise.all([
        fetchDanas(),
        fetchPackagings(),
        fetchMachines(),
        fetchProducts(),
        loadSavedCostings(),
    ]);

    if (allProducts.length > 0) {
        activeProductId = allProducts[0].id;
        syncProductSelector();
        await loadProductDashboard(activeProductId);
    } else {
        showEmptyDashboard();
    }
}

async function fetchDanas() {
    const res = await fetch('/api/danas');
    allDanas = await res.json();
    renderDanaMasterTable();
}

async function fetchPackagings() {
    const res = await fetch('/api/packagings');
    allPackagings = await res.json();
    renderPackagingMasterTable();
}

async function fetchMachines() {
    const res = await fetch('/api/machines');
    allMachines = await res.json();
    renderMachineMasterTable();
}

async function fetchProducts() {
    const res = await fetch('/api/products');
    allProducts = await res.json();
    syncProductSelector();
    renderProductMasterTable();
}

function syncProductSelector() {
    const sel = document.getElementById('productSelector');
    if (!sel) return;
    sel.innerHTML = allProducts.map(p =>
        `<option value="${p.id}" ${p.id === activeProductId ? 'selected' : ''}>${escHtml(p.name)} (${escHtml(p.color)} • ${p.piece_weight_gm}g)</option>`
    ).join('');
}

function showEmptyDashboard() {
    document.getElementById('dashboardEmptyNotice').classList.remove('hidden');
    document.getElementById('dashboardMetricsSection').classList.add('hidden');
}

// -----------------------------------------------------------------------------
// Dashboard Loading & View Mode
// -----------------------------------------------------------------------------

async function onProductSelectorChange(pid) {
    exitSavedCostingMode(false);
    activeProductId = Number(pid);
    await loadProductDashboard(activeProductId);
}

async function loadProductDashboard(pid, sellingPrice = null) {
    let url = `/api/product/${pid}`;
    if (sellingPrice !== null && !isNaN(sellingPrice) && sellingPrice > 0) {
        url += `?selling_price=${encodeURIComponent(sellingPrice)}`;
    }
    const res = await fetch(url);
    if (!res.ok) {
        showEmptyDashboard();
        return;
    }
    currentMetrics = await res.json();
    activeProductId = currentMetrics.id;
    document.getElementById('dashboardEmptyNotice').classList.add('hidden');
    document.getElementById('dashboardMetricsSection').classList.remove('hidden');
    renderDashboard(currentMetrics);
}

function setViewMode(mode) {
    viewMode = mode;
    const singleBtn = document.getElementById('viewModeSingleBtn');
    const plantBtn = document.getElementById('viewModePlantBtn');
    if (mode === 'single') {
        singleBtn.className = 'px-3 py-1.5 rounded-lg bg-white text-blue-950 font-black shadow-xs transition cursor-pointer';
        plantBtn.className = 'px-3 py-1.5 rounded-lg text-blue-100 hover:text-white transition cursor-pointer';
    } else {
        plantBtn.className = 'px-3 py-1.5 rounded-lg bg-emerald-400 text-slate-950 font-black shadow-xs transition cursor-pointer';
        singleBtn.className = 'px-3 py-1.5 rounded-lg text-blue-100 hover:text-white transition cursor-pointer';
    }
    if (currentMetrics) renderDashboard(currentMetrics);
}

// -----------------------------------------------------------------------------
// Render Dashboard (KPIs, Charts, Simulator, Specs, Profit Matrix)
// -----------------------------------------------------------------------------

function renderDashboard(m) {
    const mult = viewMode === 'plant' ? m.no_of_machines : 1;
    const scopeShort = viewMode === 'plant' ? `Plant ${m.no_of_machines}M` : '1M';
    const scopeLong = viewMode === 'plant' ? `Full Plant (${m.no_of_machines} Machines)` : '1 Machine';

    // Top controller bar
    document.getElementById('dashTopDanaBlend').textContent =
        `${fmtINR(m.blended_dana_rate_kg)}/kg (${m.virgin_mix_pct}% V + ${m.semi_mix_pct}% S)`;
    document.getElementById('plantMachineCountLabel').textContent = m.no_of_machines;

    // Export links
    const spQuery = `?selling_price=${encodeURIComponent(m.selling_price_exact)}`;
    if (activeSavedCostingId) {
        document.getElementById('excelExportBtn').href = `/export/saved-costing/${activeSavedCostingId}/excel`;
        document.getElementById('pdfExportBtn').href = `/export/saved-costing/${activeSavedCostingId}/pdf`;
    } else {
        document.getElementById('excelExportBtn').href = `/export/costing/${m.id}/excel${spQuery}`;
        document.getElementById('pdfExportBtn').href = `/export/costing/${m.id}/pdf${spQuery}`;
    }

    // KPI 1: Product
    document.getElementById('kpiColorBadge').textContent = m.color;
    document.getElementById('kpiProductName').textContent = m.name;
    document.getElementById('kpiPieceWeight').textContent = `${m.piece_weight_gm} gm`;
    document.getElementById('kpiCavity').textContent = `${m.mould_cavity} (${m.strokes_per_min} spm)`;
    document.getElementById('kpiPackingSummary').textContent = `${m.pcs_per_packet} pcs × ${m.packets_per_bag} pkts = ${fmtNum(m.pcs_per_bag)}/bori`;

    // KPI 2: Cost To Us
    document.getElementById('kpiGstLabel').textContent = `Incl. ${m.gst_pct}% GST`;
    document.getElementById('kpiCostToUs').textContent = fmtINR(m.per_packet_cost_to_us, 2);
    document.getElementById('kpiBaseCost').textContent = fmtINR(m.per_packet_base_cost, 2);
    document.getElementById('kpiGstAmt').textContent = fmtINR(m.per_packet_gst, 2);
    document.getElementById('kpiBoriCost').textContent = fmtINR(m.per_bori_cost_to_us, 2);

    // KPI 3: Selling Price
    document.getElementById('kpiSellingPrice').textContent = fmtINR(m.selling_price, 2);
    document.getElementById('kpiMarginPkt').textContent = `${fmtINR(m.per_packet_profit, 2)}/pkt`;
    document.getElementById('kpiMarginPct').textContent = `${m.profit_share_pct}%`;
    document.getElementById('kpiBoriSalePrice').textContent = fmtINR(m.per_bori_selling_price, 2);

    // KPI 4: Monthly Profit
    const dispMonthlyProfit = m.monthly_profit * mult;
    const dispAnnualProfit = m.annual_profit * mult;
    const dispPouches = m.monthly_pouches * mult;
    const dispBags = m.monthly_bags * mult;
    document.getElementById('kpiProfitScopeLabel').textContent = `Monthly Profit (${scopeShort})`;
    document.getElementById('kpiMonthlyProfit').textContent = fmtINR(dispMonthlyProfit, 0);
    document.getElementById('kpiAnnualProfit').textContent = fmtLakh(dispAnnualProfit) + '/yr';
    document.getElementById('kpiVolumeSummary').textContent = `${fmtNum(dispPouches)} pkts • ${fmtNum(dispBags, 0)} bags`;

    // KPI 5: Investment & ROI
    const dispInvestment = m.total_investment * mult;
    document.getElementById('kpiInvScopeLabel').textContent = `Investment & ROI (${scopeShort})`;
    document.getElementById('kpiTotalInvestment').textContent = fmtLakh(dispInvestment);
    document.getElementById('kpiMonthlyRoi').textContent = `${m.monthly_roi_pct}%/mo`;
    document.getElementById('kpiAnnualRoi').textContent = `${m.annual_roi_pct}%/yr`;
    document.getElementById('kpiPayback').textContent = m.payback_months > 0 ? `${m.payback_months} months` : 'N/A';

    // Selling Price Share Bars & Donut
    document.getElementById('shareSellingPrice').textContent = fmtINR(m.selling_price, 2);
    document.getElementById('chartCenterPrice').textContent = fmtINR(m.selling_price, 2);
    document.getElementById('gstSharePctLabel').textContent = m.gst_pct;

    const clamp = v => Math.max(0, Math.min(100, Number(v || 0)));
    document.getElementById('rawPctText').textContent = `${m.raw_material_pct}%`;
    document.getElementById('rawBar').style.width = `${clamp(m.raw_material_pct)}%`;
    document.getElementById('rawRsText').textContent = `${fmtINR(m.per_packet_raw_material, 2)} / pkt`;

    document.getElementById('mfgPctText').textContent = `${m.mfg_expense_pct}%`;
    document.getElementById('mfgBar').style.width = `${clamp(m.mfg_expense_pct)}%`;
    document.getElementById('mfgRsText').textContent = `${fmtINR(m.per_packet_mfg_expense, 2)} / pkt`;

    document.getElementById('gstPctText').textContent = `${m.gst_share_pct}%`;
    document.getElementById('gstBar').style.width = `${clamp(m.gst_share_pct)}%`;
    document.getElementById('gstRsText').textContent = `${fmtINR(m.per_packet_gst, 2)} / pkt`;

    document.getElementById('profitPctText').textContent = `${m.profit_share_pct}%`;
    document.getElementById('profitBar').style.width = `${clamp(m.profit_share_pct)}%`;
    document.getElementById('profitRsText').textContent = `${fmtINR(m.per_packet_profit, 2)} / pkt`;

    renderShareDonutChart(m);
    renderExpenseBarChart(m, mult, scopeLong);

    // Simulator sync
    const simPriceEl = document.getElementById('simPriceInput');
    if (document.activeElement !== simPriceEl) {
        simPriceEl.value = m.selling_price.toFixed(2);
    }
    const simProfEl = document.getElementById('simTargetProfitInput');
    if (document.activeElement !== simProfEl) {
        simProfEl.value = Math.round(m.monthly_profit);
    }

    const slider = document.getElementById('simPriceSlider');
    const minSlider = Math.floor(m.per_packet_cost_to_us * 10) / 10;
    const maxSlider = Math.ceil((m.per_packet_cost_to_us + (300000 / Math.max(1, m.monthly_pouches))) * 10) / 10;
    slider.min = minSlider.toFixed(2);
    slider.max = maxSlider.toFixed(2);
    slider.value = Math.min(maxSlider, Math.max(minSlider, m.selling_price)).toFixed(2);
    document.getElementById('sliderMinLabel').textContent = fmtINR(minSlider, 2);
    document.getElementById('sliderMaxLabel').textContent = fmtINR(maxSlider, 2);

    document.getElementById('simProfitHeading').textContent = `Projected Monthly Profit (${scopeLong})`;
    document.getElementById('simMonthlyProfit').textContent = fmtINR(dispMonthlyProfit, 0);
    document.getElementById('simAnnualProfit').textContent = fmtLakh(dispAnnualProfit);
    document.getElementById('simPerPktProfit').textContent = fmtINR(m.per_packet_profit, 2);
    document.getElementById('simMonthlyRoi').textContent = `${m.monthly_roi_pct}%`;
    document.getElementById('simAnnualRoi').textContent = `${m.annual_roi_pct}%`;
    document.getElementById('simBoriSale').textContent = fmtINR(m.per_bori_selling_price, 2);
    document.getElementById('simPayback').textContent = m.payback_months > 0 ? `${m.payback_months} months` : 'Loss';

    // Quick Profit Target Pills
    const pillsDiv = document.getElementById('quickProfitPills');
    pillsDiv.innerHTML = m.profit_tiers.map(t => {
        const isActive = Math.abs(m.selling_price - t.sale_price_packet) < 0.03;
        return `<button type="button" onclick="applyProfitTier(${t.sale_price_packet_exact})"
            class="px-2.5 py-1 rounded-lg text-xs font-bold border transition cursor-pointer ${
                isActive
                ? 'bg-blue-700 text-white border-blue-700 shadow-xs'
                : 'bg-white hover:bg-blue-50 text-slate-800 border-slate-300'
            }">
            ₹${t.target_profit / 1000}k → <b>${fmtINR(t.sale_price_packet, 2)}</b>
        </button>`;
    }).join('');

    // 3-Column Spec Cards
    renderSpecCards(m, mult, scopeLong);

    // Profit Matrix Table
    document.getElementById('matrixMinInput').value = m.profit_min;
    document.getElementById('matrixMaxInput').value = m.profit_max;
    document.getElementById('matrixStepInput').value = m.profit_step;
    document.getElementById('matPlantMachines').textContent = m.no_of_machines;
    renderProfitMatrix(m);
}

function renderShareDonutChart(m) {
    const ctx = document.getElementById('shareDonutChart').getContext('2d');
    const dataVals = [
        Math.max(0, m.per_packet_raw_material),
        Math.max(0, m.per_packet_mfg_expense),
        Math.max(0, m.per_packet_gst),
        Math.max(0, m.per_packet_profit),
    ];

    if (shareDonutChart) {
        shareDonutChart.data.datasets[0].data = dataVals;
        shareDonutChart.update();
        return;
    }

    shareDonutChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['Plastic Dana', 'Mfg Overheads', 'GST', 'Net Profit'],
            datasets: [{
                data: dataVals,
                backgroundColor: ['#2563eb', '#f59e0b', '#9333ea', '#10b981'],
                borderWidth: 2,
                borderColor: '#ffffff',
                hoverOffset: 6,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            cutout: '66%',
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (c) => ` ${c.label}: ₹${Number(c.raw).toFixed(2)} / pkt`,
                    },
                },
            },
        },
    });
}

function renderExpenseBarChart(m, mult, scopeLong) {
    document.getElementById('expenseChartScopeText').textContent = scopeLong;
    document.getElementById('mfgPerKgBadge').textContent = `${fmtINR(m.mfg_expenses_per_kg, 2)} / kg`;
    document.getElementById('totalMfgExpensesHighlight').textContent = fmtINR(m.total_mfg_expenses_month * mult, 0);

    const sorted = [...m.expense_breakdown].sort((a, b) => b.amount - a.amount);
    const labels = sorted.map(e => e.label.replace(/\s*\(.*?\)/g, ''));
    const values = sorted.map(e => Math.round(e.amount * mult));
    const palette = ['#2563eb', '#4f46e5', '#7c3aed', '#f59e0b', '#ea580c', '#0d9488', '#0284c7', '#64748b', '#94a3b8', '#475569'];

    const ctx = document.getElementById('expenseBarChart').getContext('2d');
    if (expenseBarChart) {
        expenseBarChart.data.labels = labels;
        expenseBarChart.data.datasets[0].data = values;
        expenseBarChart.update();
        return;
    }

    expenseBarChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'Monthly Cost (₹)',
                data: values,
                backgroundColor: palette,
                borderRadius: 6,
            }],
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (c) => ` ${fmtINR(c.raw, 0)} / month`,
                    },
                },
            },
            scales: {
                x: {
                    ticks: {
                        font: { size: 10, weight: 'bold' },
                        callback: (v) => v >= 100000 ? `₹${(v / 100000).toFixed(1)}L` : `₹${(v / 1000).toFixed(0)}k`,
                    },
                    grid: { color: '#f1f5f9' },
                },
                y: {
                    ticks: { font: { size: 10, weight: 'bold' }, color: '#334155' },
                    grid: { display: false },
                },
            },
        },
    });
}

function renderSpecCards(m, mult, scopeLong) {
    // Card 1: Dana Recipe
    document.getElementById('specDanaCard').innerHTML = `
        <div class="p-2.5 bg-slate-50 rounded-xl border border-slate-200 space-y-1.5">
            <div class="flex justify-between"><span>Virgin (${escHtml(m.virgin_dana_name)}):</span><b>${m.virgin_qty_kg} kg × ${fmtINR(m.virgin_rate_kg)} = ${fmtINR(m.virgin_amount, 0)}</b></div>
            <div class="flex justify-between"><span>Semi (${escHtml(m.semi_dana_name)}):</span><b>${m.semi_qty_kg} kg × ${fmtINR(m.semi_rate_kg)} = ${fmtINR(m.semi_amount, 0)}</b></div>
            <div class="pt-1.5 border-t border-slate-200 flex justify-between text-blue-900">
                <span class="font-bold">Batch Total (${m.total_batch_kg} kg):</span>
                <b class="font-black">${fmtINR(m.total_batch_amount, 0)} → ${fmtINR(m.blended_dana_rate_kg)}/kg</b>
            </div>
        </div>
        <div class="p-2.5 bg-blue-50/50 rounded-xl border border-blue-200 space-y-1">
            <div class="text-[10px] font-black uppercase text-blue-800">Plastic Requirement (${scopeLong})</div>
            <div class="flex justify-between"><span>Daily Dana Required:</span><b>${fmtNum(m.daily_dana_kg * mult, 2)} kg/day</b></div>
            <div class="flex justify-between"><span>Monthly Dana (${m.working_days_month} days):</span><b>${fmtNum(m.monthly_dana_kg * mult, 2)} kg/mo</b></div>
            <div class="flex justify-between"><span>Wastage Buffer:</span><b>${m.wastage_pct}%</b></div>
            <div class="pt-1 border-t border-blue-200 flex justify-between text-sm text-blue-900">
                <span class="font-bold">Monthly Raw Material Cost:</span>
                <b class="font-black">${fmtINR(m.monthly_raw_material_cost * mult, 0)}</b>
            </div>
        </div>
    `;

    // Card 2: Production & Packing
    document.getElementById('specProductionCard').innerHTML = `
        <div class="p-2.5 bg-slate-50 rounded-xl border border-slate-200 space-y-1">
            <div class="flex justify-between"><span>Mould Cavity &amp; Speed:</span><b>${m.mould_cavity} Cav • ${m.strokes_per_min} str/min (${m.cycle_time_sec}s)</b></div>
            <div class="flex justify-between"><span>Shift Schedule:</span><b>${m.shift_hours} hrs × ${m.shifts_per_day} shifts = ${m.hours_per_day} hrs/day</b></div>
            <div class="flex justify-between"><span>Strokes / Shift:</span><b>${fmtNum(m.strokes_per_shift, 0)} strokes</b></div>
            <div class="flex justify-between"><span>Daily Output (${scopeLong}):</span><b>${fmtNum(m.total_pcs_per_day * mult)} pcs/day</b></div>
            <div class="flex justify-between"><span>Monthly Output:</span><b>${fmtNum(m.total_pcs_per_month * mult)} pcs/mo</b></div>
        </div>
        <div class="p-2.5 bg-purple-50/50 rounded-xl border border-purple-200 space-y-1">
            <div class="text-[10px] font-black uppercase text-purple-800">Packing &amp; Pouch Calculation</div>
            <div class="flex justify-between"><span>Pcs/Pkt × Pkts/Bori:</span><b>${m.pcs_per_packet} × ${m.packets_per_bag} = ${fmtNum(m.pcs_per_bag)} pcs/bori</b></div>
            <div class="flex justify-between"><span>Bori Net Weight:</span><b>${m.bori_weight_kg} kg / bori</b></div>
            <div class="flex justify-between"><span>Daily / Monthly Bags:</span><b>${fmtNum(m.daily_bags * mult, 1)}/day • ${fmtNum(m.monthly_bags * mult, 0)}/mo</b></div>
            <div class="flex justify-between"><span>Monthly Pouches (${escHtml(m.pouch_size)}):</span><b>${fmtNum(m.monthly_pouches * mult)} pouches</b></div>
            <div class="pt-1 border-t border-purple-200 flex justify-between text-purple-950">
                <span>Pouch Weight (${m.pouch_weight_gm}g @ ₹${m.pouch_rate_kg}/kg):</span>
                <b class="font-black">${fmtNum(m.monthly_pouch_kg * mult, 2)} kg = ${fmtINR(m.monthly_pouch_cost * mult, 0)}</b>
            </div>
        </div>
    `;

    // Card 3: Expenses & Capital
    const expRows = m.expense_breakdown.map(e => `
        <div class="flex justify-between py-0.5 border-b border-slate-100">
            <span class="text-slate-600">${escHtml(e.label)}</span>
            <b class="text-slate-900">${fmtINR(e.amount * mult, 0)}</b>
        </div>
    `).join('');

    document.getElementById('specExpenseCard').innerHTML = `
        <div class="max-h-44 overflow-y-auto pr-1">${expRows}</div>
        <div class="p-2.5 bg-amber-50 rounded-xl border border-amber-200 space-y-1 mt-1">
            <div class="flex justify-between font-bold text-amber-950"><span>Total Mfg Overheads:</span><b>${fmtINR(m.total_mfg_expenses_month * mult, 0)}</b></div>
            <div class="flex justify-between font-black text-slate-950 text-sm pt-1 border-t border-amber-300">
                <span>GRAND TOTAL COST:</span>
                <span>${fmtINR(m.grand_total_cost * mult, 0)}</span>
            </div>
        </div>
        <div class="p-2 bg-indigo-50/70 rounded-xl border border-indigo-200 flex justify-between items-center text-[11px] font-bold text-indigo-950">
            <span>Capital: Machine ${fmtLakh(m.machine_investment * mult)} + RM ${fmtLakh(m.monthly_raw_material_cost * mult)}</span>
            <span class="font-black text-indigo-800">${fmtLakh(m.total_investment * mult)}</span>
        </div>
    `;
}

function renderProfitMatrix(m) {
    const tbody = document.getElementById('profitMatrixTableBody');
    tbody.innerHTML = m.profit_tiers.map(t => {
        const isSelected = Math.abs(m.selling_price - t.sale_price_packet) < 0.03;
        return `
            <tr class="${isSelected ? 'bg-blue-100/80 font-bold' : 'hover:bg-blue-50/50'} transition cursor-pointer" onclick="applyProfitTier(${t.sale_price_packet_exact})">
                <td class="py-2 px-3 font-black text-slate-900">${fmtINR(t.target_profit, 0)}</td>
                <td class="py-2 px-3 text-right font-bold text-emerald-800">${fmtINR(t.plant_profit, 0)}</td>
                <td class="py-2 px-3 text-right font-bold text-slate-800">+${fmtINR(t.per_packet_profit, 2)}</td>
                <td class="py-2 px-3 text-center font-black text-blue-800 text-sm">${fmtINR(t.sale_price_packet, 2)}</td>
                <td class="py-2 px-3 text-right font-bold text-slate-900">${fmtINR(t.sale_price_bori, 2)}</td>
                <td class="py-2 px-3 text-center font-bold text-slate-700">${t.net_margin_pct.toFixed(2)}%</td>
                <td class="py-2 px-3 text-center font-extrabold text-emerald-700">${t.monthly_roi_pct.toFixed(2)}%</td>
                <td class="py-2 px-3 text-center font-black text-indigo-800">${t.annual_roi_pct.toFixed(1)}%</td>
                <td class="py-2 px-3 text-center font-bold text-slate-600">${t.payback_months} mo</td>
                <td class="py-2 px-3 text-center">
                    <button type="button" onclick="event.stopPropagation(); applyProfitTier(${t.sale_price_packet_exact})"
                        class="px-2.5 py-1 rounded-lg text-[11px] font-black cursor-pointer ${isSelected ? 'bg-emerald-600 text-white' : 'bg-blue-600 hover:bg-blue-700 text-white'}">
                        ${isSelected ? 'Active' : 'Apply'}
                    </button>
                </td>
            </tr>
        `;
    }).join('');
}

// -----------------------------------------------------------------------------
// Live Simulator (Zero-Lag Local Recalculation)
// -----------------------------------------------------------------------------

function recalculateLocalSellingPrice(newPrice) {
    if (!currentMetrics) return;
    const sp = Math.max(0.01, Number(newPrice || 0));
    const m = currentMetrics;
    const perPktProfit = sp - m.per_packet_cost_to_us;
    const monthlyProfit = perPktProfit * m.monthly_pouches;
    const annualProfit = monthlyProfit * 12;
    const monthlyRoi = m.total_investment > 0 ? (monthlyProfit / m.total_investment) * 100 : 0;

    m.selling_price = Number(sp.toFixed(2));
    m.selling_price_exact = Number(sp.toFixed(4));
    m.per_packet_profit = Number(perPktProfit.toFixed(4));
    m.per_bori_selling_price = Number((sp * m.packets_per_bag).toFixed(2));
    m.per_bori_profit = Number((perPktProfit * m.packets_per_bag).toFixed(2));
    m.monthly_profit = Number(monthlyProfit.toFixed(2));
    m.annual_profit = Number(annualProfit.toFixed(2));
    m.monthly_roi_pct = Number(monthlyRoi.toFixed(2));
    m.annual_roi_pct = Number((monthlyRoi * 12).toFixed(1));
    m.payback_months = monthlyProfit > 0 ? Number((m.total_investment / monthlyProfit).toFixed(1)) : 0;

    m.raw_material_pct = Number(((m.per_packet_raw_material / sp) * 100).toFixed(1));
    m.mfg_expense_pct = Number(((m.per_packet_mfg_expense / sp) * 100).toFixed(1));
    m.gst_share_pct = Number(((m.per_packet_gst / sp) * 100).toFixed(1));
    m.profit_share_pct = Number(((perPktProfit / sp) * 100).toFixed(1));

    m.plant.monthly_profit = Number((monthlyProfit * m.no_of_machines).toFixed(2));
    m.plant.annual_profit = Number((annualProfit * m.no_of_machines).toFixed(2));

    renderDashboard(m);
}

function onSimPriceInput(val) {
    const num = parseFloat(val);
    if (!isNaN(num) && num > 0) {
        recalculateLocalSellingPrice(num);
    }
}

function onSimTargetProfitInput(val) {
    if (!currentMetrics) return;
    const target = parseFloat(val);
    if (isNaN(target)) return;
    const reqPrice = currentMetrics.per_packet_cost_to_us + (target / Math.max(1, currentMetrics.monthly_pouches));
    if (reqPrice > 0) {
        recalculateLocalSellingPrice(reqPrice);
    }
}

function applyProfitTier(exactPrice) {
    recalculateLocalSellingPrice(exactPrice);
}

async function saveCurrentSellingPriceToProduct() {
    if (!currentMetrics || !activeProductId) return;
    const res = await fetch(`/api/product/${activeProductId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ selected_selling_price: currentMetrics.selling_price_exact }),
    });
    if (res.ok) {
        await fetchProducts();
        showToast(`Default selling price set to ${fmtINR(currentMetrics.selling_price, 2)}/packet`);
    }
}

async function applyMatrixRange() {
    if (!activeProductId) return;
    const pMin = Number(document.getElementById('matrixMinInput').value || 50000);
    const pMax = Number(document.getElementById('matrixMaxInput').value || 200000);
    const pStep = Number(document.getElementById('matrixStepInput').value || 25000);
    const res = await fetch(`/api/product/${activeProductId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profit_min: pMin, profit_max: pMax, profit_step: pStep }),
    });
    if (res.ok) {
        currentMetrics = await res.json();
        renderDashboard(currentMetrics);
        showToast('Profit matrix range updated!');
    }
}

// -----------------------------------------------------------------------------
// SAVED COSTINGS REGISTER
// -----------------------------------------------------------------------------

async function loadSavedCostings() {
    const res = await fetch('/api/saved-costings');
    allSavedCostings = await res.json();
    document.getElementById('savedCostingsCountBadge').textContent = allSavedCostings.length;
    renderSavedCostingsTable();
}

function renderSavedCostingsTable() {
    const tbody = document.getElementById('savedCostingsTableBody');
    if (!allSavedCostings.length) {
        tbody.innerHTML = `<tr><td colspan="11" class="py-10 text-center text-slate-400 font-bold">No saved costings yet. Go to Costing Dashboard and click "Save Costing".</td></tr>`;
        return;
    }
    tbody.innerHTML = allSavedCostings.map(sc => `
        <tr class="hover:bg-teal-50/40 transition">
            <td class="py-3 px-3 text-center"><input type="checkbox" class="chk-saved_costing rounded w-4 h-4 cursor-pointer" value="${sc.id}" onchange="updateBulkCount('saved_costing')"></td>
            <td class="py-3 px-3 font-bold text-slate-700">${escHtml(sc.saved_date)}</td>
            <td class="py-3 px-3">
                <button type="button" onclick="openSavedCostingInDashboard(${sc.id})" class="text-left font-black text-teal-800 hover:underline cursor-pointer">
                    ${escHtml(sc.product_name)} <span class="text-slate-500 font-semibold">(${escHtml(sc.color)} • ${sc.piece_weight_gm}g)</span>
                </button>
            </td>
            <td class="py-3 px-3 font-semibold">${fmtINR(sc.blended_dana_rate_kg)}/kg</td>
            <td class="py-3 px-3 font-bold text-blue-800">${fmtINR(sc.per_packet_cost_to_us)}</td>
            <td class="py-3 px-3 font-black text-slate-950">${fmtINR(sc.selling_price)}</td>
            <td class="py-3 px-3 font-bold text-emerald-700">+${fmtINR(sc.per_packet_profit)}</td>
            <td class="py-3 px-3 font-black text-emerald-700">${fmtINR(sc.monthly_profit, 0)}</td>
            <td class="py-3 px-3 font-bold text-indigo-800">${sc.monthly_roi_pct}% / ${sc.annual_roi_pct}%</td>
            <td class="py-3 px-3 text-slate-600 max-w-[180px] truncate" title="${escHtml(sc.party_notes)}">${escHtml(sc.party_notes || '-')}</td>
            <td class="py-3 px-3 text-right space-x-1 whitespace-nowrap">
                <button type="button" onclick="openSavedCostingInDashboard(${sc.id})" class="px-2 py-1 bg-teal-100 text-teal-900 rounded font-bold cursor-pointer">Open</button>
                <a href="/export/saved-costing/${sc.id}/excel" class="px-2 py-1 bg-emerald-100 text-emerald-800 rounded font-bold"><i class="fa-solid fa-file-excel"></i></a>
                <a href="/export/saved-costing/${sc.id}/pdf" class="px-2 py-1 bg-rose-100 text-rose-800 rounded font-bold"><i class="fa-solid fa-file-pdf"></i></a>
                <button type="button" onclick="deleteSavedCosting(${sc.id})" class="px-2 py-1 bg-red-100 text-red-700 rounded font-bold cursor-pointer"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>
    `).join('');
}

function openSaveCostingModal(mode = 'new') {
    if (!currentMetrics) return;
    document.getElementById('sc_mode').value = mode;
    document.getElementById('saveCostingModalTitle').textContent = mode === 'update' ? 'Update Saved Costing' : 'Save Costing Snapshot';
    document.getElementById('sc_summary_product').textContent = `${currentMetrics.name} (${currentMetrics.color} • ${currentMetrics.piece_weight_gm}g)`;
    document.getElementById('sc_summary_rates').textContent =
        `Cost: ${fmtINR(currentMetrics.per_packet_cost_to_us)}/pkt  |  Sale: ${fmtINR(currentMetrics.selling_price)}/pkt  |  Profit: ${fmtINR(currentMetrics.monthly_profit, 0)}/mo`;
    const today = new Date().toISOString().split('T')[0];
    document.getElementById('sc_date').value = (mode === 'update' && activeSavedMeta) ? activeSavedMeta.saved_date : today;
    document.getElementById('sc_notes').value = (mode === 'update' && activeSavedMeta) ? (activeSavedMeta.party_notes || '') : '';
    openModal('saveCostingModal');
}

async function submitSaveCostingForm(e) {
    e.preventDefault();
    const mode = document.getElementById('sc_mode').value;
    const payload = {
        product_id: currentMetrics.id,
        selling_price: currentMetrics.selling_price_exact,
        saved_date: document.getElementById('sc_date').value,
        party_notes: document.getElementById('sc_notes').value,
    };

    let res;
    if (mode === 'update' && activeSavedCostingId) {
        res = await fetch(`/api/saved-costing/${activeSavedCostingId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
    } else {
        res = await fetch('/api/saved-costing', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
    }

    if (res.ok) {
        const saved = await res.json();
        closeModal('saveCostingModal');
        await loadSavedCostings();
        if (mode === 'update') {
            activeSavedMeta = saved;
            document.getElementById('savedBannerDate').textContent = `Saved: ${saved.saved_date}`;
            document.getElementById('savedBannerNotes').textContent = saved.party_notes || 'Updated successfully.';
        }
        showToast(mode === 'update' ? 'Saved costing updated!' : 'Costing snapshot saved!');
    }
}

async function openSavedCostingInDashboard(scId) {
    const res = await fetch(`/api/saved-costing/${scId}`);
    if (!res.ok) return;
    const sc = await res.json();
    activeSavedCostingId = sc.id;
    activeSavedMeta = sc;
    currentMetrics = sc.snapshot;

    document.getElementById('savedCostingBanner').classList.remove('hidden');
    document.getElementById('savedBannerTitle').textContent = `Saved Costing #${sc.id} — ${sc.product_name}`;
    document.getElementById('savedBannerDate').textContent = `Date: ${sc.saved_date}`;
    document.getElementById('savedBannerNotes').textContent = sc.party_notes || 'Adjust selling price below and click Update & Save.';

    switchTab('dashboardTab');
    document.getElementById('dashboardEmptyNotice').classList.add('hidden');
    document.getElementById('dashboardMetricsSection').classList.remove('hidden');
    renderDashboard(currentMetrics);
}

function exitSavedCostingMode(reload = true) {
    activeSavedCostingId = null;
    activeSavedMeta = null;
    document.getElementById('savedCostingBanner').classList.add('hidden');
    if (reload && activeProductId) {
        loadProductDashboard(activeProductId);
    }
}

async function deleteSavedCosting(scId) {
    if (!confirm('Delete this saved costing?')) return;
    await fetch(`/api/saved-costing/${scId}`, { method: 'DELETE' });
    if (activeSavedCostingId === scId) exitSavedCostingMode(true);
    await loadSavedCostings();
    showToast('Saved costing deleted', 'info');
}

// -----------------------------------------------------------------------------
// ALL ITEMS PRICE LIST
// -----------------------------------------------------------------------------

function quickPriceListPreset(min, max, step) {
    document.getElementById('plMin').value = min;
    document.getElementById('plMax').value = max;
    document.getElementById('plStep').value = step;
    loadPriceList();
}

async function loadPriceList() {
    const pMin = document.getElementById('plMin').value || 50000;
    const pMax = document.getElementById('plMax').value || 200000;
    const pStep = document.getElementById('plStep').value || 25000;
    const q = `?min=${pMin}&max=${pMax}&step=${pStep}`;
    document.getElementById('priceListExcelBtn').href = `/export/pricelist/excel${q}`;
    document.getElementById('priceListPdfBtn').href = `/export/pricelist/pdf${q}`;

    const res = await fetch(`/api/pricelist${q}`);
    const data = await res.json();
    const container = document.getElementById('priceListContainer');

    if (!data.items.length) {
        container.innerHTML = `<div class="py-12 text-center text-slate-400 font-bold">No products found. Add products in Product Master first.</div>`;
        return;
    }

    const headCols = data.targets.map(t => `<th class="py-2.5 px-2.5 text-center">₹${t / 1000}k/Mo</th>`).join('');
    const bodyRows = data.items.map(item => {
        const tierCells = item.tiers.slice(0, data.targets.length).map(t => `
            <td class="py-2.5 px-2.5 text-center">
                <div class="font-black text-blue-900">${fmtINR(t.sale_price_packet, 2)}</div>
                <div class="text-[10px] text-slate-500 font-semibold">Bori: ${fmtINR(t.sale_price_bori, 0)}</div>
            </td>
        `).join('');
        return `
            <tr class="hover:bg-blue-50/40">
                <td class="py-2.5 px-3 font-black text-slate-900">${escHtml(item.name)} <span class="text-slate-500 font-semibold">(${escHtml(item.color)})</span></td>
                <td class="py-2.5 px-3 text-center font-bold">${item.piece_weight_gm}g</td>
                <td class="py-2.5 px-3 text-center font-semibold">${item.pcs_per_packet}×${item.packets_per_bag}</td>
                <td class="py-2.5 px-3 text-center font-bold text-slate-800">${fmtINR(item.per_packet_cost_to_us, 2)}</td>
                ${tierCells}
            </tr>
        `;
    }).join('');

    container.innerHTML = `
        <table class="excel-grid-table text-xs">
            <thead>
                <tr class="font-extrabold uppercase text-[11px]">
                    <th class="py-2.5 px-3 text-left">Product Profile</th>
                    <th class="py-2.5 px-3 text-center">Wt</th>
                    <th class="py-2.5 px-3 text-center">Packing</th>
                    <th class="py-2.5 px-3 text-center">Cost/Pkt (Incl. GST)</th>
                    ${headCols}
                </tr>
            </thead>
            <tbody>${bodyRows}</tbody>
        </table>
    `;
}

// -----------------------------------------------------------------------------
// MASTER TABLES & MODALS (Product, Dana, Packaging, Machine)
// -----------------------------------------------------------------------------

function renderProductMasterTable() {
    const tbody = document.getElementById('productMasterTableBody');
    if (!allProducts.length) {
        tbody.innerHTML = `<tr><td colspan="10" class="py-10 text-center text-slate-400 font-bold">No products added yet.</td></tr>`;
        return;
    }
    tbody.innerHTML = allProducts.map(p => `
        <tr class="hover:bg-slate-50">
            <td class="py-3 px-3 text-center"><input type="checkbox" class="chk-product rounded w-4 h-4 cursor-pointer" value="${p.id}" onchange="updateBulkCount('product')"></td>
            <td class="py-3 px-3">
                <div class="font-black text-slate-950">${escHtml(p.name)}</div>
                <span class="text-[10px] px-1.5 py-0.5 bg-slate-100 text-slate-700 rounded font-bold">${escHtml(p.color)} &bull; ${p.no_of_machines}M Plant</span>
            </td>
            <td class="py-3 px-3 font-bold">${p.piece_weight_gm} gm</td>
            <td class="py-3 px-3">
                <div class="font-bold text-blue-800">${fmtINR(p.blended_dana_rate_kg)}/kg</div>
                <div class="text-[10px] text-slate-500">${p.virgin_qty_kg}kg V + ${p.semi_qty_kg}kg S</div>
            </td>
            <td class="py-3 px-3 font-semibold">${p.mould_cavity} cav / ${p.strokes_per_min} spm</td>
            <td class="py-3 px-3 font-semibold">${p.pcs_per_packet} × ${p.packets_per_bag} (${fmtNum(p.pcs_per_bag)})</td>
            <td class="py-3 px-3 font-bold">${fmtNum(p.monthly_pouches)}</td>
            <td class="py-3 px-3 font-bold text-blue-800">${fmtINR(p.per_packet_cost_to_us)}</td>
            <td class="py-3 px-3 font-black text-emerald-700">${fmtINR(p.selling_price)}</td>
            <td class="py-3 px-3 text-right space-x-1 whitespace-nowrap">
                <button type="button" onclick="openProductInDashboard(${p.id})" class="px-2 py-1 bg-indigo-100 text-indigo-800 rounded font-bold cursor-pointer">Costing</button>
                <button type="button" onclick="openProductModal(${p.id})" class="px-2 py-1 bg-blue-100 text-blue-800 rounded font-bold cursor-pointer">Edit</button>
                <button type="button" onclick="deleteProduct(${p.id})" class="px-2 py-1 bg-red-100 text-red-700 rounded font-bold cursor-pointer"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>
    `).join('');
}

function openProductInDashboard(pid) {
    exitSavedCostingMode(false);
    activeProductId = pid;
    syncProductSelector();
    switchTab('dashboardTab');
    loadProductDashboard(pid);
}

function openEditCurrentProductModal() {
    if (activeProductId) openProductModal(activeProductId);
}

function populateProductDropdowns(selectedVirgin, selectedSemi, selectedPkg, selectedMach) {
    const vSel = document.getElementById('prod_virgin_dana_id');
    const sSel = document.getElementById('prod_semi_dana_id');
    const danaOpts = allDanas.map(d => `<option value="${d.id}">${escHtml(d.name)} (₹${d.rate_per_kg}/kg)</option>`).join('');
    vSel.innerHTML = danaOpts || '<option value="">No Dana Master</option>';
    sSel.innerHTML = danaOpts || '<option value="">No Dana Master</option>';
    if (selectedVirgin) vSel.value = selectedVirgin;
    if (selectedSemi) sSel.value = selectedSemi;
    else if (allDanas.length > 1) sSel.value = allDanas[1].id;

    const pSel = document.getElementById('prod_packaging_id');
    pSel.innerHTML = allPackagings.map(pk => `<option value="${pk.id}">${escHtml(pk.name)} (${escHtml(pk.pouch_size)}, ${pk.pouch_weight_gm}g)</option>`).join('');
    if (selectedPkg) pSel.value = selectedPkg;

    const mSel = document.getElementById('prod_machine_id');
    mSel.innerHTML = allMachines.map(mc => `<option value="${mc.id}">${escHtml(mc.name)} (Inv: ${fmtLakh(mc.machine_investment)})</option>`).join('');
    if (selectedMach) mSel.value = selectedMach;
}

function openProductModal(pid = null) {
    const prod = pid ? allProducts.find(x => x.id === pid) : null;
    document.getElementById('productModalTitle').textContent = prod ? `Edit Product — ${prod.name}` : 'Add New Rigid Product';
    document.getElementById('prod_id').value = prod ? prod.id : '';
    document.getElementById('prod_name').value = prod ? prod.name : '';
    document.getElementById('prod_color').value = prod ? prod.color : 'BIO';
    document.getElementById('prod_weight').value = prod ? prod.piece_weight_gm : 2.1;
    document.getElementById('prod_virgin_qty').value = prod ? prod.virgin_qty_kg : 25;
    document.getElementById('prod_semi_qty').value = prod ? prod.semi_qty_kg : 25;
    document.getElementById('prod_cavity').value = prod ? prod.mould_cavity : 24;
    document.getElementById('prod_spm').value = prod ? prod.strokes_per_min : 4.5;
    document.getElementById('prod_shift_hrs').value = prod ? prod.shift_hours : 10.5;
    document.getElementById('prod_shifts').value = prod ? prod.shifts_per_day : 2;
    document.getElementById('prod_days').value = prod ? prod.working_days_month : 25;
    document.getElementById('prod_wastage').value = prod ? prod.wastage_pct : 0;
    document.getElementById('prod_pcs_pkt').value = prod ? prod.pcs_per_packet : 45;
    document.getElementById('prod_pkts_bag').value = prod ? prod.packets_per_bag : 70;
    document.getElementById('prod_machines').value = prod ? prod.no_of_machines : 6;
    document.getElementById('prod_gst').value = prod ? prod.gst_pct : 12;
    document.getElementById('prod_pmin').value = prod ? prod.profit_min : 50000;
    document.getElementById('prod_pmax').value = prod ? prod.profit_max : 200000;

    populateProductDropdowns(
        prod ? prod.virgin_dana_id : (allDanas[0] ? allDanas[0].id : null),
        prod ? prod.semi_dana_id : (allDanas[1] ? allDanas[1].id : (allDanas[0] ? allDanas[0].id : null)),
        prod ? prod.packaging_id : (allPackagings[0] ? allPackagings[0].id : null),
        prod ? prod.machine_id : (allMachines[0] ? allMachines[0].id : null)
    );
    updateProductModalPreviews();
    openModal('productModal');
}

function updateProductModalPreviews() {
    const vId = Number(document.getElementById('prod_virgin_dana_id').value);
    const sId = Number(document.getElementById('prod_semi_dana_id').value);
    const vDana = allDanas.find(d => d.id === vId);
    const sDana = allDanas.find(d => d.id === sId);
    const vRate = vDana ? vDana.rate_per_kg : 145;
    const sRate = sDana ? sDana.rate_per_kg : 110;
    const vQty = parseFloat(document.getElementById('prod_virgin_qty').value) || 0;
    const sQty = parseFloat(document.getElementById('prod_semi_qty').value) || 0;
    const totKg = vQty + sQty || 1;
    const blend = (vQty * vRate + sQty * sRate) / totKg;
    document.getElementById('prodPreviewDana').textContent = `Blended Dana: ${fmtINR(blend)}/kg`;

    const wt = parseFloat(document.getElementById('prod_weight').value) || 2.1;
    const cav = parseInt(document.getElementById('prod_cavity').value) || 24;
    const spm = parseFloat(document.getElementById('prod_spm').value) || 4.5;
    const hrs = parseFloat(document.getElementById('prod_shift_hrs').value) || 10.5;
    const shifts = parseInt(document.getElementById('prod_shifts').value) || 2;
    const days = parseInt(document.getElementById('prod_days').value) || 25;
    const waste = parseFloat(document.getElementById('prod_wastage').value) || 0;
    const dailyPcs = Math.round(spm * 60 * hrs * shifts * cav);
    const dailyKg = (dailyPcs * wt / 1000) * (1 + waste / 100);
    document.getElementById('prodPreviewOutput').textContent = `Daily: ${fmtNum(dailyPcs)} pcs • ${fmtNum(dailyKg, 1)} kg/day`;

    const pcsPkt = parseInt(document.getElementById('prod_pcs_pkt').value) || 45;
    const pktsBag = parseInt(document.getElementById('prod_pkts_bag').value) || 70;
    const pcsBag = pcsPkt * pktsBag;
    const boriWt = (pcsBag * wt) / 1000;
    const moPkts = Math.round((dailyPcs / pcsBag) * days * pktsBag);
    document.getElementById('prodPreviewPacking').textContent = `${fmtNum(pcsBag)} pcs/bori • ${boriWt.toFixed(3)} kg • ${fmtNum(moPkts)} pkts/mo`;
}

async function submitProductForm(e) {
    e.preventDefault();
    const id = document.getElementById('prod_id').value;
    const payload = {
        name: document.getElementById('prod_name').value,
        color: document.getElementById('prod_color').value,
        piece_weight_gm: document.getElementById('prod_weight').value,
        virgin_dana_id: document.getElementById('prod_virgin_dana_id').value,
        virgin_qty_kg: document.getElementById('prod_virgin_qty').value,
        semi_dana_id: document.getElementById('prod_semi_dana_id').value,
        semi_qty_kg: document.getElementById('prod_semi_qty').value,
        mould_cavity: document.getElementById('prod_cavity').value,
        strokes_per_min: document.getElementById('prod_spm').value,
        shift_hours: document.getElementById('prod_shift_hrs').value,
        shifts_per_day: document.getElementById('prod_shifts').value,
        working_days_month: document.getElementById('prod_days').value,
        wastage_pct: document.getElementById('prod_wastage').value,
        pcs_per_packet: document.getElementById('prod_pcs_pkt').value,
        packets_per_bag: document.getElementById('prod_pkts_bag').value,
        packaging_id: document.getElementById('prod_packaging_id').value,
        machine_id: document.getElementById('prod_machine_id').value,
        no_of_machines: document.getElementById('prod_machines').value,
        gst_pct: document.getElementById('prod_gst').value,
        profit_min: document.getElementById('prod_pmin').value,
        profit_max: document.getElementById('prod_pmax').value,
    };

    const res = await fetch(id ? `/api/product/${id}` : '/api/product', {
        method: id ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });

    if (res.ok) {
        const saved = await res.json();
        closeModal('productModal');
        await fetchProducts();
        activeProductId = saved.id;
        syncProductSelector();
        await loadProductDashboard(saved.id);
        showToast(id ? 'Product updated!' : 'New product added!');
    }
}

async function deleteProduct(pid) {
    if (!confirm('Delete this product profile?')) return;
    await fetch(`/api/product/${pid}`, { method: 'DELETE' });
    await fetchProducts();
    if (allProducts.length) {
        activeProductId = allProducts[0].id;
        syncProductSelector();
        await loadProductDashboard(activeProductId);
    } else {
        showEmptyDashboard();
    }
    showToast('Product deleted', 'info');
}

// --- Dana Master ---
function renderDanaMasterTable() {
    const tbody = document.getElementById('danaMasterTableBody');
    tbody.innerHTML = allDanas.map(d => `
        <tr class="hover:bg-slate-50">
            <td class="py-3 px-3 text-center"><input type="checkbox" class="chk-dana rounded w-4 h-4 cursor-pointer" value="${d.id}" onchange="updateBulkCount('dana')"></td>
            <td class="py-3 px-3 font-bold text-slate-500">#${d.id}</td>
            <td class="py-3 px-3 font-black text-slate-900">${escHtml(d.name)}</td>
            <td class="py-3 px-3"><span class="px-2 py-0.5 rounded-full text-[11px] font-bold bg-blue-100 text-blue-800">${escHtml(d.grade_type)}</span></td>
            <td class="py-3 px-3 font-black text-blue-700 text-sm">${fmtINR(d.rate_per_kg)} / kg</td>
            <td class="py-3 px-3 text-slate-600">${escHtml(d.notes || '-')}</td>
            <td class="py-3 px-3 text-right space-x-1">
                <button type="button" onclick="openDanaModal(${d.id})" class="px-2.5 py-1 bg-blue-100 text-blue-800 rounded font-bold cursor-pointer">Edit</button>
                <button type="button" onclick="deleteDana(${d.id})" class="px-2.5 py-1 bg-red-100 text-red-700 rounded font-bold cursor-pointer"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>
    `).join('');
}

function openDanaModal(did = null) {
    const d = did ? allDanas.find(x => x.id === did) : null;
    document.getElementById('danaModalTitle').textContent = d ? 'Edit Dana Grade' : 'Add Dana Grade';
    document.getElementById('dana_id').value = d ? d.id : '';
    document.getElementById('dana_name').value = d ? d.name : '';
    document.getElementById('dana_type').value = d ? d.grade_type : 'Virgin';
    document.getElementById('dana_rate').value = d ? d.rate_per_kg : 145;
    document.getElementById('dana_notes').value = d ? d.notes : '';
    openModal('danaModal');
}

async function submitDanaForm(e) {
    e.preventDefault();
    const id = document.getElementById('dana_id').value;
    const payload = {
        name: document.getElementById('dana_name').value,
        grade_type: document.getElementById('dana_type').value,
        rate_per_kg: document.getElementById('dana_rate').value,
        notes: document.getElementById('dana_notes').value,
    };
    const res = await fetch(id ? `/api/dana/${id}` : '/api/dana', {
        method: id ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    if (res.ok) {
        closeModal('danaModal');
        await fetchDanas();
        await fetchProducts();
        if (activeProductId && !activeSavedCostingId) await loadProductDashboard(activeProductId);
        showToast('Dana Master saved! All linked products recalculated.');
    }
}

async function deleteDana(did) {
    if (!confirm('Delete this Dana grade?')) return;
    await fetch(`/api/dana/${did}`, { method: 'DELETE' });
    await fetchDanas();
    await fetchProducts();
    showToast('Dana grade deleted', 'info');
}

// --- Packaging Master ---
function renderPackagingMasterTable() {
    const tbody = document.getElementById('packagingMasterTableBody');
    tbody.innerHTML = allPackagings.map(pk => `
        <tr class="hover:bg-slate-50">
            <td class="py-3 px-3 text-center"><input type="checkbox" class="chk-packaging rounded w-4 h-4 cursor-pointer" value="${pk.id}" onchange="updateBulkCount('packaging')"></td>
            <td class="py-3 px-3 font-bold text-slate-500">#${pk.id}</td>
            <td class="py-3 px-3 font-black text-slate-900">${escHtml(pk.name)}</td>
            <td class="py-3 px-3 font-bold text-purple-800">${escHtml(pk.pouch_size)}</td>
            <td class="py-3 px-3 font-bold">${pk.pouch_weight_gm} gm</td>
            <td class="py-3 px-3 font-bold">${fmtINR(pk.pouch_rate_kg)}/kg</td>
            <td class="py-3 px-3 font-bold">${fmtINR(pk.bori_cost_per_bag)}/bag</td>
            <td class="py-3 px-3 font-bold">${fmtINR(pk.freight_cost_per_bag)}/bag</td>
            <td class="py-3 px-3 text-right space-x-1">
                <button type="button" onclick="openPackagingModal(${pk.id})" class="px-2.5 py-1 bg-purple-100 text-purple-800 rounded font-bold cursor-pointer">Edit</button>
                <button type="button" onclick="deletePackaging(${pk.id})" class="px-2.5 py-1 bg-red-100 text-red-700 rounded font-bold cursor-pointer"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>
    `).join('');
}

function openPackagingModal(id = null) {
    const pk = id ? allPackagings.find(x => x.id === id) : null;
    document.getElementById('packagingModalTitle').textContent = pk ? 'Edit Pouch & Bori Profile' : 'Add Pouch & Bori Profile';
    document.getElementById('pkg_id').value = pk ? pk.id : '';
    document.getElementById('pkg_name').value = pk ? pk.name : '';
    document.getElementById('pkg_size').value = pk ? pk.pouch_size : '8 X 10';
    document.getElementById('pkg_weight').value = pk ? pk.pouch_weight_gm : 4.5;
    document.getElementById('pkg_rate').value = pk ? pk.pouch_rate_kg : 285;
    document.getElementById('pkg_bori').value = pk ? pk.bori_cost_per_bag : 15;
    document.getElementById('pkg_freight').value = pk ? pk.freight_cost_per_bag : 20;
    document.getElementById('pkg_notes').value = pk ? pk.notes : '';
    openModal('packagingModal');
}

async function submitPackagingForm(e) {
    e.preventDefault();
    const id = document.getElementById('pkg_id').value;
    const payload = {
        name: document.getElementById('pkg_name').value,
        pouch_size: document.getElementById('pkg_size').value,
        pouch_weight_gm: document.getElementById('pkg_weight').value,
        pouch_rate_kg: document.getElementById('pkg_rate').value,
        bori_cost_per_bag: document.getElementById('pkg_bori').value,
        freight_cost_per_bag: document.getElementById('pkg_freight').value,
        notes: document.getElementById('pkg_notes').value,
    };
    const res = await fetch(id ? `/api/packaging/${id}` : '/api/packaging', {
        method: id ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    if (res.ok) {
        closeModal('packagingModal');
        await fetchPackagings();
        await fetchProducts();
        if (activeProductId && !activeSavedCostingId) await loadProductDashboard(activeProductId);
        showToast('Packaging Master saved!');
    }
}

async function deletePackaging(id) {
    if (!confirm('Delete this packaging profile?')) return;
    await fetch(`/api/packaging/${id}`, { method: 'DELETE' });
    await fetchPackagings();
    showToast('Packaging deleted', 'info');
}

// --- Machine Master ---
function renderMachineMasterTable() {
    const tbody = document.getElementById('machineMasterTableBody');
    tbody.innerHTML = allMachines.map(mc => `
        <tr class="hover:bg-slate-50">
            <td class="py-3 px-3 text-center"><input type="checkbox" class="chk-machine rounded w-4 h-4 cursor-pointer" value="${mc.id}" onchange="updateBulkCount('machine')"></td>
            <td class="py-3 px-3">
                <div class="font-black text-slate-900">${escHtml(mc.name)}</div>
                <span class="text-[10px] text-slate-500 font-semibold">${mc.default_machines} Plant Machines</span>
            </td>
            <td class="py-3 px-3 font-black text-indigo-800">${fmtLakh(mc.machine_investment)}</td>
            <td class="py-3 px-3 font-bold">${fmtINR(mc.electricity_per_machine, 0)}</td>
            <td class="py-3 px-3 font-bold">${mc.packing_helpers_count} × ₹${fmtNum(mc.helper_salary)} = ${fmtINR(mc.monthly_helpers_total, 0)}</td>
            <td class="py-3 px-3 font-semibold">${fmtINR(mc.operator_cost + mc.sealing_loading_labour, 0)}</td>
            <td class="py-3 px-3 font-semibold">${fmtINR(mc.rent_per_machine + mc.interest_cc_limit + mc.misc_overheads, 0)}</td>
            <td class="py-3 px-3 font-black text-amber-800">${fmtINR(mc.fixed_monthly_overhead, 0)}</td>
            <td class="py-3 px-3 text-right space-x-1">
                <button type="button" onclick="openMachineModal(${mc.id})" class="px-2.5 py-1 bg-amber-100 text-amber-900 rounded font-bold cursor-pointer">Edit</button>
                <button type="button" onclick="deleteMachine(${mc.id})" class="px-2.5 py-1 bg-red-100 text-red-700 rounded font-bold cursor-pointer"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>
    `).join('');
}

function openMachineModal(id = null) {
    const mc = id ? allMachines.find(x => x.id === id) : null;
    document.getElementById('machineModalTitle').textContent = mc ? 'Edit Machine Profile' : 'Add Machine Profile';
    document.getElementById('mach_id').value = mc ? mc.id : '';
    document.getElementById('mach_name').value = mc ? mc.name : '';
    document.getElementById('mach_inv').value = mc ? mc.machine_investment : 2500000;
    document.getElementById('mach_count').value = mc ? mc.default_machines : 6;
    document.getElementById('mach_elec').value = mc ? mc.electricity_per_machine : 50000;
    document.getElementById('mach_helpers').value = mc ? mc.packing_helpers_count : 6;
    document.getElementById('mach_salary').value = mc ? mc.helper_salary : 14000;
    document.getElementById('mach_operator').value = mc ? mc.operator_cost : 10000;
    document.getElementById('mach_rent').value = mc ? mc.rent_per_machine : 13000;
    document.getElementById('mach_sealing').value = mc ? mc.sealing_loading_labour : 10000;
    document.getElementById('mach_cc').value = mc ? mc.interest_cc_limit : 10000;
    document.getElementById('mach_misc').value = mc ? mc.misc_overheads : 15000;
    document.getElementById('mach_notes').value = mc ? mc.notes : '';
    updateMachineOverheadPreview();
    openModal('machineModal');
}

function updateMachineOverheadPreview() {
    const total =
        (parseFloat(document.getElementById('mach_elec').value) || 0) +
        (parseInt(document.getElementById('mach_helpers').value) || 0) * (parseFloat(document.getElementById('mach_salary').value) || 0) +
        (parseFloat(document.getElementById('mach_operator').value) || 0) +
        (parseFloat(document.getElementById('mach_rent').value) || 0) +
        (parseFloat(document.getElementById('mach_sealing').value) || 0) +
        (parseFloat(document.getElementById('mach_cc').value) || 0) +
        (parseFloat(document.getElementById('mach_misc').value) || 0);
    document.getElementById('machPreviewTotal').textContent = fmtINR(total, 0);
}

async function submitMachineForm(e) {
    e.preventDefault();
    const id = document.getElementById('mach_id').value;
    const payload = {
        name: document.getElementById('mach_name').value,
        machine_investment: document.getElementById('mach_inv').value,
        default_machines: document.getElementById('mach_count').value,
        electricity_per_machine: document.getElementById('mach_elec').value,
        packing_helpers_count: document.getElementById('mach_helpers').value,
        helper_salary: document.getElementById('mach_salary').value,
        operator_cost: document.getElementById('mach_operator').value,
        rent_per_machine: document.getElementById('mach_rent').value,
        sealing_loading_labour: document.getElementById('mach_sealing').value,
        interest_cc_limit: document.getElementById('mach_cc').value,
        misc_overheads: document.getElementById('mach_misc').value,
        notes: document.getElementById('mach_notes').value,
    };
    const res = await fetch(id ? `/api/machine/${id}` : '/api/machine', {
        method: id ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    if (res.ok) {
        closeModal('machineModal');
        await fetchMachines();
        await fetchProducts();
        if (activeProductId && !activeSavedCostingId) await loadProductDashboard(activeProductId);
        showToast('Machine Master saved!');
    }
}

async function deleteMachine(id) {
    if (!confirm('Delete this machine profile?')) return;
    await fetch(`/api/machine/${id}`, { method: 'DELETE' });
    await fetchMachines();
    showToast('Machine deleted', 'info');
}

// -----------------------------------------------------------------------------
// Bulk Selection & Delete
// -----------------------------------------------------------------------------

function toggleSelectAll(entity, checked) {
    document.querySelectorAll(`.chk-${entity}`).forEach(cb => { cb.checked = checked; });
    updateBulkCount(entity);
}

function updateBulkCount(entity) {
    const selected = document.querySelectorAll(`.chk-${entity}:checked`).length;
    const btn = document.getElementById(`btnBulkDelete_${entity}`);
    const cnt = document.getElementById(`count_${entity}`);
    if (cnt) cnt.textContent = selected;
    if (btn) btn.classList.toggle('hidden', selected === 0);
}

async function bulkDelete(entity) {
    const ids = Array.from(document.querySelectorAll(`.chk-${entity}:checked`)).map(cb => Number(cb.value));
    if (!ids.length) return;
    if (!confirm(`Delete ${ids.length} selected record(s)?`)) return;

    const res = await fetch('/api/bulk-delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ entity, ids }),
    });
    if (res.ok) {
        updateBulkCount(entity);
        await bootstrapApp();
        showToast(`Deleted ${ids.length} item(s)`, 'info');
    }
}

// -----------------------------------------------------------------------------
// App Updates (Clean Version Check, Changes List & One-Click Safe Overwrite)
// -----------------------------------------------------------------------------

let latestUpdateInfo = null;
let updatePollTimer = null;

async function checkAppUpdates(showFeedback = false) {
    const btn = document.getElementById('checkUpdatesBtn');
    if (btn) btn.disabled = true;
    try {
        const res = await fetch('/api/updates/check');
        if (!res.ok) return;
        const data = await res.json();
        latestUpdateInfo = data;

        const badge = document.getElementById('navUpdateBadge');
        if (badge) badge.classList.toggle('hidden', !data.update_available);

        const curEl = document.getElementById('updCurrentVersion');
        const latEl = document.getElementById('updLatestVersion');
        const msgEl = document.getElementById('updateStatusMessage');
        if (curEl) curEl.textContent = `v${data.current_version}`;
        if (latEl) latEl.textContent = `v${data.latest_version}`;
        if (msgEl) msgEl.textContent = data.message || '';

        const actionBox = document.getElementById('updateAvailableActionBox');
        if (actionBox) {
            if (data.update_available && data.download_url) {
                actionBox.classList.remove('hidden');
                document.getElementById('updAvailableTitle').textContent = `Update v${data.latest_version} Available!`;
                const sizeTxt = data.asset_size_mb ? ` (${data.asset_size_mb} MB)` : '';
                document.getElementById('updAssetInfo').textContent =
                    `Package: ${data.asset_name || 'Ampack_Rigid_Pro_Setup.exe'}${sizeTxt} • Overwrites old app & keeps existing database safe.`;
            } else {
                actionBox.classList.add('hidden');
            }
        }

        renderReleaseChanges(data);
        if (showFeedback) {
            showToast(data.update_available ? `Update v${data.latest_version} available!` : `Already on latest v${data.current_version}`, 'info');
        }
    } catch (e) {
        if (showFeedback) showToast('Could not check updates right now.', 'error');
    } finally {
        if (btn) btn.disabled = false;
    }
}

function renderReleaseChanges(data) {
    const container = document.getElementById('updateChangesContainer');
    if (!container) return;

    const history = (data.release_history && data.release_history.length)
        ? data.release_history
        : [{
            version: data.latest_version,
            title: `Ampack Rigid Pro v${data.latest_version}`,
            published_at: data.published_at || 'Current',
            changes: data.changes || [],
            is_newer: data.update_available,
        }];

    container.innerHTML = history.map((rel, idx) => {
        const isCurrent = rel.version === data.current_version;
        const badgeHtml = rel.is_newer
            ? `<span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-black text-[10px] border border-emerald-200">NEW UPDATE</span>`
            : (isCurrent ? `<span class="px-2 py-0.5 rounded-full bg-blue-100 text-blue-800 font-black text-[10px] border border-blue-200">INSTALLED</span>` : '');
        const itemsHtml = (rel.changes || []).map(ch => `
            <li class="flex items-start space-x-2 text-slate-700 font-semibold">
                <i class="fa-solid fa-circle-check text-emerald-600 mt-0.5 text-[11px] shrink-0"></i>
                <span>${escHtml(ch)}</span>
            </li>
        `).join('');

        return `
            <div class="p-4 rounded-2xl border ${rel.is_newer ? 'border-emerald-300 bg-emerald-50/40' : 'border-slate-200 bg-slate-50/60'} space-y-2">
                <div class="flex flex-wrap items-center justify-between gap-2">
                    <div class="flex items-center space-x-2">
                        <span class="text-sm font-black text-slate-950">${escHtml(rel.title || ('v' + rel.version))}</span>
                        ${badgeHtml}
                    </div>
                    <span class="text-[11px] font-bold text-slate-500">${escHtml(rel.published_at || '')}</span>
                </div>
                <ul class="space-y-1.5 pl-1">${itemsHtml}</ul>
            </div>
        `;
    }).join('');
}

async function startAppUpdateDownload() {
    if (!latestUpdateInfo || !latestUpdateInfo.download_url) {
        showToast('No update file available to download.', 'error');
        return;
    }

    const dlBtn = document.getElementById('downloadUpdateBtn');
    const progBox = document.getElementById('updateProgressBox');
    if (dlBtn) dlBtn.disabled = true;
    if (progBox) progBox.classList.remove('hidden');

    const res = await fetch('/api/updates/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            download_url: latestUpdateInfo.download_url,
            asset_name: latestUpdateInfo.asset_name,
        }),
    });
    const out = await res.json();
    if (!out.success) {
        showToast(out.message || 'Update failed to start.', 'error');
        if (dlBtn) dlBtn.disabled = false;
        return;
    }

    pollUpdateProgress();
}

function pollUpdateProgress() {
    if (updatePollTimer) clearInterval(updatePollTimer);
    updatePollTimer = setInterval(async () => {
        try {
            const res = await fetch('/api/updates/progress');
            if (!res.ok) return;
            const p = await res.json();
            document.getElementById('updProgressMsg').textContent = p.message || 'Updating...';
            document.getElementById('updProgressPct').textContent = `${p.percent || 0}%`;
            document.getElementById('updProgressBar').style.width = `${p.percent || 0}%`;

            if (p.state === 'updating') {
                clearInterval(updatePollTimer);
                showToast('Installing update over old app... App will restart automatically.', 'success');
            } else if (p.state === 'error') {
                clearInterval(updatePollTimer);
                const dlBtn = document.getElementById('downloadUpdateBtn');
                if (dlBtn) dlBtn.disabled = false;
                showToast(p.message || 'Update error', 'error');
            }
        } catch (e) {
            // App may have closed to apply the in-place update!
            clearInterval(updatePollTimer);
        }
    }, 800);
}

// -----------------------------------------------------------------------------
// License & Offline Activation Key (30-Day Lock -> Instant Permanent Unlock)
// -----------------------------------------------------------------------------

async function loadLicenseStatus() {
    try {
        const res = await fetch('/api/license/status');
        if (!res.ok) return;
        const lic = await res.json();

        const badge = document.getElementById('licStatusBadge');
        const sub = document.getElementById('licStatusSubtitle');
        const actBox = document.getElementById('licActivatedBox');
        const formBox = document.getElementById('licActivationFormBox');
        const codeEl = document.getElementById('licDeviceCodeText');
        const actCodeEl = document.getElementById('licActivatedDeviceCode');

        if (codeEl) codeEl.textContent = lic.device_code || '--';
        if (actCodeEl) actCodeEl.textContent = lic.device_code || '--';

        if (lic.is_activated) {
            if (badge) {
                badge.textContent = 'Activated • Lifetime';
                badge.className = 'px-3 py-1 rounded-full text-xs font-black bg-emerald-100 text-emerald-900 border border-emerald-300 self-start sm:self-auto';
            }
            if (sub) sub.textContent = 'Full license active — no expiry lock.';
            if (actBox) actBox.classList.remove('hidden');
            if (formBox) formBox.classList.add('hidden');
        } else {
            if (badge) {
                badge.textContent = `30 Days Lock • ${lic.days_left} Days Left`;
                badge.className = 'px-3 py-1 rounded-full text-xs font-black bg-amber-100 text-amber-900 border border-amber-300 self-start sm:self-auto';
            }
            if (sub) sub.textContent = `Valid till ${lic.expiry_date_str} • Enter Activation Key after payment to remove 30-day lock`;
            if (actBox) actBox.classList.add('hidden');
            if (formBox) formBox.classList.remove('hidden');
        }
    } catch (e) {
        // Ignore silent status error
    }
}

function copyDeviceCode() {
    const txt = (document.getElementById('licDeviceCodeText')?.textContent || '').trim();
    if (!txt || txt === '--') return;
    navigator.clipboard.writeText(txt).then(() => {
        showToast(`Device Code copied: ${txt}`, 'info');
    });
}

async function activateAppLicense() {
    const inp = document.getElementById('licActivationKeyInput');
    const msgEl = document.getElementById('licActivateMsg');
    const btn = document.getElementById('licActivateBtn');
    const key = (inp?.value || '').trim();
    if (!key) {
        showToast('Please enter your Activation Key first.', 'error');
        return;
    }

    btn.disabled = true;
    try {
        const res = await fetch('/api/license/activate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ activation_key: key }),
        });
        const data = await res.json();
        if (msgEl) {
            msgEl.classList.remove('hidden');
            msgEl.className = data.success
                ? 'p-2.5 rounded-xl font-bold bg-emerald-100 text-emerald-900 border border-emerald-300'
                : 'p-2.5 rounded-xl font-bold bg-rose-100 text-rose-900 border border-rose-300';
            msgEl.textContent = data.message || '';
        }
        if (data.success) {
            showToast('App permanently activated!', 'success');
            await loadLicenseStatus();
        } else {
            showToast(data.message || 'Invalid Activation Key', 'error');
        }
    } catch (e) {
        showToast('Could not verify Activation Key.', 'error');
    } finally {
        btn.disabled = false;
    }
}

// Desktop App Heartbeat + Background Update Badge Check
function startHeartbeatAndUpdateCheck() {
    setInterval(() => {
        fetch('/api/heartbeat', { method: 'POST' }).catch(() => {});
    }, 4000);
    setTimeout(() => checkAppUpdates(false), 1500);
    setTimeout(() => loadLicenseStatus(), 800);
}

// Start App
document.addEventListener('DOMContentLoaded', () => {
    bootstrapApp();
    startHeartbeatAndUpdateCheck();
});
