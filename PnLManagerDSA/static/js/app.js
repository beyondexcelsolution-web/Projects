(() => {
  'use strict';

  const STATE = {
    user: null,
    appVersion: '2.3.3',
    month: '2026-10',
    months: ['2026-10'],
    viewUserId: '',
    visibleUsers: [],
    pending: { profiles: 0, justifications: 0, total: 0 },
    currentView: 'dashboard',
    recoveryTab: 'SDSR',
    reportTab: 'manager',
    expenseTab: 'branch',
    mastersTab: 'dsas',
    banks: [],
    products: [],
    dsas: [],
  };

  const RECOVERY_META = {
    SDSR: {
      label: 'SDSR',
      title: 'SDSR FORMAT — Short Disbursed & Short Revenue',
      desc: 'Exact Excel SDSR format: Est vs Actual Disbursal & Payout %, Diff Revenue, DSA Diff Payout, Short Revenue, TDS, Retention.',
      badge: 'badge-amber',
    },
    NF: {
      label: 'NF',
      title: 'NF FORMAT — Not Found Cases',
      desc: 'Exact Excel NF format: Month, App No, Product, Customer, Net Amt Disbursed, Bank, DSA, Total Billing, DSA Payout, TDS, Retention, Status.',
      badge: 'badge-blue',
    },
    PBS: {
      label: 'PBS',
      title: 'PBS FORMAT — Paid Before Subvention',
      desc: 'Exact Excel PBS format: Est Revenue, DSA Act Payout, TDS, Retention in P&L, Recovery from DSA, Status, Remarks & DN Raised.',
      badge: 'badge-rose',
    },
  };

  const EXPENSE_LABELS = {
    RENT: 'Rental Expenses',
    OFFICE: 'Office Expenses',
    TRAVELLING: 'Travel Expenses',
    RENTAL_ADVANCE: 'Rent Advance',
    OTHER: 'Others',
  };

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtINR(num, decimals = 0) {
    const n = Number(num || 0);
    const sign = n < 0 ? '-' : '';
    return sign + '₹' + Math.abs(n).toLocaleString('en-IN', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  }

  function fmtCr(num) {
    const n = Number(num || 0);
    if (Math.abs(n) >= 10000000) return `₹${(n / 10000000).toFixed(2)} Cr`;
    if (Math.abs(n) >= 100000) return `₹${(n / 100000).toFixed(2)} L`;
    return fmtINR(n, 0);
  }

  function nextMonthStr(ym) {
    try {
      const [y, m] = ym.split('-').map(Number);
      const d = new Date(y, m, 1);
      return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
    } catch (_) {
      return '2026-11';
    }
  }

  function toast(msg, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = msg;
    $('toastStack').appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  async function api(url, opts = {}) {
    const config = {
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      ...opts,
    };
    if (config.body && typeof config.body !== 'string') config.body = JSON.stringify(config.body);
    const resp = await fetch(url, config);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
    return data;
  }

  function openModal(title, bodyHtml, footerHtml = '', wide = false) {
    $('modalTitle').textContent = title;
    $('modalBody').innerHTML = bodyHtml;
    $('modalFooter').innerHTML = footerHtml;
    $('modalBox').style.maxWidth = wide === 'xl' ? 'min(96vw, 1480px)' : (wide ? '1040px' : '720px');
    $('modalBackdrop').classList.remove('hidden');
  }

  function closeModal() {
    $('modalBackdrop').classList.add('hidden');
    $('modalBody').innerHTML = '';
    $('modalFooter').innerHTML = '';
    $('modalBox').style.maxWidth = '720px';
  }

  function wireRowSelection(allId, itemClass, delBtnId, onBulkDelete) {
    const allEl = $(allId);
    const delBtn = $(delBtnId);
    if (!delBtn) return;
    const getItems = () => Array.from(document.querySelectorAll(`.${itemClass}:not(:disabled)`));
    const sync = () => {
      const checked = getItems().filter((c) => c.checked).map((c) => Number(c.value));
      delBtn.classList.toggle('hidden', checked.length === 0);
      delBtn.textContent = `🗑 Delete Selected (${checked.length})`;
      if (allEl) {
        const all = getItems();
        allEl.checked = all.length > 0 && checked.length === all.length;
      }
    };
    if (allEl) {
      allEl.onchange = () => {
        getItems().forEach((c) => { c.checked = allEl.checked; });
        sync();
      };
    }
    getItems().forEach((c) => { c.onchange = sync; });
    delBtn.onclick = async () => {
      const ids = getItems().filter((c) => c.checked).map((c) => Number(c.value));
      if (!ids.length) return;
      if (!confirm(`Delete ${ids.length} selected entry(s)?`)) return;
      await onBulkDelete(ids);
    };
    sync();
  }

  const EXCEL_MONTH_OPTS = (() => {
    const mnames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const out = [];
    for (const yr of ['25', '26', '27']) {
      for (const mn of mnames) out.push(`${mn}-${yr}`);
    }
    return out;
  })();

  function scopeParams() {
    const p = new URLSearchParams({ month: STATE.month });
    if (STATE.viewUserId) p.set('view_user_id', STATE.viewUserId);
    return p.toString();
  }

  function trackHtml(rec) {
    const created = rec.created_by_name ? `By ${esc(rec.created_by_name)} (${esc((rec.created_at || '').slice(0, 16))})` : '';
    const updated = rec.updated_by_name ? `Upd: ${esc(rec.updated_by_name)} (${esc((rec.updated_at || '').slice(0, 16))})` : '';
    return `<div style="font-size:10.5px;color:#64748B;">${created}${updated ? '<br/>' + updated : ''}</div>`;
  }

  // ==================== AUTH & BOOTSTRAP ====================
  async function loadDemoAccounts() {
    try {
      const list = await api('/api/auth/demo-accounts');
      $('demoGrid').innerHTML = list.map((a) => `
        <button type="button" class="demo-pill" data-user="${esc(a.username)}">
          <strong>${esc(a.full_name)}</strong>
          <span>${esc(a.role_label)}</span>
        </button>
      `).join('');
      $('demoGrid').querySelectorAll('.demo-pill').forEach((btn) => {
        btn.addEventListener('click', () => {
          $('loginUsername').value = btn.dataset.user;
          $('loginPassword').value = '123456';
          $('loginForm').requestSubmit();
        });
      });
    } catch (_) {}
  }

  async function bootstrap() {
    try {
      const me = await api('/api/auth/me');
      if (!me.authenticated) {
        $('loginScreen').classList.remove('hidden');
        $('appShell').classList.add('hidden');
        loadDemoAccounts();
        return;
      }
      STATE.user = me.user;
      STATE.appVersion = me.app_version || '2.3.3';
      STATE.months = me.months.length ? me.months : ['2026-10'];
      STATE.visibleUsers = me.visible_users || [];
      STATE.pending = me.pending_approvals || { profiles: 0, justifications: 0, total: 0 };
      STATE.viewUserId = '';

      const [banks, products, dsas] = await Promise.all([
        api('/api/masters/banks'),
        api('/api/masters/products'),
        api('/api/masters/dsas?limit=1500'),
      ]);
      STATE.banks = banks;
      STATE.products = products;
      STATE.dsas = dsas;

      setupShell();
      $('loginScreen').classList.add('hidden');
      $('appShell').classList.remove('hidden');
      navigate('dashboard');
      api('/api/updates/check').then((u) => {
        if (u && u.has_update) $('updateAvailBadge')?.classList.remove('hidden');
      }).catch(() => {});
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function updatePendingBadges(pending) {
    STATE.pending = pending || { profiles: 0, justifications: 0, total: 0 };
    const pb = $('profPendingBadge');
    const jb = $('justPendingBadge');
    if (pb) { pb.textContent = STATE.pending.profiles; pb.classList.toggle('hidden', !STATE.pending.profiles); }
    if (jb) { jb.textContent = STATE.pending.justifications; jb.classList.toggle('hidden', !STATE.pending.justifications); }
  }

  function setupShell() {
    const u = STATE.user;
    $('sideAvatar').textContent = (u.full_name || 'U')[0].toUpperCase();
    $('sideUserName').textContent = u.full_name;
    $('sideUserRole').textContent = u.role_label;

    $('navProfiles').classList.toggle('hidden', !u.permissions.can_create_profile);
    $('navAudit').classList.toggle('hidden', !u.permissions.can_view_audit);
    $('navReports').classList.toggle('hidden', !u.permissions.can_view_reports);
    updatePendingBadges(STATE.pending);

    $('monthPicker').value = STATE.month;

    const defaultLabel = u.permissions.can_full_edit ? 'All Company (Full P&L)' : `My Scope: ${u.full_name}`;
    $('scopeSelect').innerHTML = `<option value="">${esc(defaultLabel)}</option>` +
      STATE.visibleUsers.map((vu) => `<option value="${vu.id}">${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('');
    $('scopeSelect').value = STATE.viewUserId;
    updateScopePill();
  }

  function updateScopePill() {
    const pill = $('scopePill');
    if (STATE.viewUserId) {
      const found = STATE.visibleUsers.find((v) => String(v.id) === String(STATE.viewUserId));
      if (found) {
        pill.textContent = `Viewing: ${found.full_name} (${found.role_label})`;
        pill.classList.remove('hidden');
        return;
      }
    }
    pill.textContent = STATE.user.role_label;
    pill.classList.remove('hidden');
  }

  // ==================== NAVIGATION ====================
  const VIEW_TITLES = {
    dashboard: 'P&L Dashboard (90/10 Model)',
    reports: 'Manager-wise & Month-wise Reports',
    cases: 'P&L Loan Cases & DSA Payments',
    recoveries: 'SDSR, NF, PBS & Old Balance Adjustments',
    salaries: 'Employee Salary & Salary Justification',
    expenses: 'Monthly Branch Expenses & Old Balance Adj.',
    masters: 'DSAs & Bankers Master',
    profiles: 'Org Hierarchy Profiles & Approvals',
    audit: 'Audit Log & P&L Rules',
    updates: 'App Updates',
    more: 'Menu & Settings',
  };

  function navigate(view) {
    STATE.currentView = view;
    $('pageTitle').textContent = VIEW_TITLES[view] || 'P&L Manager';
    document.querySelectorAll('#sidebarNav .nav-item').forEach((b) => b.classList.toggle('active', b.dataset.view === view));
    document.querySelectorAll('#mobileBottomNav .m-nav-btn').forEach((b) => {
      const active = b.dataset.view === view || (b.dataset.view === 'more' && ['salaries', 'expenses', 'masters', 'profiles', 'audit', 'updates', 'more'].includes(view));
      b.classList.toggle('active', active);
    });

    if (view === 'dashboard') renderDashboard();
    else if (view === 'reports') renderReports();
    else if (view === 'cases') renderCases();
    else if (view === 'recoveries') renderRecoveries();
    else if (view === 'salaries') renderSalaries();
    else if (view === 'expenses') renderExpensesAndOldAdj();
    else if (view === 'masters') renderMasters();
    else if (view === 'profiles') renderProfiles();
    else if (view === 'audit') renderAuditAndRules();
    else if (view === 'updates') renderUpdates();
    else if (view === 'more') renderMobileMore();
  }

  // ==================== 1. CLICKABLE DETAILED P&L DASHBOARD (RULE #9) ====================
  async function renderDashboard() {
    $('mainContent').innerHTML = `<div class="card"><div class="card-body" style="text-align:center;color:#64748B;">Loading P&amp;L Dashboard...</div></div>`;
    try {
      const data = await api(`/api/dashboard?${scopeParams()}`);
      const p = data.pnl;
      updatePendingBadges(data.pending_approvals);

      let alertsHtml = '';
      if (STATE.user.permissions.can_approve_justification && data.pending_approvals.justifications > 0) {
        alertsHtml += `
          <div class="info-banner" style="background:#FFFBEB;border-color:#FDE68A;color:#92400E;">
            <span><strong>🔔 ${data.pending_approvals.justifications} Salary Justification Target(s)</strong> awaiting mandatory Super Admin approval (${fmtINR(p.salary_justification_pending)}).</span>
            <button class="btn btn-primary btn-sm" onclick="window._nav('salaries')">Review Approvals →</button>
          </div>`;
      }
      if (STATE.user.permissions.can_approve_profile && data.pending_approvals.profiles > 0) {
        alertsHtml += `
          <div class="info-banner" style="background:#EFF6FF;border-color:#BFDBFE;color:#1E3A8A;">
            <span><strong>👥 ${data.pending_approvals.profiles} New Profile(s)</strong> created by Admin awaiting Super Admin approval.</span>
            <button class="btn btn-primary btn-sm" onclick="window._nav('profiles')">Review Profiles →</button>
          </div>`;
      }

      const netClass = p.manager_net_profit >= 0 ? 'row-profit' : 'row-loss';
      const quickMonths = Array.from(new Set(['2026-09', '2026-10', '2026-11', '2026-12', STATE.month])).sort();
      const monthWiseRows = data.month_wise || [];
      const staffRows = data.staff_breakdown || [];

      const clickRow = (type, label, sub, amt, colorStyle = '') => `
        <tr style="cursor:pointer;" onclick="window._openBreakdown('${type}', '${esc(label)}')">
          <td>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <div>
                <strong>${label}</strong>
                ${sub ? `<div style="font-size:11px;color:#64748B;">${sub}</div>` : ''}
              </div>
              <span class="badge badge-blue" style="font-size:10.5px;">Details ▸</span>
            </div>
          </td>
          <td class="num" style="${colorStyle}"><strong>${fmtINR(amt, 2)}</strong></td>
        </tr>
      `;

      $('mainContent').innerHTML = `
        ${alertsHtml}

        <!-- Month Selector & Quick Dashboard Entries -->
        <div class="card" style="margin-bottom:16px;">
          <div class="card-body" style="padding:12px 16px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <span style="font-size:12px;font-weight:700;color:#475569;margin-right:4px;">📅 Select Month P&amp;L:</span>
              ${quickMonths.map((m) => `
                <button class="btn btn-sm ${m === STATE.month ? 'btn-primary' : 'btn-outline'}" onclick="window._switchMonth('${esc(m)}')">${esc(m)}</button>
              `).join('')}
            </div>
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <button class="btn btn-primary btn-sm" onclick="window._openNewCaseModal()">+ New Loan Case</button>
              <button class="btn btn-soft btn-sm" onclick="window._openExpenseModal(null)">+ Add Expense</button>
              ${STATE.user.permissions.can_manage_salary ? `<button class="btn btn-outline btn-sm" onclick="window._openAddSalaryModal()">+ Salary / Justif.</button>` : ''}
              ${STATE.user.permissions.can_manage_old_adjustments ? `<button class="btn btn-outline btn-sm" onclick="window._openOldAdjModal(null)">+ Old Balance</button>` : ''}
            </div>
          </div>
        </div>

        <!-- KPI Strip -->
        <div class="kpi-grid">
          <div class="kpi-card" style="cursor:pointer;" onclick="window._openBreakdown('revenue', 'Total Bank Billing & Loan Cases')">
            <div class="kpi-label">Total Business (${p.case_count} cases) ▸</div>
            <div class="kpi-value">${fmtCr(p.total_disbursal)}</div>
            <div class="kpi-sub">Bank Billing: <strong style="color:var(--primary);">${fmtINR(p.total_revenue, 2)}</strong></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">${p.manager_payout_pct}% Payout Pool / ${p.company_profit_pct}% Co. Profit</div>
            <div class="kpi-value" style="color:var(--emerald);">${fmtINR(p.payout_pool_90, 2)}</div>
            <div class="kpi-sub">Mandatory ${p.company_profit_pct}% Profit: <strong>${fmtINR(p.company_profit_10, 2)}</strong></div>
          </div>
          <div class="kpi-card" style="cursor:pointer;" onclick="window._openBreakdown('salary', 'Staff Salary & Justification Breakdown')">
            <div class="kpi-label">Employee Salary (${p.salary_emp_count} staff) ▸</div>
            <div class="kpi-value">${fmtINR(p.salary_ctc)}</div>
            <div class="kpi-sub">Justif. Target (Sal × Mult): <strong style="color:var(--indigo);">${fmtINR(p.salary_justification)}</strong> (${p.justification_achieved_pct}%)</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Net Profit (within ${p.manager_payout_pct}% Business Pool)</div>
            <div class="kpi-value" style="color:${p.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(p.manager_net_profit, 2)}</div>
            <div class="kpi-sub">SDSR+NF+PBS: ${fmtINR(p.total_recoveries)} • Old Bal: ${fmtINR(p.old_adjustments)}</div>
          </div>
        </div>

        <div class="two-col">
          <!-- Interactive Clickable P&L Calculation Table -->
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Detailed P&amp;L Statement — ${esc(STATE.month)}</h3>
                <p class="card-sub">Click any row below to inspect full staff / case / expense breakdown</p>
              </div>
              <button class="btn btn-outline btn-sm" onclick="window._exportExcel()">⬇ Excel</button>
            </div>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>Particulars (Click any row for full details)</th><th class="num">Amount (₹)</th></tr></thead>
                <tbody>
                  ${clickRow('revenue', 'Total Bank Billing (Revenue)', `${p.case_count} loan cases • Business: ${fmtCr(p.total_disbursal)}`, p.total_revenue, 'color:var(--primary);')}
                  <tr style="background:#ECFDF5;">
                    <td><strong>Less: Mandatory Company Profit (${p.company_profit_pct}%)</strong></td>
                    <td class="num"><strong style="color:var(--emerald);">${fmtINR(p.company_profit_10, 2)}</strong></td>
                  </tr>
                  <tr class="row-highlight">
                    <td><strong>Available ${p.manager_payout_pct}% Payout Pool (Depends on Business)</strong></td>
                    <td class="num"><strong>${fmtINR(p.payout_pool_90, 2)}</strong></td>
                  </tr>

                  <tr><td colspan="2" style="background:#F8FAFC;font-size:11px;font-weight:700;color:#475569;text-transform:uppercase;">Costs Managed Within ${p.manager_payout_pct}% Pool (Click to Drill Down)</td></tr>
                  ${clickRow('dsa_payout', 'DSA Payout', `Paid: ${fmtINR(p.dsa_paid_amount)} (${p.dsa_paid_count} paid) • Unpaid: ${fmtINR(p.dsa_unpaid_amount)}`, p.dsa_payout)}
                  ${clickRow('salary', `Employee Salary (${p.salary_emp_count} staff)`, `Click to see every staff member's Salary, Justification & Business Contribution`, p.salary_ctc)}
                  ${clickRow('RENT', `Rental Expenses (${p.rent_count})`, 'Click to see branch-wise rent', p.rent)}
                  ${clickRow('OFFICE', `Office Expenses (${p.office_count})`, 'Click to see office expenses', p.office_expenses)}
                  ${clickRow('TRAVELLING', `Travel Expenses (${p.travel_count})`, 'Click to see travel expenses', p.travelling_expenses)}
                  ${clickRow('RENTAL_ADVANCE', `Rent Advance (${p.rental_advance_count})`, 'Click to see rent advances', p.rental_advance)}
                  ${clickRow('OTHER', `Other Expenses (${p.other_count})`, 'Click to see other expenses', p.other_expenses)}
                  ${clickRow('old_adjustments', `Old Balance Adjustments (${p.old_adj_count})`, p.old_adjustment_months ? `From Month: ${p.old_adjustment_months}` : 'Carried forward from prior month', p.old_adjustments, 'color:var(--amber);')}

                  <tr><td colspan="2" style="background:#F8FAFC;font-size:11px;font-weight:700;color:#475569;text-transform:uppercase;">Recoveries — Exact Excel Formats (SDSR, NF, PBS)</td></tr>
                  ${clickRow('SDSR', `SDSR — Short Disbursed & Short Revenue (${p.sdsr_count})`, 'Click for full 21-column SDSR sheet', p.sdsr_retention, 'color:var(--rose);')}
                  ${clickRow('NF', `NF — Not Found Cases (${p.nf_count})`, 'Click for full NF sheet', p.nf_retention, 'color:var(--rose);')}
                  ${clickRow('PBS', `PBS — Paid Before Subvention (${p.pbs_count})`, `DSA Recovery: ${fmtINR(p.pbs_dsa_recovery)} • Click for full PBS sheet`, p.pbs_retention, 'color:var(--rose);')}

                  <tr class="row-highlight">
                    <td><strong>Total Pool Expenses &amp; Recoveries</strong></td>
                    <td class="num"><strong>${fmtINR(p.total_pool_expenses, 2)}</strong></td>
                  </tr>
                  <tr class="${netClass}">
                    <td><strong>Net Profit / Balance (${p.manager_payout_pct}% Pool − Expenses)</strong></td>
                    <td class="num"><strong>${fmtINR(p.manager_net_profit, 2)}</strong></td>
                  </tr>
                  <tr style="cursor:pointer;background:#EEF2FF;" onclick="window._openBreakdown('justification', 'Salary Justification Target (Salary × Multiple)')">
                    <td>
                      <strong>🎯 Salary Justification Business Target (Salary × Multiple)</strong>
                      <div style="font-size:11px;color:#4338CA;">
                        Month: ${esc(p.salary_justification_months || STATE.month)} • Achieved: <strong>${p.justification_achieved_pct}%</strong>
                        ${p.salary_justification_pending > 0 ? ` • Pending Approval: ${fmtINR(p.salary_justification_pending)}` : ''}
                      </div>
                    </td>
                    <td class="num" style="color:var(--indigo);"><strong>${fmtINR(p.salary_justification, 2)}</strong></td>
                  </tr>
                  <tr style="cursor:pointer;background:#F0FDF4;" onclick="window._openBreakdown('incentive_split', 'Employee Incentive Split (Manager vs Company)')">
                    <td>
                      <strong>💼 Employee Incentive Split (After Salary Deduction)</strong>
                      <div style="font-size:11px;color:#166534;">
                        Manager Share: <strong>${fmtINR(p.incentive_manager_share || 0, 2)}</strong> • Company Share: <strong>${fmtINR(p.incentive_company_share || 0, 2)}</strong>
                      </div>
                    </td>
                    <td class="num" style="color:var(--emerald);"><strong>${fmtINR(p.incentive_pool_total || 0, 2)}</strong></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- Right column: Hierarchy Rollup & Month-wise Overview -->
          <div>
            <div class="card">
              <div class="card-header">
                <div>
                  <h3 class="card-title">Manager / Employee Hierarchy Rollup</h3>
                  <p class="card-sub">Click any row to open that person's complete P&amp;L</p>
                </div>
                ${STATE.viewUserId ? `<button class="btn btn-soft btn-sm" onclick="window._setScope('')">← Reset</button>` : ''}
              </div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead>
                    <tr>
                      <th>Name &amp; Role</th>
                      <th class="num">Business</th>
                      <th class="num">90% Pool</th>
                      <th class="num">Net Profit</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${data.team_rollups.length ? data.team_rollups.map((t) => `
                      <tr style="cursor:pointer;" onclick="window._setScope('${t.user_id}')">
                        <td>
                          <strong>${esc(t.full_name)}</strong>
                          <div style="font-size:11px;color:#64748B;">${esc(t.role_label)} • ${t.case_count} cases • Sal: ${fmtINR(t.salary_ctc)}</div>
                        </td>
                        <td class="num">${fmtCr(t.total_disbursal)}</td>
                        <td class="num">${fmtINR(t.payout_pool_90)}</td>
                        <td class="num"><strong style="color:${t.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(t.manager_net_profit)}</strong></td>
                      </tr>
                    `).join('') : `<tr><td colspan="4" style="text-align:center;color:#64748B;padding:20px;">Individual P&amp;L view (no downline)</td></tr>`}
                  </tbody>
                </table>
              </div>
            </div>

            <div class="card">
              <div class="card-header">
                <div>
                  <h3 class="card-title">Month-wise P&amp;L Overview</h3>
                  <p class="card-sub">Click any month to switch and do entries</p>
                </div>
              </div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>Month</th><th class="num">Business</th><th class="num">Expenses</th><th class="num">Net Profit</th></tr></thead>
                  <tbody>
                    ${monthWiseRows.map((mw) => `
                      <tr style="cursor:pointer;${mw.report_month === STATE.month ? 'background:#EFF6FF;' : ''}" onclick="window._switchMonth('${esc(mw.report_month)}')">
                        <td><strong>${esc(mw.report_month)}</strong> <span style="font-size:11px;color:#64748B;">(${mw.case_count})</span></td>
                        <td class="num">${fmtCr(mw.total_disbursal)}</td>
                        <td class="num">${fmtINR(mw.total_branch_expenses + mw.salary_ctc)}</td>
                        <td class="num"><strong style="color:${mw.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(mw.manager_net_profit)}</strong></td>
                      </tr>
                    `).join('') || `<tr><td colspan="4" style="text-align:center;color:#64748B;">No monthly data yet</td></tr>`}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>

        <!-- Detailed Staff-wise Salary, Justification (Salary x Multiple) & Business Contribution Table (#9) -->
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">👥 Staff-wise Salary, Justification Target (Salary × Multiple) &amp; Contribution (${staffRows.length} Staff)</h3>
              <p class="card-sub">Click any staff member to filter dashboard to their P&amp;L • Formula: Required Target = Salary × Justification Multiple</p>
            </div>
            ${STATE.user.permissions.can_manage_salary ? `<button class="btn btn-soft btn-sm" onclick="window._nav('salaries')">Manage Salaries →</button>` : ''}
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Staff Name &amp; Designation</th>
                  <th>Branch / Manager</th>
                  <th class="num">Employee Salary</th>
                  <th class="num">Justification ×</th>
                  <th class="num">Required Target (Sal × Mult)</th>
                  <th class="num">Cases / Business</th>
                  <th class="num">Bank Billing Achieved</th>
                  <th class="num">Surplus Above Salary</th>
                  <th class="num">Incentive (Mgr / Co.)</th>
                  <th>Justification Status</th>
                </tr>
              </thead>
              <tbody>
                ${staffRows.map((st) => `
                  <tr style="${st.user_id ? 'cursor:pointer;' : ''}" ${st.user_id ? `onclick="window._setScope('${st.user_id}')"` : ''}>
                    <td>
                      <strong>${esc(st.employee_name)}</strong>
                      <div style="font-size:11px;color:#64748B;">${esc(st.designation || '-')} • ${esc(st.emp_code || '-')}</div>
                    </td>
                    <td>
                      <div>${esc(st.location || '-')}</div>
                      <div style="font-size:11px;color:#64748B;">${esc(st.mapped_user_name)}</div>
                    </td>
                    <td class="num"><strong>${fmtINR(st.salary_ctc)}</strong></td>
                    <td class="num"><span class="badge badge-indigo">${st.justification_multiple}x</span></td>
                    <td class="num"><strong style="color:var(--indigo);">${fmtINR(st.justification_target)}</strong></td>
                    <td class="num">${st.cases} <span style="color:#64748B;">(${fmtCr(st.business_disbursal)})</span></td>
                    <td class="num"><strong style="color:var(--primary);">${fmtINR(st.bank_billing)}</strong></td>
                    <td class="num"><strong style="color:var(--emerald);">${fmtINR(st.surplus_above_salary || 0)}</strong></td>
                    <td class="num">
                      ${(st.incentive_manager_amt > 0 || st.incentive_company_amt > 0)
                        ? `<div style="font-size:11px;">Mgr: <strong style="color:var(--primary);">${fmtINR(st.incentive_manager_amt)}</strong> (${st.incentive_manager_pct}%)</div>
                           <div style="font-size:11px;">Co: <strong style="color:var(--emerald);">${fmtINR(st.incentive_company_amt)}</strong> (${st.incentive_company_pct}%)</div>`
                        : '<span style="color:#94A3B8;font-size:11px;">Not set</span>'}
                    </td>
                    <td>
                      ${st.justification_target > 0
                        ? `<span class="badge ${st.is_justified ? 'badge-emerald' : 'badge-rose'}">${st.is_justified ? '✅ Justified' : '⚠ Shortfall'} (${st.achieved_pct}%)</span>`
                        : '<span class="badge badge-slate">No Target</span>'}
                    </td>
                  </tr>
                `).join('') || `<tr><td colspan="10" style="text-align:center;color:#64748B;padding:20px;">No staff salary records for ${esc(STATE.month)}.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // Clickable Breakdown Modal for ANY Dashboard P&L Row (#9)
  async function openBreakdownModal(type, title) {
    openModal(`${title} — ${STATE.month}`, `<div style="text-align:center;padding:24px;color:#64748B;">Loading breakdown...</div>`, `<button class="btn btn-outline" onclick="window._closeModal()">Close</button>`, true);
    try {
      const res = await api(`/api/dashboard/breakdown?${scopeParams()}&type=${encodeURIComponent(type)}`);
      const rows = res.rows || [];
      let body = '';

      if (!rows.length) {
        body = `<div style="text-align:center;padding:24px;color:#64748B;">No individual records found for this item in ${esc(STATE.month)}.</div>`;
      } else if (type === 'revenue' || type === 'dsa_payout') {
        const totDisb = rows.reduce((s, r) => s + Number(r.disbursal_amount || 0), 0);
        const totBill = rows.reduce((s, r) => s + Number(r.total_billing || 0), 0);
        const totDsa = rows.reduce((s, r) => s + Number(r.dsa_amount || 0), 0);
        body = `
          <div class="info-banner" style="margin-bottom:12px;">
            <span><strong>${rows.length} Loan Cases</strong> • Total Business: <strong>${fmtINR(totDisb)}</strong> • Bank Billing: <strong>${fmtINR(totBill, 2)}</strong> • DSA Payout: <strong>${fmtINR(totDsa, 2)}</strong></span>
          </div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Customer &amp; App</th><th>Owner</th><th>Bank &amp; Product</th><th class="num">Loan Amt</th><th class="num">Bill % / Amt</th><th>DSA</th><th class="num">DSA % / Amt</th><th>Pay Status</th></tr></thead>
            <tbody>
              ${rows.map((c) => `
                <tr>
                  <td><strong>${esc(c.customer_name)}</strong><div style="font-size:10.5px;color:#64748B;">${esc(c.application_number || '-')}</div></td>
                  <td>${esc(c.owner_name || c.head_manager || '-')}</td>
                  <td>${esc(c.bank_name)} <span class="badge badge-blue">${esc(c.product)}</span></td>
                  <td class="num">${fmtINR(c.disbursal_amount)}</td>
                  <td class="num"><strong>${fmtINR(c.total_billing, 2)}</strong> (${c.bank_payout_pct}%)</td>
                  <td>${esc(c.dsa_name || 'Self')}</td>
                  <td class="num"><strong>${fmtINR(c.dsa_amount, 2)}</strong> (${c.dsa_payout_pct}%)</td>
                  <td><span class="badge ${c.payment_status === 'Paid' ? 'badge-emerald' : 'badge-amber'}">${esc(c.payment_status)}</span></td>
                </tr>
              `).join('')}
            </tbody>
          </table></div>`;
      } else if (type === 'salary' || type === 'justification' || type === 'incentive_split') {
        const totSal = rows.reduce((s, r) => s + Number(r.salary_ctc || 0), 0);
        const totTarget = rows.reduce((s, r) => s + Number(r.justification_target || 0), 0);
        const totBill = rows.reduce((s, r) => s + Number(r.bank_billing || 0), 0);
        const totMgrInc = rows.reduce((s, r) => s + Number(r.incentive_manager_amt || 0), 0);
        const totCompInc = rows.reduce((s, r) => s + Number(r.incentive_company_amt || 0), 0);
        body = `
          <div class="info-banner" style="margin-bottom:12px;">
            <span><strong>${rows.length} Staff</strong> • Salary Deduction: <strong>${fmtINR(totSal)}</strong> • Required Target: <strong>${fmtINR(totTarget)}</strong> • Billing: <strong>${fmtINR(totBill)}</strong> • Incentive Split — Manager: <strong style="color:var(--primary);">${fmtINR(totMgrInc)}</strong> / Company: <strong style="color:var(--emerald);">${fmtINR(totCompInc)}</strong></span>
          </div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Employee</th><th>Branch</th><th class="num">Salary (₹)</th><th class="num">Mult / Target</th><th class="num">Billing / Surplus</th><th class="num">Incentive (Mgr / Co.)</th><th>Approval</th><th>Result</th></tr></thead>
            <tbody>
              ${rows.map((st) => `
                <tr>
                  <td><strong>${esc(st.employee_name)}</strong><div style="font-size:10.5px;color:#64748B;">${esc(st.emp_code || '-')}</div></td>
                  <td>${esc(st.location || '-')}</td>
                  <td class="num"><strong>${fmtINR(st.salary_ctc)}</strong></td>
                  <td class="num"><span class="badge badge-indigo">${st.justification_multiple}x</span><div style="font-weight:700;color:var(--indigo);">${fmtINR(st.justification_target)}</div></td>
                  <td class="num"><strong style="color:var(--primary);">${fmtINR(st.bank_billing)}</strong><div style="font-size:10.5px;color:#059669;">Surplus: ${fmtINR(st.surplus_above_salary || 0)}</div></td>
                  <td class="num">
                    ${(st.incentive_manager_amt > 0 || st.incentive_company_amt > 0)
                      ? `<div style="font-size:11px;">Mgr: <strong>${fmtINR(st.incentive_manager_amt)}</strong> (${st.incentive_manager_pct}%)</div><div style="font-size:11px;color:#059669;">Co: <strong>${fmtINR(st.incentive_company_amt)}</strong> (${st.incentive_company_pct}%)</div>`
                      : '<span style="color:#94A3B8;font-size:11px;">-</span>'}
                  </td>
                  <td><span class="badge ${st.justification_approval_status === 'APPROVED' ? 'badge-emerald' : 'badge-amber'}">${esc(st.justification_approval_status)}</span></td>
                  <td>${st.justification_target > 0 ? `<span class="badge ${st.is_justified ? 'badge-emerald' : 'badge-rose'}">${st.is_justified ? 'Justified' : 'Shortfall'} (${st.achieved_pct}%)</span>` : '-'}</td>
                </tr>
              `).join('')}
            </tbody>
          </table></div>`;
      } else if (EXPENSE_LABELS[type]) {
        const tot = rows.reduce((s, r) => s + Number(r.amount || 0), 0);
        body = `
          <div class="info-banner" style="margin-bottom:12px;"><span><strong>${rows.length} ${EXPENSE_LABELS[type]}</strong> • Total: <strong>${fmtINR(tot, 2)}</strong></span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Month</th><th>Manager</th><th>Location</th><th>Owner / Vendor</th><th>Description</th><th class="num">Amount (₹)</th></tr></thead>
            <tbody>
              ${rows.map((e) => `
                <tr><td>${esc(e.report_month)}</td><td><strong>${esc(e.owner_name || e.manager_name)}</strong></td><td>${esc(e.location || '-')}</td><td>${esc(e.party_or_owner || '-')}</td><td>${esc(e.description || '-')}</td><td class="num"><strong>${fmtINR(e.amount, 2)}</strong></td></tr>
              `).join('')}
            </tbody>
          </table></div>`;
      } else if (type === 'old_adjustments') {
        const tot = rows.reduce((s, r) => s + Number(r.amount || 0), 0);
        body = `
          <div class="info-banner" style="margin-bottom:12px;"><span><strong>${rows.length} Old Balance Adjustments</strong> • Total: <strong>${fmtINR(tot, 2)}</strong></span></div>
          <div class="table-wrap"><table class="data-table">
            <thead><tr><th>Manager</th><th>From Month</th><th>Remarks</th><th class="num">Amount (₹)</th></tr></thead>
            <tbody>
              ${rows.map((o) => `<tr><td><strong>${esc(o.owner_name || o.manager_name)}</strong></td><td>${esc(o.from_month || '-')}</td><td>${esc(o.remarks || '-')}</td><td class="num"><strong>${fmtINR(o.amount, 2)}</strong></td></tr>`).join('')}
            </tbody>
          </table></div>`;
      } else {
        body = buildRecoveryTableHtml(type, rows, false);
      }

      $('modalBody').innerHTML = body;
    } catch (err) {
      $('modalBody').innerHTML = `<div class="warn-banner">${esc(err.message)}</div>`;
    }
  }

  // ==================== 2. MANAGER-WISE & MONTH-WISE REPORTS ====================
  async function renderReports() {
    const t = STATE.reportTab;
    $('mainContent').innerHTML = `
      <div class="card">
        <div class="tabs">
          <button class="tab-btn ${t === 'manager' ? 'active' : ''}" onclick="window._setReportTab('manager')">Manager-wise Report (${esc(STATE.month)})</button>
          <button class="tab-btn ${t === 'month' ? 'active' : ''}" onclick="window._setReportTab('month')">Month-wise Report (All Months)</button>
        </div>
        ${t === 'manager' ? `
          <div class="filter-bar">
            <select id="repRoleFilter" class="select input-compact">
              <option value="">All Hierarchy Levels</option>
              <option value="SR_VERTICAL_HEAD">Senior Vertical Head</option>
              <option value="VERTICAL_HEAD">Vertical Head</option>
              <option value="SOUTH_VERTICAL_HEAD">South Vertical Head</option>
              <option value="HEAD_PNL_MANAGER">Head P&amp;L Manager</option>
              <option value="PNL_MANAGER">P&amp;L Manager / Branch Manager</option>
              <option value="EMPLOYEE">Employee</option>
            </select>
            <button class="btn btn-outline btn-sm" onclick="window._exportExcel()">⬇ Export Excel</button>
          </div>` : ''}
        <div class="table-wrap" id="reportTableWrap"><div style="padding:24px;text-align:center;color:#64748B;">Loading report...</div></div>
      </div>
    `;

    const loadManagerReport = async () => {
      const rf = $('repRoleFilter') ? $('repRoleFilter').value : '';
      const rows = await api(`/api/reports/manager-wise?month=${encodeURIComponent(STATE.month)}&role=${encodeURIComponent(rf)}`);
      const isAdmin = STATE.user.permissions.can_manage_old_adjustments;
      $('reportTableWrap').innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Name &amp; Role</th>
              <th class="num">Business</th>
              <th class="num">Billing</th>
              <th class="num">10% Profit</th>
              <th class="num">90% Pool</th>
              <th class="num">DSA Payout</th>
              <th class="num">Salary</th>
              <th class="num">Justif. Target</th>
              <th class="num">Expenses</th>
              <th class="num">Old Bal</th>
              <th class="num">SDSR</th>
              <th class="num">NF</th>
              <th class="num">PBS</th>
              <th class="num">Net Profit</th>
              ${isAdmin ? '<th>Carry Fwd</th>' : ''}
            </tr>
          </thead>
          <tbody>
            ${rows.map((m) => `
              <tr>
                <td>
                  <a href="javascript:void(0)" onclick="window._setScope('${m.user_id}')" style="color:var(--primary);font-weight:700;text-decoration:none;">${esc(m.full_name)}</a>
                  <div style="font-size:10.5px;color:#64748B;">${esc(m.role_label)} • ${m.case_count} cases</div>
                </td>
                <td class="num">${fmtCr(m.total_disbursal)}</td>
                <td class="num">${fmtINR(m.total_revenue)}</td>
                <td class="num" style="color:var(--emerald);">${fmtINR(m.company_profit_10)}</td>
                <td class="num">${fmtINR(m.payout_pool_90)}</td>
                <td class="num">${fmtINR(m.dsa_payout)}</td>
                <td class="num"><strong>${fmtINR(m.salary_ctc)}</strong></td>
                <td class="num" style="color:var(--indigo);">${fmtINR(m.salary_justification)}</td>
                <td class="num">${fmtINR(m.total_branch_expenses)}</td>
                <td class="num" style="color:var(--amber);">${fmtINR(m.old_adjustments)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.sdsr_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.nf_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.pbs_retention)}</td>
                <td class="num"><strong style="color:${m.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(m.manager_net_profit)}</strong></td>
                ${isAdmin ? `<td>${m.manager_net_profit < 0 ? `<button class="btn btn-soft btn-sm" onclick="window._carryForward(${m.user_id}, '${esc(m.full_name)}', ${Math.abs(m.manager_net_profit).toFixed(2)})">→ Next Mo</button>` : '-'}</td>` : ''}
              </tr>
            `).join('') || `<tr><td colspan="15" style="text-align:center;color:#64748B;padding:24px;">No records found.</td></tr>`}
          </tbody>
        </table>
      `;
    };

    const loadMonthReport = async () => {
      const rows = await api(`/api/reports/month-wise?${STATE.viewUserId ? 'view_user_id=' + STATE.viewUserId : ''}`);
      $('reportTableWrap').innerHTML = `
        <table class="data-table">
          <thead>
            <tr>
              <th>Month</th>
              <th class="num">Cases</th>
              <th class="num">Business</th>
              <th class="num">Bank Billing</th>
              <th class="num">10% Co. Profit</th>
              <th class="num">DSA Payout</th>
              <th class="num">Salary</th>
              <th class="num">Justif. Target</th>
              <th class="num">Branch Exp.</th>
              <th class="num">Old Bal</th>
              <th class="num">SDSR</th>
              <th class="num">NF</th>
              <th class="num">PBS</th>
              <th class="num">Net Profit</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map((m) => `
              <tr style="cursor:pointer;" onclick="window._switchMonth('${esc(m.report_month)}')">
                <td><strong>${esc(m.report_month)}</strong></td>
                <td class="num">${m.case_count}</td>
                <td class="num">${fmtCr(m.total_disbursal)}</td>
                <td class="num">${fmtINR(m.total_revenue)}</td>
                <td class="num" style="color:var(--emerald);">${fmtINR(m.company_profit_10)}</td>
                <td class="num">${fmtINR(m.dsa_payout)}</td>
                <td class="num"><strong>${fmtINR(m.salary_ctc)}</strong></td>
                <td class="num" style="color:var(--indigo);">${fmtINR(m.salary_justification)}</td>
                <td class="num">${fmtINR(m.total_branch_expenses)}</td>
                <td class="num" style="color:var(--amber);">${fmtINR(m.old_adjustments)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.sdsr_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.nf_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.pbs_retention)}</td>
                <td class="num"><strong style="color:${m.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(m.manager_net_profit)}</strong></td>
              </tr>
            `).join('') || `<tr><td colspan="14" style="text-align:center;color:#64748B;padding:24px;">No monthly data found.</td></tr>`}
          </tbody>
        </table>
      `;
    };

    if (t === 'manager') {
      $('repRoleFilter').addEventListener('change', loadManagerReport);
      loadManagerReport();
    } else {
      loadMonthReport();
    }
  }

  // ==================== 3. P&L LOAN CASES (PAID HARD LOCK #5 + NO FIXED DEFAULTS #7) ====================
  let cachedCases = [];

  async function renderCases() {
    const isAdmin = STATE.user.permissions.can_full_edit;
    const canPay = STATE.user.permissions.can_update_dsa_payment;

    $('mainContent').innerHTML = `
      <div class="info-banner" style="background:${isAdmin ? '#ECFDF5' : '#EFF6FF'};border-color:${isAdmin ? '#A7F3D0' : '#BFDBFE'};color:${isAdmin ? '#065F46' : '#1E3A8A'};">
        <span>
          ${isAdmin
            ? '🛡️ <strong>Admin / Super Admin:</strong> Full edit &amp; DSA Payment update (Paid / UTR / Date / Paid Amt). Once Paid, case is locked for Employees &amp; P&amp;L Managers.'
            : '✏️ <strong>Manual Entry Rules:</strong> You can <strong>Select, Edit &amp; Delete</strong> your Unpaid cases. Once Admin marks DSA payout as <strong>Paid</strong>, that entry is permanently locked.'}
        </span>
        <div class="bulk-action-bar">
          <button class="btn btn-danger btn-sm hidden" id="casesBulkDelBtn">🗑 Delete Selected</button>
          <button class="btn btn-primary btn-sm" onclick="window._openNewCaseModal()">+ Enter New Loan Case</button>
        </div>
      </div>

      <div class="card">
        <div class="filter-bar">
          <input id="caseSearch" class="input input-compact" style="flex:1;min-width:180px;" placeholder="Search customer, app no, bank, DSA, UTR..." />
          <select id="caseProdFilter" class="select input-compact">
            <option value="">All Products</option>
            ${STATE.products.map((p) => `<option value="${esc(p.product_code)}">${esc(p.product_code)}</option>`).join('')}
          </select>
          <select id="casePayFilter" class="select input-compact">
            <option value="">All Payment Status</option>
            <option value="Paid">Paid</option>
            <option value="Unpaid">Unpaid</option>
          </select>
          <span id="caseCountBadge" class="badge badge-slate">Loading...</span>
        </div>

        <div class="table-wrap desktop-table">
          <table class="data-table">
            <thead>
              <tr>
                <th style="width:36px;"><input type="checkbox" id="casesSelectAll" class="row-check" title="Select all editable cases" /></th>
                <th>#</th>
                <th>Customer, App &amp; Month</th>
                <th>Bank &amp; Product</th>
                <th class="num">Loan Amt</th>
                <th class="num">Bill % / Amt</th>
                <th>DSA &amp; Payout</th>
                <th>DSA Payment (UTR / Date)</th>
                <th>Tracking</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody id="casesTbody"></tbody>
          </table>
        </div>
        <div id="casesMobileCards" class="mobile-cards"></div>
      </div>
    `;

    const loadList = async () => {
      const p = new URLSearchParams({ month: STATE.month });
      if (STATE.viewUserId) p.set('view_user_id', STATE.viewUserId);
      const q = $('caseSearch').value.trim();
      if (q) p.set('q', q);
      if ($('caseProdFilter').value) p.set('product', $('caseProdFilter').value);
      if ($('casePayFilter').value) p.set('payment_status', $('casePayFilter').value);

      cachedCases = await api(`/api/cases?${p.toString()}`);
      $('caseCountBadge').textContent = `${cachedCases.length} cases`;

      if (!cachedCases.length) {
        $('casesTbody').innerHTML = `<tr><td colspan="10" style="text-align:center;color:#64748B;padding:24px;">No cases found for ${esc(STATE.month)}.</td></tr>`;
        $('casesMobileCards').innerHTML = `<div style="text-align:center;color:#64748B;padding:24px;">No cases found.</div>`;
        $('casesBulkDelBtn')?.classList.add('hidden');
        return;
      }

      $('casesTbody').innerHTML = cachedCases.map((c, idx) => {
        const isPaid = c.payment_status === 'Paid';
        const canTouch = isAdmin || !isPaid;
        // RULE #5: Once DSA payout is Paid, DO NOT give edit/delete option to Employee or P&L Manager!
        const actionHtml = isAdmin
          ? `<div style="display:flex;gap:4px;flex-wrap:wrap;">
               <button class="btn btn-soft btn-sm" onclick="window._openEditCaseModal(${c.id})">Edit</button>
               <button class="btn btn-outline btn-sm" onclick="window._openDsaPaymentModal(${c.id})">💳 Pay</button>
               <button class="btn btn-danger btn-sm" onclick="window._deleteCase(${c.id})">✕</button>
             </div>`
          : (isPaid
              ? `<span class="badge badge-emerald">🔒 Paid &amp; Locked</span>`
              : `<div style="display:flex;gap:4px;flex-wrap:wrap;">
                   <button class="btn btn-soft btn-sm" onclick="window._openEditCaseModal(${c.id})">Edit</button>
                   <button class="btn btn-danger btn-sm" onclick="window._deleteCase(${c.id})">✕</button>
                 </div>`);

        return `
          <tr>
            <td><input type="checkbox" class="row-check case-row-chk" value="${c.id}" ${canTouch ? '' : 'disabled title="Paid & Locked"'} /></td>
            <td>${idx + 1}</td>
            <td>
              <strong>${esc(c.customer_name)}</strong>
              <div style="font-size:11px;color:#64748B;">${esc(c.application_number || '-')} • <strong>${esc(c.report_month)}</strong> • ${esc(c.owner_name || c.head_manager)}</div>
            </td>
            <td>
              <div style="font-weight:600;max-width:170px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(c.bank_name)}">${esc(c.bank_name)}</div>
              <div style="font-size:11px;color:#64748B;"><span class="badge badge-blue" style="padding:1px 6px;">${esc(c.product)}</span> ${esc(c.bank_code || '')}</div>
            </td>
            <td class="num"><strong>${fmtINR(c.disbursal_amount)}</strong></td>
            <td class="num">
              <div style="color:var(--primary);font-weight:700;">${fmtINR(c.total_billing, 2)}</div>
              <div style="font-size:11px;color:#64748B;">${Number(c.bank_payout_pct).toFixed(2)}%</div>
            </td>
            <td>
              ${c.sourcing_type === 'Self'
                ? '<span class="badge badge-emerald">Self</span>'
                : `<div style="font-weight:600;max-width:155px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(c.dsa_name)}">${esc(c.dsa_name || '-')}</div>
                   <div style="font-size:11px;color:#64748B;">${esc(c.dsa_code || '')} • <strong>${fmtINR(c.dsa_amount, 2)}</strong> (${Number(c.dsa_payout_pct).toFixed(2)}%)</div>`}
            </td>
            <td>
              ${isPaid
                ? `<span class="badge badge-emerald">Paid ${fmtINR(c.paid_amount, 2)}</span>
                   <div style="font-size:10.5px;color:#475569;">UTR: <strong>${esc(c.utr_number)}</strong><br/>Date: ${esc(c.payment_date)}</div>`
                : `<span class="badge badge-amber">Unpaid</span>`}
            </td>
            <td>${trackHtml(c)}</td>
            <td>${actionHtml}</td>
          </tr>
        `;
      }).join('');

      wireRowSelection('casesSelectAll', 'case-row-chk', 'casesBulkDelBtn', async (ids) => {
        try {
          const res = await api('/api/cases/bulk-delete', { method: 'POST', body: { ids } });
          toast(`Deleted ${res.deleted} case(s).`, 'success');
          loadList();
        } catch (err) { toast(err.message, 'error'); }
      });

      $('casesMobileCards').innerHTML = cachedCases.slice(0, 120).map((c) => {
        const isPaid = c.payment_status === 'Paid';
        return `
          <div class="m-card">
            <div class="m-card-top">
              <div><strong>${esc(c.customer_name)}</strong><div style="font-size:11.5px;color:#64748B;">${esc(c.bank_name)} • ${esc(c.product)} • ${esc(c.report_month)}</div></div>
              <span class="badge ${isPaid ? 'badge-emerald' : 'badge-amber'}">${esc(c.payment_status)}</span>
            </div>
            <div class="m-card-grid">
              <div><span>Loan Amount</span><strong>${fmtINR(c.disbursal_amount)}</strong></div>
              <div><span>Billing (${Number(c.bank_payout_pct).toFixed(2)}%)</span><strong style="color:var(--primary);">${fmtINR(c.total_billing, 2)}</strong></div>
              <div><span>DSA (${esc(c.dsa_code || '-')})</span><strong>${esc(c.dsa_name || 'Self')}</strong></div>
              <div><span>DSA Payout</span><strong>${fmtINR(c.dsa_amount, 2)}</strong></div>
            </div>
            ${isPaid ? `<div style="font-size:11px;color:#059669;margin-bottom:6px;">UTR: ${esc(c.utr_number)} • Date: ${esc(c.payment_date)} • Paid: ${fmtINR(c.paid_amount, 2)}</div>` : ''}
            <div style="display:flex;gap:6px;justify-content:flex-end;">
              ${isAdmin
                ? `<button class="btn btn-soft btn-sm" onclick="window._openEditCaseModal(${c.id})">Edit</button><button class="btn btn-outline btn-sm" onclick="window._openDsaPaymentModal(${c.id})">💳 Pay DSA</button><button class="btn btn-danger btn-sm" onclick="window._deleteCase(${c.id})">✕</button>`
                : (isPaid ? `<span class="badge badge-emerald">🔒 Paid &amp; Locked</span>` : `<button class="btn btn-soft btn-sm" onclick="window._openEditCaseModal(${c.id})">Edit</button><button class="btn btn-danger btn-sm" onclick="window._deleteCase(${c.id})">✕</button>`)}
            </div>
          </div>
        `;
      }).join('');
    };

    let timer;
    $('caseSearch').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(loadList, 200); });
    $('caseProdFilter').addEventListener('change', loadList);
    $('casePayFilter').addEventListener('change', loadList);
    loadList();
  }

  function dsaOptionsHtml() {
    return `<datalist id="dsaDatalist">` +
      STATE.dsas.map((d) => `<option value="${esc(d.dsa_name)}">${esc(d.dsa_name)} (${esc(d.dsa_code)})</option>`).join('') +
      `</datalist>`;
  }

  function bankOptionsHtml() {
    return `<datalist id="bankDatalist">` +
      STATE.banks.map((b) => `<option value="${esc(b.bank_name)}">${esc(b.bank_name)} (${esc(b.bank_code)})</option>`).join('') +
      `</datalist>`;
  }

  function wireCaseCalcHelpers(prefix) {
    const disbEl = $(`${prefix}_disb`);
    const billPctEl = $(`${prefix}_billpct`);
    const dsaPctEl = $(`${prefix}_dsapct`);
    const srcEl = $(`${prefix}_src`);
    const dsaNameEl = $(`${prefix}_dsaname`);
    const dsaCodeEl = $(`${prefix}_dsacode`);
    const previewEl = $(`${prefix}_preview`);

    const recalc = () => {
      const disb = parseFloat(disbEl?.value || 0);
      const bp = parseFloat(billPctEl?.value || 0);
      const isSelf = srcEl && srcEl.value === 'Self';
      if (isSelf) {
        if (dsaPctEl) { dsaPctEl.value = 0; dsaPctEl.disabled = true; }
        if (dsaNameEl) dsaNameEl.disabled = true;
        if (dsaCodeEl) dsaCodeEl.disabled = true;
      } else {
        if (dsaPctEl) dsaPctEl.disabled = false;
        if (dsaNameEl) dsaNameEl.disabled = false;
        if (dsaCodeEl) dsaCodeEl.disabled = false;
      }
      const dp = isSelf ? 0 : parseFloat(dsaPctEl?.value || 0);
      const billAmt = disb * bp / 100;
      const dsaAmt = disb * dp / 100;
      const co10 = billAmt * 0.10;
      const pool90 = billAmt * 0.90;
      if (previewEl) {
        previewEl.innerHTML = `
          <div><span>Bank Billing</span><strong style="color:var(--primary);">${fmtINR(billAmt, 2)}</strong></div>
          <div><span>10% Co. Profit / 90% Pool</span><strong style="color:var(--emerald);">${fmtINR(co10, 2)} / ${fmtINR(pool90, 2)}</strong></div>
          <div><span>DSA Payout</span><strong>${fmtINR(dsaAmt, 2)}</strong></div>
        `;
      }
    };

    [disbEl, billPctEl, dsaPctEl, srcEl].forEach((el) => el && el.addEventListener('input', recalc));
    if (srcEl) srcEl.addEventListener('change', recalc);
    if (dsaNameEl) {
      dsaNameEl.addEventListener('change', () => {
        const match = STATE.dsas.find((d) => d.dsa_name.toLowerCase() === dsaNameEl.value.trim().toLowerCase());
        if (match && dsaCodeEl && match.dsa_code) {
          dsaCodeEl.value = match.dsa_code;
        }
        recalc();
      });
    }
    recalc();
  }

  function openNewCaseModal() {
    const ownerSelect = STATE.user.role !== 'EMPLOYEE' && STATE.visibleUsers.length > 0 ? `
      <div class="form-group">
        <label class="form-label">Case Owner (Manager / Employee)</label>
        <select id="nc_owner" class="select">
          ${STATE.visibleUsers.map((vu) => `<option value="${vu.id}" ${vu.id === STATE.user.id ? 'selected' : ''}>${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}
        </select>
      </div>` : '';

    // RULE #7 & #8: NO hardcoded default bank payout % or DSA payout % — employee sets it themselves!
    openModal(
      'Enter New P&L Loan Case',
      `
        ${bankOptionsHtml()}${dsaOptionsHtml()}
        <form id="newCaseForm">
          <div class="form-grid-3">
            <div class="form-group"><label class="form-label">Loan Case Month *</label><input id="nc_month" class="input" type="month" value="${esc(STATE.month)}" required /></div>
            <div class="form-group"><label class="form-label">Customer / Applicant Name *</label><input id="nc_cust" class="input" required placeholder="Full applicant name" /></div>
            <div class="form-group"><label class="form-label">Application Number</label><input id="nc_appno" class="input" placeholder="Loan / App ID" /></div>
          </div>
          <div class="form-grid-3">
            <div class="form-group"><label class="form-label">Bank Name *</label><input id="nc_bank" class="input" list="bankDatalist" required placeholder="Select Bank" /></div>
            <div class="form-group">
              <label class="form-label">Product *</label>
              <select id="nc_prod" class="select" required>
                <option value="">-- Select Product --</option>
                ${STATE.products.map((p) => `<option value="${esc(p.product_code)}">${esc(p.product_code)} — ${esc(p.product_name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-group"><label class="form-label">Location</label><input id="nc_loc" class="input" value="${esc(STATE.user.location || '')}" placeholder="e.g. TS / AP" /></div>
          </div>
          <div class="form-grid-3">
            <div class="form-group"><label class="form-label">Loan Amount (₹) *</label><input id="nc_disb" class="input" type="number" step="0.01" min="1" required placeholder="Enter loan amount" /></div>
            <div class="form-group"><label class="form-label">Bank Payout % (Set by Employee) *</label><input id="nc_billpct" class="input" type="number" step="0.0001" min="0" required placeholder="Enter Bank Payout %" /></div>
            <div class="form-group">
              <label class="form-label">Sourcing Type</label>
              <select id="nc_src" class="select">
                <option value="Referral">Referral (DSA)</option>
                <option value="Self">Self (Direct)</option>
              </select>
            </div>
          </div>
          <div class="form-grid-3">
            <div class="form-group"><label class="form-label">DSA Name <button type="button" class="btn btn-soft btn-sm" style="padding:2px 7px;font-size:11px;" onclick="window._openQuickAddDsa('nc')">+ New DSA</button></label><input id="nc_dsaname" class="input" list="dsaDatalist" placeholder="Type or select DSA" /></div>
            <div class="form-group"><label class="form-label">DSA Code</label><input id="nc_dsacode" class="input" placeholder="e.g. RK030050" /></div>
            <div class="form-group"><label class="form-label">DSA Payout %</label><input id="nc_dsapct" class="input" type="number" step="0.0001" min="0" placeholder="Enter DSA Payout %" /></div>
          </div>
          ${ownerSelect}
          <div id="nc_preview" style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;padding:12px;text-align:center;"></div>
        </form>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveNewCaseBtn">Save Loan Case</button>`
    );

    wireCaseCalcHelpers('nc');
    $('saveNewCaseBtn').addEventListener('click', async () => {
      try {
        const chosenMonth = $('nc_month').value || STATE.month;
        await api('/api/cases', {
          method: 'POST',
          body: {
            report_month: chosenMonth,
            customer_name: $('nc_cust').value,
            application_number: $('nc_appno').value,
            bank_name: $('nc_bank').value,
            product: $('nc_prod').value,
            location: $('nc_loc').value,
            disbursal_amount: $('nc_disb').value,
            bank_payout_pct: $('nc_billpct').value,
            sourcing_type: $('nc_src').value,
            dsa_name: $('nc_dsaname').value,
            dsa_code: $('nc_dsacode').value,
            dsa_payout_pct: $('nc_dsapct').value,
            owner_user_id: $('nc_owner') ? $('nc_owner').value : STATE.user.id,
          },
        });
        closeModal();
        if (chosenMonth !== STATE.month) { STATE.month = chosenMonth; $('monthPicker').value = chosenMonth; }
        toast(`Loan case saved for ${chosenMonth}!`, 'success');
        navigate(STATE.currentView);
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  function openEditCaseModal(caseId) {
    const c = cachedCases.find((x) => x.id === caseId);
    if (!c) return;
    const isAdmin = STATE.user.permissions.can_full_edit;
    if (!isAdmin && c.payment_status === 'Paid') {
      toast('DSA payout is already Paid — locked for Employees & P&L Managers.', 'error');
      return;
    }

    openModal(
      isAdmin ? `Admin Edit Loan Case — #${c.id}` : `Edit Unpaid Loan Case — #${c.id}`,
      `
        ${bankOptionsHtml()}${dsaOptionsHtml()}
        <form id="editCaseForm">
          <div class="form-grid-3">
            <div class="form-group"><label class="form-label">Loan Month *</label><input id="ec_month" class="input" type="month" value="${esc(c.report_month)}" /></div>
            <div class="form-group"><label class="form-label">Customer Name *</label><input id="ec_cust" class="input" value="${esc(c.customer_name)}" /></div>
            <div class="form-group"><label class="form-label">Application No</label><input id="ec_appno" class="input" value="${esc(c.application_number)}" /></div>
          </div>
          <div class="form-grid-3">
            <div class="form-group"><label class="form-label">Bank Name *</label><input id="ec_bank" class="input" list="bankDatalist" value="${esc(c.bank_name)}" /></div>
            <div class="form-group">
              <label class="form-label">Product *</label>
              <select id="ec_prod" class="select">
                ${STATE.products.map((p) => `<option value="${esc(p.product_code)}" ${c.product === p.product_code ? 'selected' : ''}>${esc(p.product_code)} — ${esc(p.product_name)}</option>`).join('')}
                ${!STATE.products.some((p) => p.product_code === c.product) ? `<option value="${esc(c.product)}" selected>${esc(c.product)}</option>` : ''}
              </select>
            </div>
            <div class="form-group"><label class="form-label">Sourcing Type</label><select id="ec_src" class="select"><option value="Referral" ${c.sourcing_type === 'Referral' ? 'selected' : ''}>Referral</option><option value="Self" ${c.sourcing_type === 'Self' ? 'selected' : ''}>Self</option></select></div>
          </div>
          <div style="border:1.5px solid var(--primary-border);background:#F8FAFF;border-radius:12px;padding:14px;margin-bottom:14px;">
            <div style="font-size:12px;font-weight:700;color:var(--primary);margin-bottom:10px;">✏️ Payout &amp; DSA Details</div>
            <div class="form-grid-3">
              <div class="form-group"><label class="form-label">Loan Amount (₹)</label><input id="ec_disb" class="input" type="number" step="0.01" value="${c.disbursal_amount}" /></div>
              <div class="form-group"><label class="form-label">Bank Payout %</label><input id="ec_billpct" class="input" type="number" step="0.0001" value="${c.bank_payout_pct}" /></div>
              <div class="form-group"><label class="form-label">DSA Payout %</label><input id="ec_dsapct" class="input" type="number" step="0.0001" value="${c.dsa_payout_pct}" /></div>
            </div>
            <div class="form-grid">
              <div class="form-group"><label class="form-label">DSA Name</label><input id="ec_dsaname" class="input" list="dsaDatalist" value="${esc(c.dsa_name)}" /></div>
              <div class="form-group"><label class="form-label">DSA Code</label><input id="ec_dsacode" class="input" value="${esc(c.dsa_code)}" /></div>
            </div>
          </div>
          <div class="form-grid">
            <div class="form-group"><label class="form-label">Remarks</label><input id="ec_erp" class="input" value="${esc(c.erp_remarks)}" /></div>
            <div class="form-group"><label class="form-label">Change Reason (Audit Log)</label><input id="ec_reason" class="input" placeholder="Optional note" /></div>
          </div>
          <div id="ec_preview" style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;padding:12px;text-align:center;"></div>
        </form>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveEditCaseBtn">Save Changes</button>`
    );

    wireCaseCalcHelpers('ec');
    $('saveEditCaseBtn').addEventListener('click', async () => {
      try {
        const payload = {
          report_month: $('ec_month').value,
          customer_name: $('ec_cust').value,
          application_number: $('ec_appno').value,
          bank_name: $('ec_bank').value,
          product: $('ec_prod').value,
          sourcing_type: $('ec_src').value,
          disbursal_amount: $('ec_disb').value,
          bank_payout_pct: $('ec_billpct').value,
          dsa_name: $('ec_dsaname').value,
          dsa_code: $('ec_dsacode').value,
          dsa_payout_pct: $('ec_dsapct').value,
          erp_remarks: $('ec_erp').value,
          edit_reason: $('ec_reason').value,
        };
        await api(`/api/cases/${caseId}`, { method: 'PUT', body: payload });
        closeModal();
        toast('Case updated!', 'success');
        renderCases();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  function openDsaPaymentModal(caseId) {
    const c = cachedCases.find((x) => x.id === caseId);
    if (!c) return;
    const today = new Date().toISOString().slice(0, 10);
    openModal(
      `Update DSA Payment — ${c.customer_name}`,
      `
        <div class="info-banner" style="font-size:12.5px;">
          DSA: <strong>${esc(c.dsa_name || 'N/A')}</strong> (${esc(c.dsa_code || '-')}) • DSA Payout: <strong>${fmtINR(c.dsa_amount, 2)}</strong>
          <br/><span style="font-size:11.5px;">Note: Once marked <strong>Paid</strong>, this case is locked for Employees &amp; P&amp;L Managers.</span>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Payment Status *</label><select id="dp_status" class="select"><option value="Paid" ${c.payment_status === 'Paid' ? 'selected' : ''}>Paid</option><option value="Unpaid" ${c.payment_status === 'Unpaid' ? 'selected' : ''}>Unpaid</option></select></div>
          <div class="form-group"><label class="form-label">Payment Date *</label><input id="dp_date" class="input" type="date" value="${esc(c.payment_date || today)}" required /></div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">UTR Number *</label><input id="dp_utr" class="input" value="${esc(c.utr_number)}" placeholder="Enter UTR number" required /></div>
          <div class="form-group"><label class="form-label">Paid Amount (₹) *</label><input id="dp_amt" class="input" type="number" step="0.01" value="${c.paid_amount > 0 ? c.paid_amount : c.dsa_amount}" required /></div>
        </div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-success" id="saveDsaPayBtn">Save DSA Payment</button>`
    );
    $('saveDsaPayBtn').addEventListener('click', async () => {
      try {
        await api(`/api/cases/${caseId}/payment`, {
          method: 'PUT',
          body: { payment_status: $('dp_status').value, utr_number: $('dp_utr').value, payment_date: $('dp_date').value, paid_amount: $('dp_amt').value },
        });
        closeModal();
        toast('DSA payment saved!', 'success');
        renderCases();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  async function deleteCase(id) {
    if (!confirm('Delete this loan case?')) return;
    try { await api(`/api/cases/${id}`, { method: 'DELETE' }); toast('Case deleted.', 'success'); renderCases(); }
    catch (err) { toast(err.message, 'error'); }
  }

  // ==================== 4. EXACT EXCEL FORMATS: SDSR, NF, PBS + OLD BALANCE ADJ (ADMIN ONLY ENTRY) ====================
  let cachedRecs = [];

  function buildRecoveryTableHtml(t, list, canManage) {
    if (!list.length) {
      return `<div style="text-align:center;color:#64748B;padding:24px;">No ${t} entries for ${esc(STATE.month)}.</div>`;
    }
    const totRet = list.reduce((s, r) => s + Math.abs(Number(r.retention_amount || 0)), 0);
    const chkHdr = canManage ? `<th style="width:34px;text-align:center;"><input type="checkbox" id="recSelectAll" class="row-check" title="Select All" /></th>` : '';
    const chkCell = (id) => canManage ? `<td style="text-align:center;"><input type="checkbox" class="row-check rec-row-chk" value="${id}" /></td>` : '';

    if (t === 'SDSR') {
      return `
        <div class="table-wrap"><table class="data-table excel-hdr-blue">
          <thead>
            <tr>
              ${chkHdr}
              <th>Reported Month</th><th>APPLICATION NO</th><th>Customer Name</th><th>Product</th><th>Bank Name</th><th>Dsa Name</th>
              <th class="num">Est Disbursed amount</th><th class="num">Actual Disbursed amount</th><th class="num">DIFFERENCE AMOUNT</th>
              <th class="num">Est (Billing)Payout %</th><th class="num">actual(billing) payout %</th>
              <th class="num">EST REVENUE</th><th class="num">Actual Revenu</th><th class="num">Diffrence Revenue</th>
              <th class="num">Est DSA Payout</th><th class="num">Act. DSA Payout</th><th class="num">dsa Diffrence Payout</th>
              <th class="num">Short Revenue</th><th class="num">tds on Difference revenue</th><th class="num">retention</th>
              <th>Remarks</th>${canManage ? '<th>Action</th>' : ''}
            </tr>
          </thead>
          <tbody>
            ${list.map((r) => `
              <tr>
                ${chkCell(r.id)}
                <td>${esc(r.original_month || '-')}</td>
                <td>${esc(r.application_number || '-')}</td>
                <td><strong>${esc(r.customer_name)}</strong><div style="font-size:10.5px;color:#64748B;">${esc(r.owner_name || r.head_manager_name || '')}</div></td>
                <td>${esc(r.loan_type)}</td>
                <td>${esc(r.bank_name)}</td>
                <td>${esc(r.dsa_name)}</td>
                <td class="num">${fmtINR(r.est_disbursed_amt)}</td>
                <td class="num">${fmtINR(r.actual_disbursed_amt)}</td>
                <td class="num">${fmtINR(r.diff_disbursed_amt)}</td>
                <td class="num">${Number(r.est_billing_pct || 0).toFixed(2)}%</td>
                <td class="num">${Number(r.actual_billing_pct || 0).toFixed(2)}%</td>
                <td class="num">${fmtINR(r.est_revenue, 2)}</td>
                <td class="num">${fmtINR(r.actual_revenue, 2)}</td>
                <td class="num">${fmtINR(r.diff_revenue, 2)}</td>
                <td class="num">${fmtINR(r.est_dsa_payout, 2)}</td>
                <td class="num">${fmtINR(r.actual_dsa_payout, 2)}</td>
                <td class="num">${fmtINR(r.diff_dsa_payout, 2)}</td>
                <td class="num"><strong>${fmtINR(r.short_revenue, 2)}</strong></td>
                <td class="num">${fmtINR(r.tds_amount, 2)} <span style="font-size:10px;color:#64748B;">(${r.tds_pct}%)</span></td>
                <td class="num"><strong style="color:var(--rose);">${fmtINR(r.retention_amount, 2)}</strong></td>
                <td style="font-size:11px;max-width:160px;">${esc(r.remarks || '-')}</td>
                ${canManage ? `<td style="white-space:nowrap;"><button class="btn btn-soft btn-sm" onclick="window._openRecoveryModal('SDSR',${r.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteRecovery(${r.id})">✕</button></td>` : ''}
              </tr>
            `).join('')}
            <tr class="row-highlight"><td colspan="${canManage ? 20 : 19}"><strong>Total SDSR Retention Impact (${list.length} cases)</strong></td><td class="num"><strong style="color:var(--rose);">${fmtINR(totRet, 2)}</strong></td><td colspan="${canManage ? 2 : 1}"></td></tr>
          </tbody>
        </table></div>`;
    }

    if (t === 'NF') {
      return `
        <div class="table-wrap"><table class="data-table excel-hdr-green">
          <thead>
            <tr>
              ${chkHdr}
              <th>Month</th><th>APPLICATION NO</th><th>Product</th><th>Customer Name</th>
              <th class="num">Net Amt Disbursed</th><th>BANK NAME</th><th>DSA NAME</th>
              <th class="num">Total Billing</th><th class="num">DSA Payout</th>
              <th class="num">TDS</th><th class="num">Retention</th>
              <th>STATUS</th><th>REMARKS</th>${canManage ? '<th>Action</th>' : ''}
            </tr>
          </thead>
          <tbody>
            ${list.map((r) => `
              <tr>
                ${chkCell(r.id)}
                <td>${esc(r.original_month || '-')}</td>
                <td>${esc(r.application_number || '-')}</td>
                <td><span class="badge badge-blue">${esc(r.loan_type)}</span></td>
                <td><strong>${esc(r.customer_name)}</strong><div style="font-size:10.5px;color:#64748B;">${esc(r.owner_name || r.head_manager_name || '')}</div></td>
                <td class="num">${fmtINR(r.est_disbursed_amt)}</td>
                <td>${esc(r.bank_name)}</td>
                <td>${esc(r.dsa_name)}</td>
                <td class="num"><strong>${fmtINR(r.est_revenue, 2)}</strong></td>
                <td class="num">${fmtINR(r.est_dsa_payout, 2)}</td>
                <td class="num">${fmtINR(r.tds_amount, 2)} <span style="font-size:10px;color:#64748B;">(${r.tds_pct}%)</span></td>
                <td class="num"><strong style="color:var(--rose);">${fmtINR(r.retention_amount, 2)}</strong></td>
                <td><span class="badge badge-blue">${esc(r.case_status || 'NF')}</span></td>
                <td style="font-size:11px;max-width:170px;">${esc(r.remarks || '-')}</td>
                ${canManage ? `<td style="white-space:nowrap;"><button class="btn btn-soft btn-sm" onclick="window._openRecoveryModal('NF',${r.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteRecovery(${r.id})">✕</button></td>` : ''}
              </tr>
            `).join('')}
            <tr class="row-highlight"><td colspan="${canManage ? 11 : 10}"><strong>Total NF Retention (${list.length} cases)</strong></td><td class="num"><strong style="color:var(--rose);">${fmtINR(totRet, 2)}</strong></td><td colspan="${canManage ? 3 : 2}"></td></tr>
          </tbody>
        </table></div>`;
    }

    // PBS FORMAT
    const totDsaRec = list.reduce((s, r) => s + Number(r.recovery_from_dsa || 0), 0);
    return `
      <div class="table-wrap"><table class="data-table excel-hdr-blue">
        <thead>
          <tr>
            ${chkHdr}
            <th>Report Month</th><th>Loan Type</th><th>APPLICATION NO</th><th>Customer Name</th>
            <th class="num">Net Amt Disbursed</th><th>DSA Name</th><th>Bank Name</th>
            <th class="num">Est Revenue</th><th class="num">DSA Act payout</th>
            <th class="num">TDS</th><th class="num">Retention in P&amp;L</th>
            <th class="num">Recovery from Dsa</th><th>Status</th><th>Remarks</th><th>DN RAISED</th>
            ${canManage ? '<th>Action</th>' : ''}
          </tr>
        </thead>
        <tbody>
          ${list.map((r) => `
            <tr>
              ${chkCell(r.id)}
              <td>${esc(r.original_month || '-')}</td>
              <td><span class="badge badge-blue">${esc(r.loan_type)}</span></td>
              <td>${esc(r.application_number || '-')}</td>
              <td><strong>${esc(r.customer_name)}</strong><div style="font-size:10.5px;color:#64748B;">${esc(r.owner_name || r.head_manager_name || '')}</div></td>
              <td class="num">${fmtINR(r.est_disbursed_amt)}</td>
              <td>${esc(r.dsa_name)}</td>
              <td>${esc(r.bank_name)}</td>
              <td class="num"><strong>${fmtINR(r.est_revenue, 2)}</strong></td>
              <td class="num">${fmtINR(r.actual_dsa_payout, 2)}</td>
              <td class="num">${fmtINR(r.tds_amount, 2)} <span style="font-size:10px;color:#64748B;">(${r.tds_pct}%)</span></td>
              <td class="num"><strong style="color:var(--rose);">${fmtINR(r.retention_amount, 2)}</strong></td>
              <td class="num"><strong style="color:var(--amber);">${fmtINR(r.recovery_from_dsa, 2)}</strong></td>
              <td><span class="badge badge-rose">${esc(r.case_status || '-')}</span></td>
              <td style="font-size:11px;max-width:160px;">${esc(r.remarks || '-')}</td>
              <td><span class="badge ${String(r.dn_raised || '').toLowerCase() === 'yes' ? 'badge-emerald' : 'badge-amber'}">${esc(r.dn_raised || 'Pending')}</span></td>
              ${canManage ? `<td style="white-space:nowrap;"><button class="btn btn-soft btn-sm" onclick="window._openRecoveryModal('PBS',${r.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteRecovery(${r.id})">✕</button></td>` : ''}
            </tr>
          `).join('')}
          <tr class="row-highlight"><td colspan="${canManage ? 11 : 10}"><strong>Total PBS (${list.length} cases)</strong></td><td class="num"><strong style="color:var(--rose);">${fmtINR(totRet, 2)}</strong></td><td class="num"><strong style="color:var(--amber);">${fmtINR(totDsaRec, 2)}</strong></td><td colspan="${canManage ? 4 : 3}"></td></tr>
        </tbody>
      </table></div>`;
  }

  async function renderRecoveries() {
    const t = STATE.recoveryTab;
    const canManage = STATE.user.permissions.can_manage_recoveries;

    if (t === 'OLD_BAL') {
      const canOA = STATE.user.permissions.can_manage_old_adjustments;
      $('mainContent').innerHTML = `
        <div class="card">
          <div class="tabs">
            ${['SDSR', 'NF', 'PBS'].map((k) => `<button class="tab-btn" onclick="window._setRecTab('${k}')">${RECOVERY_META[k].label}</button>`).join('')}
            <button class="tab-btn active" onclick="window._setRecTab('OLD_BAL')">Old Balance Adj.</button>
          </div>
          <div class="card-body" style="padding-bottom:10px;">
            <div class="info-banner" style="background:#FFFBEB;border-color:#FDE68A;color:#92400E;margin-bottom:0;">
              <div><strong>Old Balance Adjustments</strong><div style="font-size:12px;">Prior month carry-forward balances adjusted in ${esc(STATE.month)} P&amp;L.</div></div>
              ${canOA
                ? `<div class="bulk-action-bar"><button class="btn btn-danger btn-sm hidden" id="recOaBulkDelBtn">🗑 Delete Selected</button><button class="btn btn-primary btn-sm" onclick="window._openOldAdjModal(null)">+ Add Old Balance Adj.</button></div>`
                : '<span class="badge badge-amber">👁 View Only (Admin Only)</span>'}
            </div>
          </div>
          <div class="table-wrap" id="recOldBalWrap" style="padding:0 0 12px;"></div>
        </div>`;
      try {
        cachedOldAdj = await api(`/api/old-adjustments?${scopeParams()}`);
        const tot = cachedOldAdj.reduce((s, o) => s + Number(o.amount || 0), 0);
        $('recOldBalWrap').innerHTML = `
          <table class="data-table">
            <thead><tr>${canOA ? '<th style="width:34px;"><input type="checkbox" id="recOaSelectAll" class="row-check" /></th>' : ''}<th>Manager</th><th>Old Balance Month (From)</th><th>Adjusted In P&amp;L Month</th><th>Remarks</th><th class="num">Amount (₹)</th><th>Tracking</th>${canOA ? '<th>Action</th>' : ''}</tr></thead>
            <tbody>
              ${cachedOldAdj.map((o) => `
                <tr>
                  ${canOA ? `<td><input type="checkbox" class="row-check rec-oa-chk" value="${o.id}" /></td>` : ''}
                  <td><strong>${esc(o.owner_name || o.manager_name)}</strong></td>
                  <td><span class="badge badge-amber">${esc(o.from_month || '-')}</span></td>
                  <td><span class="badge badge-blue">${esc(o.report_month)}</span></td>
                  <td>${esc(o.remarks || '-')}</td>
                  <td class="num"><strong style="color:var(--amber);">${fmtINR(o.amount, 2)}</strong></td>
                  <td>${trackHtml(o)}</td>
                  ${canOA ? `<td><button class="btn btn-soft btn-sm" onclick="window._openOldAdjModal(${o.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteOldAdj(${o.id})">✕</button></td>` : ''}
                </tr>
              `).join('') || `<tr><td colspan="8" style="text-align:center;color:#64748B;padding:24px;">No Old Balance Adjustments for ${esc(STATE.month)}.</td></tr>`}
              ${cachedOldAdj.length ? `<tr class="row-highlight"><td colspan="${canOA ? 5 : 4}"><strong>Total (${cachedOldAdj.length})</strong></td><td class="num"><strong style="color:var(--amber);">${fmtINR(tot, 2)}</strong></td><td colspan="${canOA ? 2 : 1}"></td></tr>` : ''}
            </tbody>
          </table>`;
        if (canOA) {
          wireRowSelection('recOaSelectAll', 'rec-oa-chk', 'recOaBulkDelBtn', async (ids) => {
            await api('/api/old-adjustments/bulk-delete', { method: 'POST', body: { ids } });
            toast(`Deleted ${ids.length} old balance adjustment(s).`, 'success');
            renderRecoveries();
          });
        }
      } catch (err) { toast(err.message, 'error'); }
      return;
    }

    const meta = RECOVERY_META[t] || RECOVERY_META.SDSR;
    $('mainContent').innerHTML = `
      <div class="card">
        <div class="tabs">
          ${['SDSR', 'NF', 'PBS'].map((k) => `<button class="tab-btn ${k === t ? 'active' : ''}" onclick="window._setRecTab('${k}')">${RECOVERY_META[k].label}</button>`).join('')}
          <button class="tab-btn" onclick="window._setRecTab('OLD_BAL')">Old Balance Adj.</button>
        </div>
        <div class="card-body" style="padding-bottom:10px;">
          <div class="info-banner" style="margin-bottom:0;">
            <div><strong>${meta.title}</strong><div style="font-size:12px;margin-top:2px;">${meta.desc}</div></div>
            ${canManage
              ? `<div class="bulk-action-bar">
                   <button class="btn btn-danger btn-sm hidden" id="recBulkDelBtn">🗑 Delete Selected</button>
                   <button class="btn btn-primary btn-sm" onclick="window._openRecoveryModal('${t}', null)">+ Add ${meta.label} Entry</button>
                 </div>`
              : `<span class="badge badge-amber">👁 View Only (Only Admin can add/edit/delete)</span>`}
          </div>
        </div>
        <div id="recTableContainer" style="padding-bottom:8px;"><div style="text-align:center;padding:24px;color:#64748B;">Loading...</div></div>
      </div>
    `;

    try {
      cachedRecs = await api(`/api/recoveries?${scopeParams()}&type=${t}`);
      $('recTableContainer').innerHTML = buildRecoveryTableHtml(t, cachedRecs, canManage);
      if (canManage) {
        wireRowSelection('recSelectAll', 'rec-row-chk', 'recBulkDelBtn', async (ids) => {
          try {
            const res = await api('/api/recoveries/bulk-delete', { method: 'POST', body: { ids } });
            toast(`Deleted ${res.deleted} ${t} entry(s).`, 'success');
            renderRecoveries();
          } catch (err) { toast(err.message, 'error'); }
        });
      }
    } catch (err) { toast(err.message, 'error'); }
  }

  function excelMonthSelectHtml(selectedVal) {
    const val = (selectedVal || '').trim();
    const opts = EXCEL_MONTH_OPTS.includes(val) ? EXCEL_MONTH_OPTS : (val ? [val, ...EXCEL_MONTH_OPTS] : EXCEL_MONTH_OPTS);
    return `<select class="excel-select rg-omonth"><option value="">Select</option>${opts.map((m) => `<option value="${esc(m)}" ${m === val ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select>`;
  }

  function excelProductSelectHtml(selectedVal) {
    const val = (selectedVal || '').trim();
    const base = STATE.products.map((p) => p.product_code);
    const list = val && !base.includes(val) ? [val, ...base] : base;
    return `<select class="excel-select rg-prod"><option value="">Select</option>${list.map((p) => `<option value="${esc(p)}" ${p === val ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select>`;
  }

  function openRecoveryModal(rtype, recId) {
    const existing = recId ? cachedRecs.find((x) => x.id === recId) : null;
    const meta = RECOVERY_META[rtype];
    const hdrClass = rtype === 'NF' ? 'excel-hdr-green' : 'excel-hdr-blue';
    const ownerOpts = STATE.visibleUsers.map((vu) => `<option value="${vu.id}" ${(existing ? existing.owner_user_id === vu.id : false) ? 'selected' : ''}>${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('');

    let theadHtml = '';
    if (rtype === 'SDSR') {
      theadHtml = `
        <tr>
          <th>Reported Month</th><th>APPLICATION NO</th><th>Customer Name *</th><th>Product</th><th>Bank Name</th><th>Dsa Name</th>
          <th>Est Disbursed amount</th><th>Actual Disbursed amount</th><th>DIFFERENCE AMOUNT</th>
          <th>Est (Billing)Payout %</th><th>actual(billing) payout %</th>
          <th>EST REVENUE</th><th>Actual Revenu</th><th>Diffrence Revenue</th>
          <th>Est DSA Payout</th><th>Act. DSA Payout</th><th>dsa Diffrence Payout</th>
          <th>Short Revenue</th><th>tds on Difference revenue</th><th>retention</th>
          <th>Remarks</th>${existing ? '' : '<th></th>'}
        </tr>`;
    } else if (rtype === 'NF') {
      theadHtml = `
        <tr>
          <th>Month</th><th>Application No</th><th>Product</th><th>Customer Name *</th>
          <th>Net Amt Disbursed</th><th>Bank Name</th><th>DSA Name</th>
          <th>Total Billing</th><th>DSA Payout</th><th>TDS</th><th>Retention</th>
          <th>Status</th><th>Remarks</th>${existing ? '' : '<th></th>'}
        </tr>`;
    } else {
      theadHtml = `
        <tr>
          <th>Report Month</th><th>Loan Type</th><th>APPLICATION NO</th><th>Customer Name *</th>
          <th>Net Amt Disbursed</th><th>DSA Name</th><th>Bank Name</th>
          <th>Est Revenue</th><th>DSA Act payout</th><th>TDS</th><th>Retention in P&amp;L</th>
          <th>Recovery from Dsa</th><th>Status</th><th>Remarks</th><th>DN RAISED</th>${existing ? '' : '<th></th>'}
        </tr>`;
    }

    const buildGridRow = (r = null) => {
      const tr = document.createElement('tr');
      const v = (val) => (val !== undefined && val !== null && val !== '' ? val : '');
      const rmBtn = existing ? '' : `<td><button type="button" class="btn btn-danger btn-sm rg-del-row" title="Remove row">✕</button></td>`;

      if (rtype === 'SDSR') {
        tr.innerHTML = `
          <td>${excelMonthSelectHtml(r?.original_month)}</td>
          <td><input class="excel-input rg-app" value="${esc(v(r?.application_number))}" placeholder="Enter App No" /></td>
          <td><input class="excel-input rg-cust" style="min-width:140px;" value="${esc(v(r?.customer_name))}" placeholder="Enter Customer Name" /></td>
          <td>${excelProductSelectHtml(r?.loan_type)}</td>
          <td><input class="excel-input rg-bank" style="min-width:145px;" list="bankDatalist" value="${esc(v(r?.bank_name))}" placeholder="Select / Type Bank" /></td>
          <td><input class="excel-input rg-dsa" style="min-width:145px;" list="dsaDatalist" value="${esc(v(r?.dsa_name))}" placeholder="Select / Type DSA" /></td>
          <td><input class="excel-input num-in rg-edisb" type="number" step="0.01" value="${v(r?.est_disbursed_amt)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in rg-adisb" type="number" step="0.01" value="${v(r?.actual_disbursed_amt)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in calc-in rg-diffdisb" type="number" step="0.01" value="${v(r?.diff_disbursed_amt)}" placeholder="Auto / Manual" /></td>
          <td><input class="excel-input num-in rg-epct" type="number" step="0.0001" value="${v(r?.est_billing_pct)}" placeholder="%" /></td>
          <td><input class="excel-input num-in rg-apct" type="number" step="0.0001" value="${v(r?.actual_billing_pct)}" placeholder="%" /></td>
          <td><input class="excel-input num-in rg-erev" type="number" step="0.01" value="${v(r?.est_revenue)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in rg-arev" type="number" step="0.01" value="${v(r?.actual_revenue)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in calc-in rg-diffrev" type="number" step="0.01" value="${v(r?.diff_revenue)}" placeholder="Auto / Manual" /></td>
          <td><input class="excel-input num-in rg-edsa" type="number" step="0.01" value="${v(r?.est_dsa_payout)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in rg-adsa" type="number" step="0.01" value="${v(r?.actual_dsa_payout)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in calc-in rg-diffdsa" type="number" step="0.01" value="${v(r?.diff_dsa_payout)}" placeholder="Auto / Manual" /></td>
          <td><input class="excel-input num-in calc-in rg-shortrev" type="number" step="0.01" value="${v(r?.short_revenue)}" placeholder="Auto / Manual" /></td>
          <td><input class="excel-input num-in calc-in rg-tds" type="number" step="0.01" value="${v(r?.tds_amount)}" placeholder="Auto 5% / Manual" /></td>
          <td><input class="excel-input num-in calc-in rg-ret" type="number" step="0.01" value="${v(r?.retention_amount)}" placeholder="Auto / Manual" /></td>
          <td><input class="excel-input rg-rem" style="min-width:130px;" value="${esc(v(r?.remarks))}" placeholder="Enter Remarks" /></td>
          ${rmBtn}
        `;
      } else if (rtype === 'NF') {
        const stVal = r?.case_status || '';
        const stOpts = ['NF', 'Self', 'Pending', 'Settled'];
        const stList = stVal && !stOpts.includes(stVal) ? [stVal, ...stOpts] : stOpts;
        tr.innerHTML = `
          <td>${excelMonthSelectHtml(r?.original_month)}</td>
          <td><input class="excel-input rg-app" value="${esc(v(r?.application_number))}" placeholder="Enter Application No" /></td>
          <td>${excelProductSelectHtml(r?.loan_type)}</td>
          <td><input class="excel-input rg-cust" style="min-width:140px;" value="${esc(v(r?.customer_name))}" placeholder="Enter Customer Name" /></td>
          <td><input class="excel-input num-in rg-edisb" type="number" step="0.01" value="${v(r?.est_disbursed_amt)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input rg-bank" style="min-width:145px;" list="bankDatalist" value="${esc(v(r?.bank_name))}" placeholder="Select / Type Bank" /></td>
          <td><input class="excel-input rg-dsa" style="min-width:145px;" list="dsaDatalist" value="${esc(v(r?.dsa_name))}" placeholder="Select / Type DSA" /></td>
          <td><input class="excel-input num-in rg-erev" type="number" step="0.01" value="${v(r?.est_revenue)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in rg-edsa" type="number" step="0.01" value="${v(r?.est_dsa_payout)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in calc-in rg-tds" type="number" step="0.01" value="${v(r?.tds_amount)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in calc-in rg-ret" type="number" step="0.01" value="${v(r?.retention_amount)}" placeholder="Enter Amount" /></td>
          <td><select class="excel-select rg-status"><option value="">Select</option>${stList.map((s) => `<option value="${esc(s)}" ${s === stVal ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select></td>
          <td><input class="excel-input rg-rem" style="min-width:130px;" value="${esc(v(r?.remarks))}" placeholder="Enter Remarks" /></td>
          ${rmBtn}
        `;
      } else {
        const stVal = r?.case_status || '';
        const dnVal = r?.dn_raised || '';
        const dnOpts = ['Pending', 'Yes', 'No'];
        const dnList = dnVal && !dnOpts.includes(dnVal) ? [dnVal, ...dnOpts] : dnOpts;
        tr.innerHTML = `
          <td>${excelMonthSelectHtml(r?.original_month)}</td>
          <td>${excelProductSelectHtml(r?.loan_type)}</td>
          <td><input class="excel-input rg-app" value="${esc(v(r?.application_number))}" placeholder="Enter Application No" /></td>
          <td><input class="excel-input rg-cust" style="min-width:140px;" value="${esc(v(r?.customer_name))}" placeholder="Enter Customer Name" /></td>
          <td><input class="excel-input num-in rg-edisb" type="number" step="0.01" value="${v(r?.est_disbursed_amt)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input rg-dsa" style="min-width:145px;" list="dsaDatalist" value="${esc(v(r?.dsa_name))}" placeholder="Select / Type DSA" /></td>
          <td><input class="excel-input rg-bank" style="min-width:145px;" list="bankDatalist" value="${esc(v(r?.bank_name))}" placeholder="Select / Type Bank" /></td>
          <td><input class="excel-input num-in rg-erev" type="number" step="0.01" value="${v(r?.est_revenue)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in rg-adsa" type="number" step="0.01" value="${v(r?.actual_dsa_payout)}" placeholder="Enter Amount" /></td>
          <td><input class="excel-input num-in calc-in rg-tds" type="number" step="0.01" value="${v(r?.tds_amount)}" placeholder="Auto 5% / Manual" /></td>
          <td><input class="excel-input num-in calc-in rg-ret" type="number" step="0.01" value="${v(r?.retention_amount)}" placeholder="Auto / Manual" /></td>
          <td><input class="excel-input num-in calc-in rg-recdsa" type="number" step="0.01" value="${v(r?.recovery_from_dsa)}" placeholder="Auto = DSA Pay" /></td>
          <td><input class="excel-input rg-status" value="${esc(stVal)}" placeholder="e.g. RM'Aug-26" /></td>
          <td><input class="excel-input rg-rem" style="min-width:130px;" value="${esc(v(r?.remarks))}" placeholder="Enter Remarks" /></td>
          <td><select class="excel-select rg-dn"><option value="">Select</option>${dnList.map((d) => `<option value="${esc(d)}" ${d === dnVal ? 'selected' : ''}>${esc(d)}</option>`).join('')}</select></td>
          ${rmBtn}
        `;
      }

      // Live Excel-formula auto-calc on base input changes (Admin can still override any calculated box manually!)
      const q = (cls) => tr.querySelector(`.${cls}`);
      const num = (cls) => parseFloat(q(cls)?.value || 0);
      const setVal = (cls, val) => { const el = q(cls); if (el) el.value = Number(val).toFixed(2); };
      const getTdsPct = () => parseFloat($('rg_tds_pct')?.value || 5);

      const autoCalcRow = (fromPct = false) => {
        const tdsPct = getTdsPct();
        if (rtype === 'SDSR') {
          const edisb = num('rg-edisb'), adisb = num('rg-adisb');
          setVal('rg-diffdisb', adisb - edisb);
          if (fromPct) {
            if (edisb > 0 && num('rg-epct') > 0) setVal('rg-erev', edisb * num('rg-epct') / 100);
            if (adisb > 0 && num('rg-apct') > 0) setVal('rg-arev', adisb * num('rg-apct') / 100);
          }
          const erev = num('rg-erev'), arev = num('rg-arev');
          const diffRev = arev - erev;
          const diffDsa = num('rg-adsa') - num('rg-edsa');
          const shortRev = diffRev - diffDsa;
          const tdsAmt = diffRev * tdsPct / 100;
          setVal('rg-diffrev', diffRev);
          setVal('rg-diffdsa', diffDsa);
          setVal('rg-shortrev', shortRev);
          setVal('rg-tds', tdsAmt);
          setVal('rg-ret', shortRev - tdsAmt);
        } else if (rtype === 'NF') {
          const rev = num('rg-erev'), dsa = num('rg-edsa');
          const tdsAmt = rev * tdsPct / 100;
          setVal('rg-tds', tdsAmt);
          setVal('rg-ret', rev - dsa - tdsAmt);
        } else {
          const rev = num('rg-erev'), dsa = num('rg-adsa');
          const tdsAmt = rev * tdsPct / 100;
          setVal('rg-tds', tdsAmt);
          setVal('rg-ret', rev - dsa - tdsAmt);
          setVal('rg-recdsa', dsa);
        }
      };

      if (rtype === 'SDSR') {
        ['rg-edisb', 'rg-adisb', 'rg-epct', 'rg-apct'].forEach((c) => q(c)?.addEventListener('input', () => autoCalcRow(true)));
        ['rg-erev', 'rg-arev', 'rg-edsa', 'rg-adsa'].forEach((c) => q(c)?.addEventListener('input', () => autoCalcRow(false)));
      } else if (rtype === 'NF') {
        ['rg-erev', 'rg-edsa'].forEach((c) => q(c)?.addEventListener('input', () => autoCalcRow(false)));
      } else {
        ['rg-erev', 'rg-adsa'].forEach((c) => q(c)?.addEventListener('input', () => autoCalcRow(false)));
      }

      const delBtn = tr.querySelector('.rg-del-row');
      if (delBtn) {
        delBtn.addEventListener('click', () => {
          const tbody = $('recGridBody');
          if (tbody && tbody.children.length > 1) tr.remove();
          else toast('At least one row is required.', 'info');
        });
      }
      return tr;
    };

    openModal(
      `${existing ? 'Edit' : 'Add'} ${meta.label} Entry (Admin Only)`,
      `
        ${bankOptionsHtml()}${dsaOptionsHtml()}
        <div class="info-banner" style="margin-bottom:14px;">
          <span><strong>${meta.title}:</strong> ${meta.desc}</span>
        </div>
        <div class="form-grid-3" style="margin-bottom:12px;">
          <div class="form-group" style="margin-bottom:0;"><label class="form-label">Allot to Manager P&amp;L *</label><select id="rg_owner" class="select">${ownerOpts}</select></div>
          <div class="form-group" style="margin-bottom:0;"><label class="form-label">Adjust in P&amp;L Month *</label><input id="rg_pmonth" class="input" type="month" value="${esc(existing?.report_month || STATE.month)}" /></div>
          <div class="form-group" style="margin-bottom:0;"><label class="form-label">Auto TDS % (Editable per row)</label><input id="rg_tds_pct" class="input" type="number" step="0.1" value="${existing?.tds_pct ?? 5}" /></div>
        </div>
        <div class="excel-grid-wrap">
          <table class="excel-grid-table ${hdrClass}">
            <thead>${theadHtml}</thead>
            <tbody id="recGridBody"></tbody>
          </table>
        </div>
        ${existing ? '' : `<div style="margin-top:12px;"><button type="button" class="btn btn-outline" id="addAnotherRecRowBtn">+ Add Another Row</button></div>`}
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveRecBtn">${existing ? `Update ${meta.label}` : `Save ${meta.label}`}</button>`,
      'xl'
    );

    const tbody = $('recGridBody');
    tbody.appendChild(buildGridRow(existing));

    const addRowBtn = $('addAnotherRecRowBtn');
    if (addRowBtn) addRowBtn.addEventListener('click', () => tbody.appendChild(buildGridRow(null)));

    $('saveRecBtn').addEventListener('click', async () => {
      try {
        const ownerUid = $('rg_owner').value;
        const pMonth = $('rg_pmonth').value || STATE.month;
        const tdsPct = $('rg_tds_pct').value;
        const trs = Array.from(tbody.querySelectorAll('tr'));
        const rows = trs.map((tr) => {
          const g = (cls) => tr.querySelector(`.${cls}`)?.value ?? '';
          const optNum = (cls) => { const v = g(cls); return v === '' ? null : v; };
          return {
            recovery_type: rtype,
            report_month: pMonth,
            owner_user_id: ownerUid,
            original_month: g('rg-omonth'),
            application_number: g('rg-app'),
            customer_name: g('rg-cust'),
            loan_type: g('rg-prod'),
            bank_name: g('rg-bank'),
            dsa_name: g('rg-dsa'),
            est_disbursed_amt: g('rg-edisb') || 0,
            actual_disbursed_amt: g('rg-adisb') || 0,
            diff_disbursed_amt: optNum('rg-diffdisb'),
            est_billing_pct: g('rg-epct') || 0,
            actual_billing_pct: g('rg-apct') || 0,
            est_revenue: g('rg-erev') || 0,
            actual_revenue: g('rg-arev') || 0,
            diff_revenue: optNum('rg-diffrev'),
            est_dsa_payout: g('rg-edsa') || 0,
            actual_dsa_payout: g('rg-adsa') || 0,
            diff_dsa_payout: optNum('rg-diffdsa'),
            short_revenue: optNum('rg-shortrev'),
            tds_pct: tdsPct,
            tds_amount: optNum('rg-tds'),
            retention_amount: optNum('rg-ret'),
            recovery_from_dsa: optNum('rg-recdsa'),
            case_status: g('rg-status') || rtype,
            dn_raised: g('rg-dn'),
            remarks: g('rg-rem'),
          };
        });

        if (existing) {
          await api(`/api/recoveries/${existing.id}`, { method: 'PUT', body: rows[0] });
          toast(`${meta.label} updated!`, 'success');
        } else {
          const res = await api('/api/recoveries/bulk', {
            method: 'POST',
            body: { recovery_type: rtype, report_month: pMonth, owner_user_id: ownerUid, rows },
          });
          toast(`Saved ${res.created} ${meta.label} row(s)!`, 'success');
        }
        closeModal();
        renderRecoveries();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  async function deleteRecovery(id) {
    if (!confirm('Delete this record?')) return;
    try { await api(`/api/recoveries/${id}`, { method: 'DELETE' }); toast('Deleted.', 'success'); renderRecoveries(); }
    catch (err) { toast(err.message, 'error'); }
  }

  // ==================== 5. EMPLOYEE SALARY, JUSTIFICATION & INCENTIVE SPLIT (ADMIN FULL CONTROL) ====================
  let cachedSalaries = [];

  async function renderSalaries() {
    const canManage = STATE.user.permissions.can_manage_salary;
    const canApprove = STATE.user.permissions.can_approve_justification;
    $('mainContent').innerHTML = `<div class="card"><div class="card-body" style="text-align:center;color:#64748B;">Loading Salary &amp; Justification...</div></div>`;
    try {
      cachedSalaries = await api(`/api/salaries?${scopeParams()}`);
      const totSal = cachedSalaries.reduce((s, r) => s + Number(r.salary_ctc || 0), 0);
      const totTarget = cachedSalaries.filter((r) => r.justification_approval_status === 'APPROVED').reduce((s, r) => s + Number(r.justification_target || 0), 0);
      const totMgrInc = cachedSalaries.reduce((s, r) => s + Number(r.incentive_manager_amt || 0), 0);
      const totCompInc = cachedSalaries.reduce((s, r) => s + Number(r.incentive_company_amt || 0), 0);
      const pendingRows = cachedSalaries.filter((r) => r.justification_approval_status === 'PENDING' && r.justification_target > 0);
      const totPend = pendingRows.reduce((s, r) => s + Number(r.justification_target || 0), 0);

      $('mainContent').innerHTML = `
        <div class="info-banner" style="background:${canManage ? '#EFF6FF' : '#FFFBEB'};border-color:${canManage ? '#BFDBFE' : '#FDE68A'};color:${canManage ? '#1E3A8A' : '#92400E'};">
          <span>
            💰 <strong>Salary Justification &amp; Incentive Split:</strong> Target auto-calculates as <strong>Salary × Multiple</strong> (or Admin can edit any custom target). Above salary deduction, Admin decides how much incentive goes to <strong>Manager vs Company</strong>.
            ${canManage ? ' Admin can Update, Edit &amp; Delete any record (Justification requires Super Admin approval).' : ' Read-only view (Admin/Super Admin only edit).'}
          </span>
          ${canManage ? `
            <div class="bulk-action-bar">
              <button class="btn btn-danger btn-sm hidden" id="salBulkDelBtn">🗑 Delete Selected</button>
              <button class="btn btn-outline btn-sm" onclick="window._copySalaryMonth()">📋 Copy Prev Month</button>
              <button class="btn btn-primary btn-sm" onclick="window._openAddSalaryModal()">+ Add Employee Salary</button>
            </div>` : ''}
        </div>

        <div class="kpi-grid">
          <div class="kpi-card"><div class="kpi-label">Total Employee Salaries (${cachedSalaries.length} staff)</div><div class="kpi-value">${fmtINR(totSal)}</div><div class="kpi-sub">Salary deduction baseline</div></div>
          <div class="kpi-card"><div class="kpi-label">Approved Justification Target</div><div class="kpi-value" style="color:var(--indigo);">${fmtINR(totTarget)}</div><div class="kpi-sub">Salary × Multiple / Custom</div></div>
          <div class="kpi-card"><div class="kpi-label">Incentive Split (Manager / Company)</div><div class="kpi-value" style="color:var(--emerald);">${fmtINR(totMgrInc + totCompInc)}</div><div class="kpi-sub">Mgr: <strong style="color:var(--primary);">${fmtINR(totMgrInc)}</strong> • Co: <strong style="color:var(--emerald);">${fmtINR(totCompInc)}</strong></div></div>
          <div class="kpi-card"><div class="kpi-label">Pending Super Admin Approval</div><div class="kpi-value" style="color:${pendingRows.length ? 'var(--amber)' : 'var(--emerald)'};">${fmtINR(totPend)}</div><div class="kpi-sub">${pendingRows.length} pending</div></div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Employee Salary, Justification &amp; Incentive Register (${esc(STATE.month)})</h3></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  ${canManage ? '<th style="width:34px;"><input type="checkbox" id="salSelectAll" class="row-check" /></th>' : ''}
                  <th>Employee &amp; Code</th>
                  <th>Branch / Manager</th>
                  <th class="num">Salary Deduction (₹)</th>
                  <th class="num">Justif. × / Target</th>
                  <th class="num">Billing / Surplus</th>
                  <th class="num">Incentive → Manager</th>
                  <th class="num">Incentive → Company</th>
                  <th>Status &amp; Approval</th>
                  ${canManage ? '<th>Action</th>' : ''}
                </tr>
              </thead>
              <tbody>
                ${cachedSalaries.map((s) => `
                  <tr style="${s.justification_approval_status === 'PENDING' && s.justification_target > 0 ? 'background:#FFFBEB;' : ''}">
                    ${canManage ? `<td><input type="checkbox" class="row-check sal-row-chk" value="${s.salary_id}" /></td>` : ''}
                    <td><strong>${esc(s.employee_name)}</strong><div style="font-size:11px;color:#64748B;">${esc(s.designation || '-')} • ${esc(s.emp_code || '-')}</div></td>
                    <td><div>${esc(s.location || '-')}</div><div style="font-size:11px;color:#64748B;">${esc(s.mapped_user_name)}</div></td>
                    <td class="num"><strong>${fmtINR(s.salary_ctc)}</strong><div style="font-size:10.5px;color:#64748B;">${esc(s.justification_month)}</div></td>
                    <td class="num"><span class="badge badge-indigo">${s.justification_multiple}x</span><div style="font-weight:700;color:var(--indigo);margin-top:2px;">${fmtINR(s.justification_target)}</div></td>
                    <td class="num">
                      <strong style="color:var(--primary);">${fmtINR(s.bank_billing)}</strong>
                      <div style="font-size:10.5px;color:#059669;">Surplus: ${fmtINR(s.surplus_above_salary || 0)}</div>
                    </td>
                    <td class="num">
                      ${s.incentive_manager_amt > 0
                        ? `<strong style="color:var(--primary);">${fmtINR(s.incentive_manager_amt, 2)}</strong><div style="font-size:10.5px;color:#64748B;">${s.incentive_manager_pct}% of ${fmtINR(s.incentive_pool)}</div>`
                        : '<span style="color:#94A3B8;font-size:11px;">Not set</span>'}
                    </td>
                    <td class="num">
                      ${s.incentive_company_amt > 0
                        ? `<strong style="color:var(--emerald);">${fmtINR(s.incentive_company_amt, 2)}</strong><div style="font-size:10.5px;color:#64748B;">${s.incentive_company_pct}% of ${fmtINR(s.incentive_pool)}</div>`
                        : '<span style="color:#94A3B8;font-size:11px;">Not set</span>'}
                    </td>
                    <td>
                      <span class="badge ${s.justification_approval_status === 'APPROVED' ? 'badge-emerald' : s.justification_approval_status === 'PENDING' ? 'badge-amber' : 'badge-rose'}">${esc(s.justification_approval_status)}</span>
                      ${s.justification_target > 0 ? `<div style="margin-top:3px;"><span class="badge ${s.is_justified ? 'badge-emerald' : 'badge-rose'}">${s.is_justified ? '✅ Justified' : '⚠ Shortfall'} (${s.achieved_pct}%)</span></div>` : ''}
                    </td>
                    ${canManage ? `
                      <td style="white-space:nowrap;">
                        <button class="btn btn-soft btn-sm" onclick="window._openEditSalaryModal(${s.salary_id})">Edit / Split</button>
                        ${canApprove && s.justification_approval_status === 'PENDING' && s.justification_target > 0 ? `
                          <button class="btn btn-success btn-sm" onclick="window._approveSalaryJust(${s.salary_id},'APPROVE')">✓</button>
                          <button class="btn btn-danger btn-sm" onclick="window._approveSalaryJust(${s.salary_id},'REJECT')">✕</button>
                        ` : ''}
                        <button class="btn btn-danger btn-sm" onclick="window._deleteSalary(${s.salary_id})">🗑</button>
                      </td>` : ''}
                  </tr>
                `).join('') || `<tr><td colspan="10" style="text-align:center;color:#64748B;padding:24px;">No salary entries for ${esc(STATE.month)}.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
      if (canManage) {
        wireRowSelection('salSelectAll', 'sal-row-chk', 'salBulkDelBtn', async (ids) => {
          await api('/api/salaries/bulk-delete', { method: 'POST', body: { ids } });
          toast(`Deleted ${ids.length} salary row(s).`, 'success');
          renderSalaries();
        });
      }
    } catch (err) { toast(err.message, 'error'); }
  }

  function wireSalaryAndIncentiveCalc(prefix) {
    const salEl = $(`${prefix}_sal`);
    const multEl = $(`${prefix}_mult`);
    const tgtEl = $(`${prefix}_target`);
    const poolEl = $(`${prefix}_inc_pool`);
    const mpctEl = $(`${prefix}_inc_mpct`);
    const cpctEl = $(`${prefix}_inc_cpct`);
    const mamtEl = $(`${prefix}_inc_mamt`);
    const camtEl = $(`${prefix}_inc_camt`);
    const prevEl = $(`${prefix}_calc_preview`);

    const renderPreview = () => {
      const sal = parseFloat(salEl?.value || 0);
      const mult = parseFloat(multEl?.value || 0);
      const tgt = parseFloat(tgtEl?.value || 0);
      const pool = parseFloat(poolEl?.value || 0);
      const mamt = parseFloat(mamtEl?.value || 0);
      const camt = parseFloat(camtEl?.value || 0);
      if (prevEl) {
        prevEl.innerHTML = `
          <div>
            <strong>Target:</strong> ${fmtINR(sal)} × ${mult} = <strong style="color:var(--indigo);">${fmtINR(tgt, 2)}</strong> (Editable)
            ${pool > 0 || mamt > 0 || camt > 0
              ? ` &nbsp;|&nbsp; <strong>Incentive Split:</strong> Manager <strong style="color:var(--primary);">${fmtINR(mamt, 2)}</strong> + Company <strong style="color:var(--emerald);">${fmtINR(camt, 2)}</strong>`
              : ''}
          </div>`;
      }
    };

    const recalcTarget = () => {
      const sal = parseFloat(salEl?.value || 0);
      const mult = parseFloat(multEl?.value || 0);
      if (tgtEl && mult > 0) tgtEl.value = (sal * mult).toFixed(2);
      renderPreview();
    };

    const recalcFromPoolOrPct = (source) => {
      const pool = parseFloat(poolEl?.value || 0);
      let mp = parseFloat(mpctEl?.value || 0);
      let cp = parseFloat(cpctEl?.value || 0);
      if (source === 'mpct' && mp >= 0 && mp <= 100 && cpctEl) {
        cp = Number((100 - mp).toFixed(2));
        cpctEl.value = cp;
      } else if (source === 'cpct' && cp >= 0 && cp <= 100 && mpctEl) {
        mp = Number((100 - cp).toFixed(2));
        mpctEl.value = mp;
      }
      if (pool > 0 && (mp > 0 || cp > 0)) {
        if (mamtEl) mamtEl.value = (pool * mp / 100).toFixed(2);
        if (camtEl) camtEl.value = (pool * cp / 100).toFixed(2);
      }
      renderPreview();
    };

    const recalcFromAmt = (source) => {
      const pool = parseFloat(poolEl?.value || 0);
      const ma = parseFloat(mamtEl?.value || 0);
      const ca = parseFloat(camtEl?.value || 0);
      if (source === 'mamt' && pool > 0 && camtEl) {
        camtEl.value = Math.max(0, pool - ma).toFixed(2);
      } else if (source === 'camt' && pool > 0 && mamtEl) {
        mamtEl.value = Math.max(0, pool - ca).toFixed(2);
      }
      const tot = pool > 0 ? pool : (parseFloat(mamtEl?.value || 0) + parseFloat(camtEl?.value || 0));
      if (tot > 0) {
        if (mpctEl) mpctEl.value = ((parseFloat(mamtEl?.value || 0) / tot) * 100).toFixed(2);
        if (cpctEl) cpctEl.value = ((parseFloat(camtEl?.value || 0) / tot) * 100).toFixed(2);
      }
      renderPreview();
    };

    salEl?.addEventListener('input', recalcTarget);
    multEl?.addEventListener('input', recalcTarget);
    tgtEl?.addEventListener('input', renderPreview);
    poolEl?.addEventListener('input', () => recalcFromPoolOrPct('pool'));
    mpctEl?.addEventListener('input', () => recalcFromPoolOrPct('mpct'));
    cpctEl?.addEventListener('input', () => recalcFromPoolOrPct('cpct'));
    mamtEl?.addEventListener('input', () => recalcFromAmt('mamt'));
    camtEl?.addEventListener('input', () => recalcFromAmt('camt'));
    renderPreview();
  }

  function buildSalaryFormHtml(prefix, s = null) {
    const userOpts = STATE.visibleUsers.map((vu) =>
      `<option value="${vu.id}" ${(s && s.user_id === vu.id) ? 'selected' : ''}>${esc(vu.full_name)} (${esc(vu.role_label)})</option>`
    ).join('');
    const surplusHint = s
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;color:#166534;margin-bottom:10px;">
           <span>Net Revenue: <strong>${fmtINR(s.net_revenue || 0, 2)}</strong> − Salary Deduction: <strong>${fmtINR(s.salary_ctc || 0, 2)}</strong> = Surplus Above Salary: <strong>${fmtINR(s.surplus_above_salary || 0, 2)}</strong></span>
           ${(s.surplus_above_salary || 0) > 0 ? `<button type="button" class="btn btn-soft btn-sm" id="${prefix}_use_surplus">Use Surplus (${fmtINR(s.surplus_above_salary)})</button>` : ''}
         </div>`
      : `<div style="font-size:11.5px;color:#166534;margin-bottom:10px;">Example: Salary ₹50,000, Business Revenue ₹1,50,000 → ₹50,000 salary deduction, ₹1,00,000 incentive split between Manager &amp; Company as decided by Admin.</div>`;

    return `
      <div class="form-grid-3">
        <div class="form-group"><label class="form-label">Employee Name *</label><input id="${prefix}_name" class="input" value="${esc(s?.employee_name || '')}" required /></div>
        <div class="form-group"><label class="form-label">Emp Code</label><input id="${prefix}_code" class="input" value="${esc(s?.emp_code || '')}" /></div>
        <div class="form-group"><label class="form-label">P&amp;L Salary Month *</label><input id="${prefix}_month" class="input" type="month" value="${esc(s?.report_month || STATE.month)}" required /></div>
      </div>
      <div class="form-grid-3">
        <div class="form-group"><label class="form-label">Designation</label><input id="${prefix}_desig" class="input" value="${esc(s?.designation || '')}" /></div>
        <div class="form-group"><label class="form-label">Branch / Location</label><input id="${prefix}_loc" class="input" value="${esc(s?.location || '')}" /></div>
        <div class="form-group"><label class="form-label">Mapped User / Manager</label><select id="${prefix}_uid" class="select"><option value="">-- Select --</option>${userOpts}</select></div>
      </div>
      <div class="form-grid-3">
        <div class="form-group"><label class="form-label">Employee Salary (₹) *</label><input id="${prefix}_sal" class="input" type="number" step="0.01" value="${s ? s.salary_ctc : ''}" placeholder="e.g. 50000" required /></div>
        <div class="form-group"><label class="form-label">Justification Multiple (e.g. 1.1, 2)</label><input id="${prefix}_mult" class="input" type="number" step="0.01" value="${s ? s.justification_multiple : ''}" placeholder="e.g. 2" /></div>
        <div class="form-group"><label class="form-label">Required Business Target (₹) — Editable</label><input id="${prefix}_target" class="input" type="number" step="0.01" value="${s ? s.justification_target : ''}" placeholder="Auto Sal × Mult or Custom" /></div>
      </div>

      <div style="border:1.5px solid #BBF7D0;background:#F0FDF4;border-radius:12px;padding:13px;margin-bottom:14px;">
        <div style="font-size:12.5px;font-weight:700;color:#166534;margin-bottom:6px;">💼 Incentive Split (Admin Decides Manager vs Company Share)</div>
        ${surplusHint}
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Total Incentive Pool (₹)</label><input id="${prefix}_inc_pool" class="input" type="number" step="0.01" value="${s?.incentive_pool || ''}" placeholder="e.g. 100000" /></div>
          <div class="form-group"><label class="form-label">Manager Share (%)</label><input id="${prefix}_inc_mpct" class="input" type="number" step="0.01" value="${s?.incentive_manager_pct || ''}" placeholder="e.g. 60" /></div>
          <div class="form-group"><label class="form-label">Company Share (%)</label><input id="${prefix}_inc_cpct" class="input" type="number" step="0.01" value="${s?.incentive_company_pct || ''}" placeholder="e.g. 40" /></div>
        </div>
        <div class="form-grid">
          <div class="form-group" style="margin-bottom:0;"><label class="form-label">Incentive to Manager (₹ — Editable)</label><input id="${prefix}_inc_mamt" class="input" type="number" step="0.01" value="${s?.incentive_manager_amt || ''}" placeholder="Auto or type exact ₹" /></div>
          <div class="form-group" style="margin-bottom:0;"><label class="form-label">Incentive to Company (₹ — Editable)</label><input id="${prefix}_inc_camt" class="input" type="number" step="0.01" value="${s?.incentive_company_amt || ''}" placeholder="Auto or type exact ₹" /></div>
        </div>
      </div>

      <div id="${prefix}_calc_preview" class="info-banner" style="margin-bottom:14px;"></div>
      <div class="form-grid-3">
        <div class="form-group"><label class="form-label">Justification Month</label><input id="${prefix}_just_mo" class="input" type="month" value="${esc(s?.justification_month || STATE.month)}" /></div>
        <div class="form-group"><label class="form-label">Paid Days</label><input id="${prefix}_days" class="input" type="number" step="0.5" value="${s?.paid_days ?? 30}" /></div>
        <div class="form-group"><label class="form-label">Remarks</label><input id="${prefix}_rem" class="input" value="${esc(s?.justification_remarks || '')}" placeholder="Optional note" /></div>
      </div>
    `;
  }

  function readSalaryFormPayload(prefix) {
    return {
      report_month: $(`${prefix}_month`).value || STATE.month,
      emp_code: $(`${prefix}_code`).value,
      employee_name: $(`${prefix}_name`).value,
      designation: $(`${prefix}_desig`).value,
      location: $(`${prefix}_loc`).value,
      user_id: $(`${prefix}_uid`).value,
      actual_ctc_pm: $(`${prefix}_sal`).value,
      justification_multiple: $(`${prefix}_mult`).value || 0,
      salary_justification_amount: $(`${prefix}_target`).value !== '' ? $(`${prefix}_target`).value : null,
      salary_justification_month: $(`${prefix}_just_mo`).value || $(`${prefix}_month`).value || STATE.month,
      paid_days: $(`${prefix}_days`).value || 30,
      justification_remarks: $(`${prefix}_rem`).value,
      incentive_pool: $(`${prefix}_inc_pool`).value || 0,
      incentive_manager_pct: $(`${prefix}_inc_mpct`).value || 0,
      incentive_company_pct: $(`${prefix}_inc_cpct`).value || 0,
      incentive_manager_amt: $(`${prefix}_inc_mamt`).value !== '' ? $(`${prefix}_inc_mamt`).value : null,
      incentive_company_amt: $(`${prefix}_inc_camt`).value !== '' ? $(`${prefix}_inc_camt`).value : null,
    };
  }

  function openAddSalaryModal() {
    openModal(
      `Add Employee Salary, Justification & Incentive Split (${STATE.month})`,
      buildSalaryFormHtml('as', null),
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveAddSalBtn">Save Employee Salary</button>`,
      true
    );
    wireSalaryAndIncentiveCalc('as');
    $('saveAddSalBtn').addEventListener('click', async () => {
      try {
        await api('/api/salaries', { method: 'POST', body: readSalaryFormPayload('as') });
        closeModal();
        toast('Employee salary, justification & incentive split saved!', 'success');
        if (STATE.currentView === 'dashboard') renderDashboard();
        else renderSalaries();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  function openEditSalaryModal(salId) {
    const s = cachedSalaries.find((x) => x.salary_id === salId);
    if (!s) return;
    openModal(
      `Edit Salary, Justification & Incentive Split — ${s.employee_name}`,
      buildSalaryFormHtml('es', s),
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveEditSalBtn">Update Salary</button>`,
      true
    );
    wireSalaryAndIncentiveCalc('es');
    const useSurplusBtn = $('es_use_surplus');
    if (useSurplusBtn) {
      useSurplusBtn.addEventListener('click', () => {
        $('es_inc_pool').value = Number(s.surplus_above_salary || 0).toFixed(2);
        $('es_inc_pool').dispatchEvent(new Event('input'));
      });
    }
    $('saveEditSalBtn').addEventListener('click', async () => {
      try {
        await api(`/api/salaries/${salId}`, { method: 'PUT', body: readSalaryFormPayload('es') });
        closeModal();
        toast('Salary, justification & incentive split updated!', 'success');
        renderSalaries();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  async function approveSalaryJust(salId, action) {
    const remarks = action === 'REJECT' ? (prompt('Rejection remarks:') || '') : 'Approved by Super Admin';
    try {
      await api(`/api/salaries/${salId}/approve-justification`, { method: 'POST', body: { action, remarks } });
      toast(`Salary Justification ${action === 'APPROVE' ? 'approved' : 'rejected'}!`, 'success');
      const me = await api('/api/auth/me');
      updatePendingBadges(me.pending_approvals);
      renderSalaries();
    } catch (err) { toast(err.message, 'error'); }
  }

  async function copySalaryMonth() {
    const fromMo = prompt('Copy employee salary structure FROM which month (YYYY-MM)?', '2026-10');
    if (!fromMo) return;
    try {
      const res = await api('/api/salaries/copy-month', { method: 'POST', body: { from_month: fromMo.trim(), to_month: STATE.month } });
      toast(`Copied ${res.copied} salary rows into ${STATE.month}!`, 'success');
      renderSalaries();
    } catch (err) { toast(err.message, 'error'); }
  }

  // ==================== 6. EXPENSES & OLD BALANCE ADJUSTMENTS ====================
  let cachedExps = [];
  let cachedOldAdj = [];

  async function renderExpensesAndOldAdj() {
    const t = STATE.expenseTab;
    const canAddExp = STATE.user.permissions.can_add_expense;
    const canEditExp = STATE.user.permissions.can_manage_expenses;
    const canOA = STATE.user.permissions.can_manage_old_adjustments;

    $('mainContent').innerHTML = `
      <div class="card">
        <div class="tabs">
          <button class="tab-btn ${t === 'branch' ? 'active' : ''}" onclick="window._setExpTab('branch')">Monthly Expenses (Rent / Travel / Rent Advance / Office / Others)</button>
          <button class="tab-btn ${t === 'old_adj' ? 'active' : ''}" onclick="window._setExpTab('old_adj')">Old Balance Adjustments (Carry Forward)</button>
        </div>
        <div id="expTabContent" style="padding:16px 18px;">Loading...</div>
      </div>
    `;

    try {
      if (t === 'branch') {
        cachedExps = await api(`/api/expenses?${scopeParams()}`);
        const tot = cachedExps.reduce((s, e) => s + Number(e.amount || 0), 0);
        $('expTabContent').innerHTML = `
          <div class="info-banner">
            <span>🧾 <strong>Monthly Expenses (${esc(STATE.month)}):</strong> Total <strong>${fmtINR(tot)}</strong> — Variable monthly expenses (Select, Edit &amp; Delete enabled).</span>
            ${canAddExp ? `<div class="bulk-action-bar"><button class="btn btn-danger btn-sm hidden" id="expBulkDelBtn">🗑 Delete Selected</button><button class="btn btn-primary btn-sm" onclick="window._openExpenseModal(null)">+ Add Monthly Expense</button></div>` : ''}
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th style="width:34px;"><input type="checkbox" id="expSelectAll" class="row-check" /></th><th>Month</th><th>Category</th><th>Manager / P&amp;L Manager</th><th>Location &amp; Details</th><th class="num">Amount (₹)</th><th>Tracking</th><th>Action</th></tr></thead>
              <tbody>
                ${cachedExps.map((e) => `
                  <tr>
                    <td><input type="checkbox" class="row-check exp-row-chk" value="${e.id}" /></td>
                    <td><span class="badge badge-slate">${esc(e.report_month)}</span></td>
                    <td><span class="badge badge-blue">${esc(EXPENSE_LABELS[e.category] || e.category)}</span></td>
                    <td><strong>${esc(e.owner_name || e.manager_name || '-')}</strong></td>
                    <td><strong>${esc(e.location || '-')}</strong><div style="font-size:11px;color:#64748B;">${esc(e.party_or_owner)} ${e.description ? '• ' + esc(e.description) : ''}</div></td>
                    <td class="num"><strong>${fmtINR(e.amount)}</strong></td>
                    <td>${trackHtml(e)}</td>
                    <td style="white-space:nowrap;"><button class="btn btn-soft btn-sm" onclick="window._openExpenseModal(${e.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteExpense(${e.id})">✕</button></td>
                  </tr>
                `).join('') || `<tr><td colspan="8" style="text-align:center;color:#64748B;padding:24px;">No expenses recorded for ${esc(STATE.month)}.</td></tr>`}
              </tbody>
            </table>
          </div>`;
        wireRowSelection('expSelectAll', 'exp-row-chk', 'expBulkDelBtn', async (ids) => {
          await api('/api/expenses/bulk-delete', { method: 'POST', body: { ids } });
          toast(`Deleted ${ids.length} expense(s).`, 'success');
          renderExpensesAndOldAdj();
        });
      } else {
        cachedOldAdj = await api(`/api/old-adjustments?${scopeParams()}`);
        const tot = cachedOldAdj.reduce((s, o) => s + Number(o.amount || 0), 0);
        $('expTabContent').innerHTML = `
          <div class="info-banner" style="background:#FFFBEB;border-color:#FDE68A;color:#92400E;">
            <span>🔁 <strong>Old Balance Adjustments (${esc(STATE.month)}):</strong> Total <strong>${fmtINR(tot)}</strong> — Admin Only.</span>
            ${canOA ? `<div class="bulk-action-bar"><button class="btn btn-danger btn-sm hidden" id="oaBulkDelBtn">🗑 Delete Selected</button><button class="btn btn-primary btn-sm" onclick="window._openOldAdjModal(null)">+ Add Old Balance Adj.</button></div>` : '<span class="badge badge-amber">Admin Only</span>'}
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr>${canOA ? '<th style="width:34px;"><input type="checkbox" id="oaSelectAll" class="row-check" /></th>' : ''}<th>Manager</th><th>From Month</th><th>Remarks</th><th class="num">Amount (₹)</th><th>Tracking</th>${canOA ? '<th>Action</th>' : ''}</tr></thead>
              <tbody>
                ${cachedOldAdj.map((o) => `
                  <tr>
                    ${canOA ? `<td><input type="checkbox" class="row-check oa-row-chk" value="${o.id}" /></td>` : ''}
                    <td><strong>${esc(o.owner_name || o.manager_name)}</strong></td>
                    <td><span class="badge badge-amber">${esc(o.from_month || '-')}</span></td>
                    <td>${esc(o.remarks || '-')}</td>
                    <td class="num"><strong style="color:var(--amber);">${fmtINR(o.amount, 2)}</strong></td>
                    <td>${trackHtml(o)}</td>
                    ${canOA ? `<td><button class="btn btn-soft btn-sm" onclick="window._openOldAdjModal(${o.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteOldAdj(${o.id})">✕</button></td>` : ''}
                  </tr>
                `).join('') || `<tr><td colspan="7" style="text-align:center;color:#64748B;padding:24px;">No Old Balance Adjustments for ${esc(STATE.month)}.</td></tr>`}
              </tbody>
            </table>
          </div>`;
        if (canOA) {
          wireRowSelection('oaSelectAll', 'oa-row-chk', 'oaBulkDelBtn', async (ids) => {
            await api('/api/old-adjustments/bulk-delete', { method: 'POST', body: { ids } });
            toast(`Deleted ${ids.length} old balance adjustment(s).`, 'success');
            renderExpensesAndOldAdj();
          });
        }
      }
    } catch (err) { toast(err.message, 'error'); }
  }

  function openExpenseModal(expId) {
    const existing = expId ? cachedExps.find((x) => x.id === expId) : null;
    const isEmployee = STATE.user.role === 'EMPLOYEE';
    openModal(
      existing ? 'Update Monthly Expense' : `Add Monthly Expense (${STATE.month})`,
      `
        <div class="form-grid">
          <div class="form-group">
            <label class="form-label">Expense Category *</label>
            <select id="ex_cat" class="select">
              <option value="RENT" ${existing?.category === 'RENT' ? 'selected' : ''}>Rent (Rental Expenses)</option>
              <option value="TRAVELLING" ${existing?.category === 'TRAVELLING' ? 'selected' : ''}>Travel Expenses</option>
              <option value="RENTAL_ADVANCE" ${existing?.category === 'RENTAL_ADVANCE' ? 'selected' : ''}>Rent Advance</option>
              <option value="OFFICE" ${existing?.category === 'OFFICE' ? 'selected' : ''}>Office Expenses</option>
              <option value="OTHER" ${existing?.category === 'OTHER' ? 'selected' : ''}>Others</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Allot to Manager / P&amp;L Manager *</label>
            ${isEmployee
              ? `<input class="input" value="${esc(STATE.user.full_name)} (Employee)" disabled /><input type="hidden" id="ex_owner" value="${STATE.user.id}" />`
              : `<select id="ex_owner" class="select">
                  ${STATE.visibleUsers.map((vu) => `<option value="${vu.id}" ${(existing ? existing.owner_user_id === vu.id : vu.id === STATE.user.id) ? 'selected' : ''}>${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}
                </select>`}
          </div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Expense Month *</label><input id="ex_month" class="input" type="month" value="${esc(existing?.report_month || STATE.month)}" required /></div>
          <div class="form-group"><label class="form-label">Amount (₹) *</label><input id="ex_amt" class="input" type="number" step="0.01" value="${existing?.amount || ''}" required /></div>
          <div class="form-group"><label class="form-label">Location</label><input id="ex_loc" class="input" value="${esc(existing?.location || '')}" placeholder="Branch City" /></div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Owner / Vendor Name</label><input id="ex_party" class="input" value="${esc(existing?.party_or_owner || '')}" /></div>
          <div class="form-group"><label class="form-label">Description</label><input id="ex_desc" class="input" value="${esc(existing?.description || '')}" /></div>
        </div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveExpBtn">${existing ? 'Update Expense' : 'Save Expense'}</button>`
    );
    $('saveExpBtn').addEventListener('click', async () => {
      try {
        const body = {
          report_month: $('ex_month').value, owner_user_id: $('ex_owner').value,
          category: $('ex_cat').value, amount: $('ex_amt').value,
          location: $('ex_loc').value, party_or_owner: $('ex_party').value, description: $('ex_desc').value,
        };
        await api(existing ? `/api/expenses/${existing.id}` : '/api/expenses', { method: existing ? 'PUT' : 'POST', body });
        closeModal();
        toast('Monthly expense saved!', 'success');
        if (STATE.currentView === 'dashboard') renderDashboard();
        else renderExpensesAndOldAdj();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  function openOldAdjModal(oaId, prefill = null) {
    const existing = oaId ? cachedOldAdj.find((x) => x.id === oaId) : null;
    const defMonth = prefill?.targetMonth || existing?.report_month || STATE.month;
    const defFrom = prefill?.fromMonth || existing?.from_month || STATE.month;
    const defUid = prefill?.userId || existing?.owner_user_id || '';
    const defAmt = prefill?.amount || existing?.amount || '';
    const defRem = prefill?.remarks || existing?.remarks || '';

    openModal(
      existing ? 'Update Old Balance Adjustment' : 'Add Old Balance Adjustment',
      `
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Manager *</label><select id="oa_owner" class="select" ${existing ? 'disabled' : ''}>${STATE.visibleUsers.map((vu) => `<option value="${vu.id}" ${String(defUid) === String(vu.id) ? 'selected' : ''}>${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}</select></div>
          <div class="form-group"><label class="form-label">Adjust in Month *</label><input id="oa_month" class="input" type="month" value="${esc(defMonth)}" ${existing ? 'disabled' : ''} /></div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">From Month</label><input id="oa_from" class="input" type="month" value="${esc(defFrom)}" /></div>
          <div class="form-group"><label class="form-label">Amount (₹) *</label><input id="oa_amt" class="input" type="number" step="0.01" value="${defAmt}" required /></div>
        </div>
        <div class="form-group"><label class="form-label">Remarks</label><input id="oa_rem" class="input" value="${esc(defRem)}" /></div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveOaBtn">${existing ? 'Update' : 'Save'}</button>`
    );
    $('saveOaBtn').addEventListener('click', async () => {
      try {
        if (existing) {
          await api(`/api/old-adjustments/${existing.id}`, { method: 'PUT', body: { from_month: $('oa_from').value, amount: $('oa_amt').value, remarks: $('oa_rem').value } });
        } else {
          await api('/api/old-adjustments', { method: 'POST', body: { report_month: $('oa_month').value, from_month: $('oa_from').value, owner_user_id: $('oa_owner').value, amount: $('oa_amt').value, remarks: $('oa_rem').value } });
        }
        closeModal();
        toast('Old Balance Adjustment saved!', 'success');
        if (STATE.currentView === 'expenses') renderExpensesAndOldAdj();
        else if (STATE.currentView === 'recoveries') renderRecoveries();
        else if (STATE.currentView === 'dashboard') renderDashboard();
        else renderReports();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  // ==================== 7. MASTERS: DSAs & BANKERS (FULL EDIT & DELETE #8) ====================
  async function renderMasters() {
    const t = STATE.mastersTab;
    const canManageBanks = STATE.user.permissions.can_manage_banks;
    const canManageDsas = STATE.user.permissions.can_manage_dsas;
    $('mainContent').innerHTML = `
      <div class="card">
        <div class="tabs">
          <button class="tab-btn ${t === 'dsas' ? 'active' : ''}" onclick="window._setMastersTab('dsas')">DSA Directory (${STATE.dsas.length})</button>
          <button class="tab-btn ${t === 'banks' ? 'active' : ''}" onclick="window._setMastersTab('banks')">Bankers &amp; Codes (${STATE.banks.length})</button>
        </div>
        <div class="filter-bar">
          <input id="masterSearch" class="input input-compact" style="flex:1;min-width:200px;" placeholder="Search ${t === 'dsas' ? 'DSA name, code, PAN' : 'bank name or code'}..." />
          ${t === 'dsas'
            ? `<button class="btn btn-primary btn-sm" onclick="window._openDsaModal(null)">+ Add New DSA</button>`
            : (canManageBanks ? `<button class="btn btn-primary btn-sm" onclick="window._openBankModal(null)">+ Add Banker &amp; Code</button>` : `<span class="badge badge-amber">🔒 Admin Only</span>`)}
        </div>
        <div class="table-wrap"><table class="data-table"><thead id="masterThead"></thead><tbody id="masterTbody"></tbody></table></div>
      </div>
    `;
    const draw = () => {
      const q = $('masterSearch').value.trim().toLowerCase();
      if (t === 'dsas') {
        $('masterThead').innerHTML = `<tr><th>DSA Name</th><th>DSA Code</th><th>PAN No</th><th>Tracking</th>${canManageDsas ? '<th>Action</th>' : ''}</tr>`;
        const rows = STATE.dsas.filter((d) => !q || d.dsa_name.toLowerCase().includes(q) || (d.dsa_code || '').toLowerCase().includes(q)).slice(0, 150);
        $('masterTbody').innerHTML = rows.map((d) => `
          <tr>
            <td><strong>${esc(d.dsa_name)}</strong></td>
            <td><span class="badge badge-blue">${esc(d.dsa_code || '-')}</span></td>
            <td>${esc(d.pan_no || '-')}</td>
            <td>${trackHtml(d)}</td>
            ${canManageDsas ? `<td style="white-space:nowrap;"><button class="btn btn-soft btn-sm" onclick="window._openDsaModal(${d.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteDsa(${d.id})">✕</button></td>` : ''}
          </tr>
        `).join('') || `<tr><td colspan="5" style="text-align:center;color:#64748B;padding:20px;">No matching DSAs</td></tr>`;
      } else {
        $('masterThead').innerHTML = `<tr><th>Bank / NBFC Name</th><th>Bank Code</th><th>Billing Status</th><th>Tracking</th>${canManageBanks ? '<th>Action</th>' : ''}</tr>`;
        const rows = STATE.banks.filter((b) => !q || b.bank_name.toLowerCase().includes(q) || (b.bank_code || '').toLowerCase().includes(q));
        $('masterTbody').innerHTML = rows.map((b) => `
          <tr>
            <td><strong>${esc(b.bank_name)}</strong></td>
            <td><span class="badge badge-indigo">${esc(b.bank_code || '-')}</span></td>
            <td><span class="badge ${b.billing_status === 'CENTRALIZE' ? 'badge-emerald' : 'badge-amber'}">${esc(b.billing_status)}</span></td>
            <td>${trackHtml(b)}</td>
            ${canManageBanks ? `<td style="white-space:nowrap;"><button class="btn btn-soft btn-sm" onclick="window._openBankModal(${b.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteBank(${b.id})">✕</button></td>` : ''}
          </tr>
        `).join('') || `<tr><td colspan="5" style="text-align:center;color:#64748B;padding:20px;">No matching banks</td></tr>`;
      }
    };
    $('masterSearch').addEventListener('input', draw);
    draw();
  }

  function openQuickAddDsa(fillPrefix) {
    const dsaName = prompt('Enter New DSA Name:');
    if (!dsaName || !dsaName.trim()) return;
    const dsaCode = prompt('Enter DSA Code (e.g. RK035001):');
    if (!dsaCode || !dsaCode.trim()) return;
    api('/api/masters/dsas', {
      method: 'POST',
      body: { dsa_name: dsaName.trim(), dsa_code: dsaCode.trim().toUpperCase() },
    }).then((created) => {
      STATE.dsas.unshift(created);
      toast(`DSA "${created.dsa_name}" added!`, 'success');
      if (fillPrefix) {
        if ($(`${fillPrefix}_dsaname`)) $(`${fillPrefix}_dsaname`).value = created.dsa_name;
        if ($(`${fillPrefix}_dsacode`)) $(`${fillPrefix}_dsacode`).value = created.dsa_code;
      } else if (STATE.currentView === 'masters') renderMasters();
    }).catch((err) => toast(err.message, 'error'));
  }

  function openDsaModal(dsaId) {
    const existing = dsaId ? STATE.dsas.find((x) => x.id === dsaId) : null;
    openModal(
      existing ? 'Edit DSA Details' : 'Add New DSA',
      `
        <div class="form-group"><label class="form-label">DSA Name *</label><input id="dm_name" class="input" value="${esc(existing?.dsa_name || '')}" required /></div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">DSA Code *</label><input id="dm_code" class="input" value="${esc(existing?.dsa_code || '')}" required /></div>
          <div class="form-group"><label class="form-label">PAN Number</label><input id="dm_pan" class="input" value="${esc(existing?.pan_no || '')}" /></div>
        </div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveDsaModalBtn">${existing ? 'Save Changes' : 'Add DSA'}</button>`
    );
    $('saveDsaModalBtn').addEventListener('click', async () => {
      try {
        const res = await api(existing ? `/api/masters/dsas/${existing.id}` : '/api/masters/dsas', {
          method: existing ? 'PUT' : 'POST',
          body: { dsa_name: $('dm_name').value, dsa_code: $('dm_code').value, pan_no: $('dm_pan').value },
        });
        if (existing) Object.assign(existing, res);
        else STATE.dsas.unshift(res);
        closeModal();
        toast('DSA saved!', 'success');
        renderMasters();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  function openBankModal(bankId) {
    const existing = bankId ? STATE.banks.find((x) => x.id === bankId) : null;
    openModal(
      existing ? 'Edit Banker & Code' : 'Add New Banker & Code (Admin Only)',
      `
        <div class="form-group"><label class="form-label">Bank / NBFC Name *</label><input id="bk_name" class="input" value="${esc(existing?.bank_name || '')}" required /></div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Bank Code *</label><input id="bk_code" class="input" value="${esc(existing?.bank_code || '')}" required placeholder="CUST00310" /></div>
          <div class="form-group"><label class="form-label">Billing Status</label><select id="bk_status" class="select"><option value="CENTRALIZE" ${existing?.billing_status === 'CENTRALIZE' ? 'selected' : ''}>CENTRALIZE</option><option value="DECENTRALIZE" ${existing?.billing_status === 'DECENTRALIZE' ? 'selected' : ''}>DECENTRALIZE</option></select></div>
        </div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveBankBtn">${existing ? 'Save Changes' : 'Create Banker'}</button>`
    );
    $('saveBankBtn').addEventListener('click', async () => {
      try {
        const res = await api(existing ? `/api/masters/banks/${existing.id}` : '/api/masters/banks', {
          method: existing ? 'PUT' : 'POST',
          body: { bank_name: $('bk_name').value, bank_code: $('bk_code').value, billing_status: $('bk_status').value },
        });
        if (existing) Object.assign(existing, res);
        else STATE.banks.push(res);
        closeModal();
        toast('Banker saved!', 'success');
        renderMasters();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  // ==================== 8. PROFILES (CREATE, FULL EDIT #8, APPROVE) ====================
  let cachedProfiles = [];

  async function renderProfiles() {
    $('mainContent').innerHTML = `<div class="card"><div class="card-body" style="text-align:center;color:#64748B;">Loading Profiles...</div></div>`;
    try {
      cachedProfiles = await api('/api/profiles');
      const pending = cachedProfiles.filter((p) => p.approval_status === 'PENDING');
      const isSuper = STATE.user.permissions.can_approve_profile;

      $('mainContent').innerHTML = `
        <div class="info-banner">
          <span>🏛️ <strong>Hierarchy:</strong> Super Admin → Admin → Senior Vertical Head → Vertical Head → South Vertical Head → Head P&amp;L Manager → P&amp;L / Branch Manager → Employee.</span>
          <button class="btn btn-primary btn-sm" onclick="window._openProfileModal(null)">+ Add Employee / Manager</button>
        </div>

        ${pending.length ? `
          <div class="card" style="border-color:#FDE68A;">
            <div class="card-header" style="background:#FFFBEB;"><h3 class="card-title" style="color:#92400E;">⏳ Pending Super Admin Profile Approvals (${pending.length})</h3></div>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>Name &amp; Username</th><th>Role &amp; Branch</th><th>Reports To</th><th class="num">Monthly CTC</th><th>Created By</th><th>Action</th></tr></thead>
                <tbody>
                  ${pending.map((p) => `
                    <tr>
                      <td><strong>${esc(p.full_name)}</strong><div style="font-size:11px;color:#64748B;">@${esc(p.username)}</div></td>
                      <td><span class="badge badge-blue">${esc(p.role_label)}</span><div style="font-size:11px;color:#64748B;">${esc(p.branch_name)}</div></td>
                      <td>${esc(p.parent_name || 'Head Office')}</td>
                      <td class="num">${fmtINR(p.monthly_ctc)}</td>
                      <td>${esc(p.created_by_name)}</td>
                      <td>${isSuper ? `<button class="btn btn-success btn-sm" onclick="window._approveProfile(${p.id},'APPROVE')">✓ Approve</button> <button class="btn btn-danger btn-sm" onclick="window._approveProfile(${p.id},'REJECT')">✕ Reject</button>` : '<span class="badge badge-amber">Waiting Super Admin</span>'}</td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>` : ''}

        <div class="card">
          <div class="card-header"><h3 class="card-title">All Profiles (${cachedProfiles.length})</h3></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Name &amp; Username</th><th>Role</th><th>Branch / Loc</th><th>Reports To</th><th class="num">Monthly CTC</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                ${cachedProfiles.map((p) => `
                  <tr>
                    <td><strong>${esc(p.full_name)}</strong><div style="font-size:11px;color:#64748B;">@${esc(p.username)} • ${esc(p.emp_code || '-')}</div></td>
                    <td><span class="badge badge-blue">${esc(p.role_label)}</span></td>
                    <td>${esc(p.branch_name || '-')} (${esc(p.location)})</td>
                    <td>${esc(p.parent_name || '-')}</td>
                    <td class="num">${fmtINR(p.monthly_ctc)}</td>
                    <td><span class="badge ${p.approval_status === 'APPROVED' ? 'badge-emerald' : p.approval_status === 'PENDING' ? 'badge-amber' : 'badge-rose'}">${esc(p.approval_status)}</span></td>
                    <td><button class="btn btn-soft btn-sm" onclick="window._openProfileModal(${p.id})">Edit</button></td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (err) { toast(err.message, 'error'); }
  }

  function openProfileModal(profileId) {
    const existing = profileId ? cachedProfiles.find((x) => x.id === profileId) : null;
    const isSuper = STATE.user.permissions.can_approve_profile;
    openModal(
      existing ? `Edit Profile — ${existing.full_name}` : 'Create Employee / Manager Profile',
      `
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Full Name *</label><input id="pf_name" class="input" value="${esc(existing?.full_name || '')}" required /></div>
          <div class="form-group"><label class="form-label">Login Username *</label><input id="pf_user" class="input" value="${esc(existing?.username || '')}" ${existing ? 'disabled' : 'required'} /></div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">${existing ? 'Reset Password (optional)' : 'Password *'}</label><input id="pf_pass" class="input" value="${existing ? '' : '123456'}" placeholder="${existing ? 'Leave blank to keep' : ''}" /></div>
          <div class="form-group">
            <label class="form-label">Role *</label>
            <select id="pf_role" class="select">
              ${isSuper ? `<option value="ADMIN" ${existing?.role === 'ADMIN' ? 'selected' : ''}>Admin</option>` : ''}
              <option value="SR_VERTICAL_HEAD" ${existing?.role === 'SR_VERTICAL_HEAD' ? 'selected' : ''}>Senior Vertical Head</option>
              <option value="VERTICAL_HEAD" ${existing?.role === 'VERTICAL_HEAD' ? 'selected' : ''}>Vertical Head</option>
              <option value="SOUTH_VERTICAL_HEAD" ${existing?.role === 'SOUTH_VERTICAL_HEAD' ? 'selected' : ''}>South Vertical Head</option>
              <option value="HEAD_PNL_MANAGER" ${existing?.role === 'HEAD_PNL_MANAGER' ? 'selected' : ''}>Head P&amp;L Manager</option>
              <option value="PNL_MANAGER" ${(!existing || existing.role === 'PNL_MANAGER') ? 'selected' : ''}>P&amp;L Manager / Branch Manager</option>
              <option value="EMPLOYEE" ${existing?.role === 'EMPLOYEE' ? 'selected' : ''}>Employee</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Reports To</label>
            <select id="pf_parent" class="select">
              <option value="">Head Office</option>
              ${STATE.visibleUsers.map((vu) => `<option value="${vu.id}" ${existing && existing.parent_id === vu.id ? 'selected' : ''}>${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Emp Code</label><input id="pf_ecode" class="input" value="${esc(existing?.emp_code || '')}" /></div>
          <div class="form-group"><label class="form-label">Branch Name</label><input id="pf_branch" class="input" value="${esc(existing?.branch_name || '')}" /></div>
          <div class="form-group"><label class="form-label">Monthly Salary CTC (₹)</label><input id="pf_ctc" class="input" type="number" value="${existing?.monthly_ctc ?? ''}" placeholder="Enter CTC" /></div>
        </div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveProfBtn">${existing ? 'Save Profile' : 'Create Profile'}</button>`
    );
    $('saveProfBtn').addEventListener('click', async () => {
      try {
        const body = {
          full_name: $('pf_name').value, username: $('pf_user').value, password: $('pf_pass').value,
          role: $('pf_role').value, parent_id: $('pf_parent').value || null,
          emp_code: $('pf_ecode').value, branch_name: $('pf_branch').value, monthly_ctc: $('pf_ctc').value || 0,
        };
        const res = await api(existing ? `/api/profiles/${existing.id}` : '/api/profiles', { method: existing ? 'PUT' : 'POST', body });
        closeModal();
        toast(res.message || 'Profile updated!', 'success');
        const me = await api('/api/auth/me');
        STATE.visibleUsers = me.visible_users || [];
        setupShell();
        renderProfiles();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  async function approveProfile(id, action) {
    const remarks = action === 'REJECT' ? (prompt('Rejection remarks:') || '') : 'Approved by Super Admin';
    try {
      await api(`/api/profiles/${id}/approve`, { method: 'POST', body: { action, remarks } });
      toast(`Profile ${action === 'APPROVE' ? 'approved' : 'rejected'}!`, 'success');
      const me = await api('/api/auth/me');
      STATE.visibleUsers = me.visible_users || [];
      updatePendingBadges(me.pending_approvals);
      setupShell();
      renderProfiles();
    } catch (err) { toast(err.message, 'error'); }
  }

  // ==================== 9. AUDIT LOG & P&L RULES ====================
  async function renderAuditAndRules() {
    $('mainContent').innerHTML = `<div class="card"><div class="card-body" style="text-align:center;color:#64748B;">Loading Audit Trail...</div></div>`;
    try {
      const [settings, logs] = await Promise.all([api('/api/settings'), api('/api/audit-logs')]);
      $('mainContent').innerHTML = `
        <div class="card">
          <div class="card-header"><h3 class="card-title">Editable P&amp;L Percentage Rules</h3></div>
          <div class="card-body">
            <div class="form-grid-3">
              <div class="form-group"><label class="form-label">Mandatory Company Profit %</label><input id="st_comp" class="input" type="number" step="0.5" value="${settings.company_profit_pct}" /></div>
              <div class="form-group"><label class="form-label">Business Payout Pool % (Auto)</label><input class="input" value="${settings.manager_payout_pct}%" disabled /></div>
              <div class="form-group"><label class="form-label">Default Recovery TDS % (SDSR/NF/PBS)</label><input id="st_tds" class="input" type="number" step="0.5" value="${settings.tds_retention_pct}" /></div>
            </div>
            <button id="saveSettingsBtn" class="btn btn-primary btn-sm">Save Rules</button>
          </div>
        </div>
        <div class="card">
          <div class="card-header"><h3 class="card-title">Complete Activity &amp; Update Audit Log (Last ${logs.length})</h3></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Timestamp</th><th>User &amp; Role</th><th>Action</th><th>Table #ID</th><th>Old → New Details</th></tr></thead>
              <tbody>
                ${logs.map((l) => `
                  <tr>
                    <td style="white-space:nowrap;font-size:11.5px;">${esc(l.created_at)}</td>
                    <td><strong>${esc(l.changed_by_name)}</strong><div style="font-size:10.5px;color:#64748B;">${esc(l.changed_by_role)}</div></td>
                    <td><span class="badge badge-blue">${esc(l.action)}</span></td>
                    <td>${esc(l.table_name)} #${l.record_id}</td>
                    <td style="font-size:11px;max-width:380px;word-break:break-word;">
                      ${l.reason ? `<div><strong>Note:</strong> ${esc(l.reason)}</div>` : ''}
                      ${l.new_data ? `<div style="color:#059669;">New: ${esc(l.new_data)}</div>` : ''}
                      ${l.old_data ? `<div style="color:#64748B;">Old: ${esc(l.old_data)}</div>` : ''}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
      $('saveSettingsBtn').addEventListener('click', async () => {
        try {
          await api('/api/settings', { method: 'PUT', body: { company_profit_pct: $('st_comp').value, tds_retention_pct: $('st_tds').value } });
          toast('P&L rules saved!', 'success');
          renderAuditAndRules();
        } catch (err) { toast(err.message, 'error'); }
      });
    } catch (err) { toast(err.message, 'error'); }
  }

  // ==================== 10. SIMPLE CLEAN UPDATES PAGE ====================
  async function renderUpdates() {
    $('mainContent').innerHTML = `<div class="card" style="max-width:660px;"><div class="card-body" style="text-align:center;color:#64748B;padding:28px;">Checking for updates...</div></div>`;
    try {
      const info = await api('/api/updates/check');
      if (info.has_update) $('updateAvailBadge')?.classList.remove('hidden');
      else $('updateAvailBadge')?.classList.add('hidden');
      const changes = (info.changes || []).map((c) => `<li style="margin-bottom:8px;color:#1E293B;">${esc(c)}</li>`).join('');
      const badge = info.has_update
        ? `<span class="badge badge-emerald">Update Available — v${esc(info.latest_version)}</span>`
        : `<span class="badge badge-blue">Up to Date — v${esc(info.current_version)}</span>`;

      $('mainContent').innerHTML = `
        <div class="card" style="max-width:680px;">
          <div class="card-header">
            <div><h3 class="card-title">Software Update</h3><p class="card-sub">Current Version: v${esc(info.current_version)}${info.release_date ? ' • Released ' + esc(info.release_date) : ''}</p></div>
            <div style="display:flex;gap:8px;align-items:center;">${badge}<button class="btn btn-outline btn-sm" onclick="window._nav('updates')">↻ Check</button></div>
          </div>
          <div class="card-body">
            ${!info.ok ? `<div class="warn-banner">Could not connect to update server. Check internet and click <strong>Check</strong> again.</div>` : ''}
            <div style="font-size:13px;font-weight:700;color:#0F172A;margin-bottom:10px;">What's Changed:</div>
            <ul style="margin:0 0 20px;padding-left:20px;line-height:1.6;">${changes || '<li>Latest improvements.</li>'}</ul>
            <div id="updateProgressBox" class="hidden" style="margin-bottom:16px;">
              <div id="updateProgressMsg" style="font-size:13px;font-weight:600;color:var(--primary);margin-bottom:6px;">Preparing update...</div>
              <div class="meter-track" style="height:10px;"><div id="updateProgressBar" class="meter-fill" style="width:5%;background:var(--primary);"></div></div>
            </div>
            <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
              <button id="downloadUpdateBtn" class="btn btn-primary" ${!info.ok ? 'disabled' : ''}>⬇ ${info.has_update ? `Download & Install v${esc(info.latest_version)}` : `Re-Download Latest (v${esc(info.latest_version)})`}</button>
              <span style="font-size:12px;color:#64748B;">Old data is backed up automatically &amp; stays connected after update.</span>
            </div>
          </div>
        </div>
      `;
      $('downloadUpdateBtn')?.addEventListener('click', startInAppUpdate);
    } catch (err) { toast(err.message, 'error'); }
  }

  async function startInAppUpdate() {
    const btn = $('downloadUpdateBtn'), box = $('updateProgressBox'), msgEl = $('updateProgressMsg'), barEl = $('updateProgressBar');
    if (btn) btn.disabled = true;
    if (box) box.classList.remove('hidden');
    try {
      await api('/api/updates/install', { method: 'POST' });
      const poll = setInterval(async () => {
        try {
          const st = await api('/api/updates/status');
          if (msgEl) msgEl.textContent = st.message || 'Updating...';
          if (barEl) barEl.style.width = `${st.progress || 10}%`;
          if (st.status === 'error') { clearInterval(poll); toast(st.error || 'Update failed', 'error'); if (btn) btn.disabled = false; }
          else if (st.status === 'done') {
            clearInterval(poll);
            if (msgEl) msgEl.textContent = 'Backup done! Installing update & restarting app...';
            if (barEl) { barEl.style.width = '100%'; barEl.style.background = 'var(--emerald)'; }
            const waitRestart = setInterval(async () => {
              try { const r = await fetch('/api/auth/me', { cache: 'no-store' }); if (r.ok) { clearInterval(waitRestart); window.location.reload(); } } catch (_) {}
            }, 2500);
          }
        } catch (_) { if (msgEl) msgEl.textContent = 'Installing new version & reconnecting your database...'; }
      }, 900);
    } catch (err) { toast(err.message, 'error'); if (btn) btn.disabled = false; }
  }

  function renderMobileMore() {
    const u = STATE.user;
    $('mainContent').innerHTML = `
      <div class="card"><div class="card-body">
        <div style="font-weight:700;font-size:15px;">${esc(u.full_name)}</div>
        <div style="font-size:12px;color:var(--primary);margin-bottom:14px;">${esc(u.role_label)}</div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          <button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('salaries')">💰 Salary &amp; Justification</button>
          <button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('expenses')">🧾 Monthly Expenses &amp; Old Balance</button>
          <button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('masters')">🏦 DSAs &amp; Bankers</button>
          ${u.permissions.can_create_profile ? `<button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('profiles')">👥 Profiles &amp; Approvals</button>` : ''}
          ${u.permissions.can_view_audit ? `<button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('audit')">🛡️ Audit Log &amp; Rules</button>` : ''}
          <button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('updates')">🔄 App Updates (v${esc(STATE.appVersion)})</button>
          <button class="btn btn-soft btn-block" style="justify-content:flex-start;" onclick="window._exportExcel()">⬇ Export Excel (.xlsx)</button>
          <button class="btn btn-danger btn-block" style="justify-content:flex-start;" onclick="window._logout()">🚪 Sign Out</button>
        </div>
      </div></div>
    `;
  }

  // ==================== GLOBAL HANDLERS ====================
  window._nav = navigate;
  window._closeModal = closeModal;
  window._openBreakdown = openBreakdownModal;
  window._openNewCaseModal = openNewCaseModal;
  window._openEditCaseModal = openEditCaseModal;
  window._openDsaPaymentModal = openDsaPaymentModal;
  window._deleteCase = deleteCase;
  window._setRecTab = (t) => { STATE.recoveryTab = t; renderRecoveries(); };
  window._openRecoveryModal = openRecoveryModal;
  window._deleteRecovery = deleteRecovery;
  window._setReportTab = (t) => { STATE.reportTab = t; renderReports(); };
  window._setExpTab = (t) => { STATE.expenseTab = t; renderExpensesAndOldAdj(); };
  window._openExpenseModal = openExpenseModal;
  window._deleteExpense = async (id) => { if (!confirm('Delete expense?')) return; await api(`/api/expenses/${id}`, { method: 'DELETE' }); toast('Deleted.', 'success'); renderExpensesAndOldAdj(); };
  window._openOldAdjModal = openOldAdjModal;
  window._deleteOldAdj = async (id) => { if (!confirm('Delete old balance adjustment?')) return; await api(`/api/old-adjustments/${id}`, { method: 'DELETE' }); toast('Deleted.', 'success'); if (STATE.currentView === 'recoveries') renderRecoveries(); else renderExpensesAndOldAdj(); };
  window._carryForward = (uid, name, amt) => openOldAdjModal(null, { userId: uid, fromMonth: STATE.month, targetMonth: nextMonthStr(STATE.month), amount: amt, remarks: `Shortfall carried forward from ${STATE.month} (${name})` });
  window._openAddSalaryModal = openAddSalaryModal;
  window._openEditSalaryModal = openEditSalaryModal;
  window._approveSalaryJust = approveSalaryJust;
  window._copySalaryMonth = copySalaryMonth;
  window._deleteSalary = async (id) => { if (!confirm('Delete salary entry?')) return; await api(`/api/salaries/${id}`, { method: 'DELETE' }); toast('Deleted.', 'success'); renderSalaries(); };
  window._setMastersTab = (t) => { STATE.mastersTab = t; renderMasters(); };
  window._openQuickAddDsa = openQuickAddDsa;
  window._openDsaModal = openDsaModal;
  window._deleteDsa = async (id) => { if (!confirm('Delete DSA?')) return; await api(`/api/masters/dsas/${id}`, { method: 'DELETE' }); STATE.dsas = STATE.dsas.filter((d) => d.id !== id); toast('Deleted.', 'success'); renderMasters(); };
  window._openBankModal = openBankModal;
  window._deleteBank = async (id) => { if (!confirm('Delete Bank?')) return; await api(`/api/masters/banks/${id}`, { method: 'DELETE' }); STATE.banks = STATE.banks.filter((b) => b.id !== id); toast('Deleted.', 'success'); renderMasters(); };
  window._openProfileModal = openProfileModal;
  window._approveProfile = approveProfile;
  window._exportExcel = () => { window.location.href = `/api/export/excel?${scopeParams()}`; };
  window._switchMonth = (mo) => { STATE.month = mo; $('monthPicker').value = mo; navigate('dashboard'); };
  window._setScope = (uid) => { STATE.viewUserId = uid || ''; $('scopeSelect').value = STATE.viewUserId; updateScopePill(); navigate('dashboard'); };
  window._logout = async () => { await api('/api/auth/logout', { method: 'POST' }); STATE.user = null; bootstrap(); };

  $('loginForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    $('loginError').classList.add('hidden');
    try {
      await api('/api/auth/login', { method: 'POST', body: { username: $('loginUsername').value.trim(), password: $('loginPassword').value } });
      await bootstrap();
    } catch (err) { $('loginError').textContent = err.message; $('loginError').classList.remove('hidden'); }
  });
  document.querySelectorAll('#sidebarNav .nav-item, #mobileBottomNav .m-nav-btn').forEach((btn) => btn.addEventListener('click', () => navigate(btn.dataset.view)));
  $('monthPicker').addEventListener('change', (e) => { if (e.target.value) { STATE.month = e.target.value; navigate(STATE.currentView); } });
  $('scopeSelect').addEventListener('change', (e) => window._setScope(e.target.value));
  $('exportExcelBtn').addEventListener('click', window._exportExcel);
  $('newCaseTopBtn').addEventListener('click', openNewCaseModal);
  $('mobileMenuBtn').addEventListener('click', () => navigate('more'));
  $('logoutBtn').addEventListener('click', window._logout);
  $('modalCloseBtn').addEventListener('click', closeModal);
  $('modalBackdrop').addEventListener('click', (e) => { if (e.target === $('modalBackdrop')) closeModal(); });

  bootstrap();
})();
