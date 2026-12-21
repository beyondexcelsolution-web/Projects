(() => {
  'use strict';

  const STATE = {
    user: null,
    appVersion: '2.2.0',
    month: '2026-10',
    months: ['2026-10'],
    viewUserId: '',
    visibleUsers: [],
    pending: { profiles: 0, justifications: 0, total: 0 },
    currentView: 'dashboard',
    recoveryTab: 'ADJUSTMENT',
    reportTab: 'manager',
    expenseTab: 'branch',
    mastersTab: 'dsas',
    banks: [],
    products: [],
    dsas: [],
  };

  const RECOVERY_META = {
    ADJUSTMENT: {
      label: 'Adjustments (Missed)',
      title: 'Adjustments (Missed Cases)',
      desc: 'Missed or resolved prior-month P&L adjustments tracked separately so nothing is missed.',
      badge: 'badge-indigo',
    },
    SDSR: {
      label: 'SDSR',
      title: 'SDSR — Short Disbursed & Short Revenue',
      desc: 'Cases where actual disbursal or bank payout % was lower than estimated — revenue shortfall deducted from Manager P&L.',
      badge: 'badge-amber',
    },
    PBS: {
      label: 'PBS',
      title: 'PBS — Paid Before Subvention',
      desc: 'Paid to DSA on banker confirmation, but central billing not found — retention deducted from P&L & DN recovery tracked.',
      badge: 'badge-rose',
    },
    NF: {
      label: 'NF',
      title: 'NF — Not Found Cases',
      desc: 'Cases not found in central billing — retention adjusted from the respective Manager P&L.',
      badge: 'badge-blue',
    },
    CLASH: {
      label: 'Clash Cases',
      title: 'Clash Cases — Case Clash from Other P&L',
      desc: 'Duplicate / contested cases claimed by another P&L unit — retention adjusted from Manager P&L.',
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

  function openModal(title, bodyHtml, footerHtml = '') {
    $('modalTitle').textContent = title;
    $('modalBody').innerHTML = bodyHtml;
    $('modalFooter').innerHTML = footerHtml;
    $('modalBackdrop').classList.remove('hidden');
  }

  function closeModal() {
    $('modalBackdrop').classList.add('hidden');
    $('modalBody').innerHTML = '';
    $('modalFooter').innerHTML = '';
  }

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
      STATE.appVersion = me.app_version || '2.2.0';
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
      // Silent background update badge check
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
    if (pb) {
      pb.textContent = STATE.pending.profiles;
      pb.classList.toggle('hidden', !STATE.pending.profiles);
    }
    if (jb) {
      jb.textContent = STATE.pending.justifications;
      jb.classList.toggle('hidden', !STATE.pending.justifications);
    }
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
    recoveries: 'Adjustments, SDSR, PBS, NF & Clash Cases',
    salaries: 'Employee Salary & Salary Justification',
    expenses: 'Monthly Branch Expenses & Old Adjustments',
    masters: 'DSAs & Bankers Master',
    profiles: 'Org Hierarchy Profiles & Approvals',
    audit: 'Audit Log & P&L Rules',
    updates: 'App Updates',
    more: 'Menu & Settings',
  };

  function navigate(view) {
    STATE.currentView = view;
    $('pageTitle').textContent = VIEW_TITLES[view] || 'P&L Manager';

    document.querySelectorAll('#sidebarNav .nav-item').forEach((b) => {
      b.classList.toggle('active', b.dataset.view === view);
    });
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

  // ==================== 1. P&L DASHBOARD (90% POOL / 10% PROFIT) ====================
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
            <span><strong>🔔 ${data.pending_approvals.justifications} Salary Justification Entry</strong> awaiting mandatory Super Admin approval (${fmtINR(p.salary_justification_pending)}).</span>
            <button class="btn btn-primary btn-sm" onclick="window._nav('salaries')">Review Salary Justification →</button>
          </div>`;
      }
      if (STATE.user.permissions.can_approve_profile && data.pending_approvals.profiles > 0) {
        alertsHtml += `
          <div class="info-banner" style="background:#EFF6FF;border-color:#BFDBFE;color:#1E3A8A;">
            <span><strong>👥 ${data.pending_approvals.profiles} New P&amp;L Profile(s)</strong> created by Admin awaiting Super Admin approval.</span>
            <button class="btn btn-primary btn-sm" onclick="window._nav('profiles')">Review Profiles →</button>
          </div>`;
      }

      const netClass = p.manager_net_profit >= 0 ? 'row-profit' : 'row-loss';
      const quickMonths = Array.from(new Set(['2026-09', '2026-10', '2026-11', '2026-12', STATE.month])).sort();
      const monthWiseRows = data.month_wise || [];

      $('mainContent').innerHTML = `
        ${alertsHtml}

        <!-- Month-wise P&L Selector & Direct Dashboard Entry Strip -->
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

        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">Total Business (${p.case_count} cases)</div>
            <div class="kpi-value">${fmtCr(p.total_disbursal)}</div>
            <div class="kpi-sub">Billing: <strong style="color:var(--primary);">${fmtINR(p.total_revenue, 2)}</strong></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Mandatory Company Profit (${p.company_profit_pct}%)</div>
            <div class="kpi-value" style="color:var(--emerald);">${fmtINR(p.company_profit_10, 2)}</div>
            <div class="kpi-sub">${p.manager_payout_pct}% Manager Pool: <strong>${fmtINR(p.payout_pool_90, 2)}</strong></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Salary &amp; Justification (Separate)</div>
            <div class="kpi-value">${fmtINR(p.salary_ctc)}</div>
            <div class="kpi-sub">Salary Justif. Approved: <strong>${fmtINR(p.salary_justification)}</strong> ${p.salary_justification_pending > 0 ? `<span class="badge badge-amber">Pending ${fmtINR(p.salary_justification_pending)}</span>` : ''}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Manager Net Profit (within ${p.manager_payout_pct}% Pool)</div>
            <div class="kpi-value" style="color:${p.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(p.manager_net_profit, 2)}</div>
            <div class="kpi-sub">Old Adj: ${fmtINR(p.old_adjustments)} • 5-Col Recov: ${fmtINR(p.total_recoveries)}</div>
          </div>
        </div>

        <div class="two-col">
          <!-- Unified P&L Statement (90% / 10% Model) -->
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">P&amp;L Statement — ${esc(STATE.month)}</h3>
                <p class="card-sub">90% Manager/DSA Pool • Mandatory 10% Company Profit • Separate Expenses &amp; 5-Col Adjustments</p>
              </div>
              <button class="btn btn-outline btn-sm" onclick="window._exportExcel()">⬇ Export .xlsx</button>
            </div>
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>Particulars</th><th class="num">Amount (₹)</th></tr></thead>
                <tbody>
                  <tr class="row-highlight">
                    <td><strong>Total Bank Billing (Revenue)</strong></td>
                    <td class="num"><strong>${fmtINR(p.total_revenue, 2)}</strong></td>
                  </tr>
                  <tr style="background:#ECFDF5;">
                    <td><strong>Less: Mandatory Company Profit (${p.company_profit_pct}%)</strong></td>
                    <td class="num"><strong style="color:var(--emerald);">${fmtINR(p.company_profit_10, 2)}</strong></td>
                  </tr>
                  <tr class="row-highlight">
                    <td><strong>Available ${p.manager_payout_pct}% Manager / DSA Payout Pool</strong></td>
                    <td class="num"><strong>${fmtINR(p.payout_pool_90, 2)}</strong></td>
                  </tr>
                  <tr><td colspan="2" style="background:#F8FAFC;font-size:11px;font-weight:700;color:#475569;text-transform:uppercase;">Expenses Managed Within ${p.manager_payout_pct}% Pool</td></tr>
                  <tr><td>DSA Payout <span style="font-size:11px;color:#64748B;">(Paid: ${fmtINR(p.dsa_paid_amount)} • Unpaid: ${fmtINR(p.dsa_unpaid_amount)})</span></td><td class="num">${fmtINR(p.dsa_payout, 2)}</td></tr>
                  <tr><td><strong>Employee Salary (Actual CTC — ${p.salary_emp_count} staff)</strong></td><td class="num"><strong>${fmtINR(p.salary_ctc, 2)}</strong></td></tr>
                  <tr>
                    <td>
                      <strong>Salary Justification (Approved)</strong>
                      ${p.salary_justification_months ? `<span class="badge badge-indigo">Month: ${esc(p.salary_justification_months)}</span>` : ''}
                      ${p.salary_justification_pending > 0 ? `<span class="badge badge-amber">Pending Approval: ${fmtINR(p.salary_justification_pending)}</span>` : ''}
                      ${STATE.user.permissions.can_manage_salary ? ` <button class="btn btn-soft btn-sm" style="padding:2px 7px;font-size:11px;margin-left:4px;" onclick="window._nav('salaries')">+ Manage Month</button>` : ''}
                    </td>
                    <td class="num"><strong>${fmtINR(p.salary_justification, 2)}</strong></td>
                  </tr>
                  <tr><td>Rental Expenses</td><td class="num">${fmtINR(p.rent, 2)}</td></tr>
                  <tr><td>Office Expenses</td><td class="num">${fmtINR(p.office_expenses, 2)}</td></tr>
                  <tr><td>Travel Expenses</td><td class="num">${fmtINR(p.travelling_expenses, 2)}</td></tr>
                  <tr><td>Rent Advance</td><td class="num">${fmtINR(p.rental_advance, 2)}</td></tr>
                  <tr><td>Other Expenses</td><td class="num">${fmtINR(p.other_expenses, 2)}</td></tr>
                  <tr>
                    <td>
                      <strong>Old Balance Adjustments (Carry Forward)</strong> (${p.old_adj_count})
                      ${p.old_adjustment_months ? `<span class="badge badge-amber">From Month: ${esc(p.old_adjustment_months)}</span>` : ''}
                      ${STATE.user.permissions.can_manage_old_adjustments ? ` <button class="btn btn-soft btn-sm" style="padding:2px 7px;font-size:11px;margin-left:4px;" onclick="window._openOldAdjModal(null)">+ Add Old Balance</button>` : ''}
                    </td>
                    <td class="num" style="color:var(--amber);"><strong>${fmtINR(p.old_adjustments, 2)}</strong></td>
                  </tr>
                  <tr><td colspan="2" style="background:#F8FAFC;font-size:11px;font-weight:700;color:#475569;text-transform:uppercase;">Separate Adjustment &amp; Recovery Columns</td></tr>
                  <tr><td>Adjustments (Missed) (${p.missed_adj_count})</td><td class="num" style="color:var(--rose);">${fmtINR(p.missed_adjustments, 2)}</td></tr>
                  <tr><td>SDSR — Short Disbursed &amp; Short Revenue (${p.sdsr_count})</td><td class="num" style="color:var(--rose);">${fmtINR(p.sdsr_retention, 2)}</td></tr>
                  <tr><td>PBS — Paid Before Subvention (${p.pbs_count}) <span style="font-size:11px;color:#64748B;">(DN: ${fmtINR(p.pbs_dsa_recovery)})</span></td><td class="num" style="color:var(--rose);">${fmtINR(p.pbs_retention, 2)}</td></tr>
                  <tr><td>NF — Not Found Cases (${p.nf_count})</td><td class="num" style="color:var(--rose);">${fmtINR(p.nf_retention, 2)}</td></tr>
                  <tr><td>Clash Cases (${p.clash_count})</td><td class="num" style="color:var(--rose);">${fmtINR(p.clash_cases, 2)}</td></tr>
                  <tr class="row-highlight">
                    <td><strong>Total Pool Expenses &amp; Adjustments</strong></td>
                    <td class="num"><strong>${fmtINR(p.total_pool_expenses, 2)}</strong></td>
                  </tr>
                  <tr class="${netClass}">
                    <td><strong>Manager Net Profit / Balance (${p.manager_payout_pct}% Pool − Expenses)</strong></td>
                    <td class="num"><strong>${fmtINR(p.manager_net_profit, 2)}</strong></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- Right column: Hierarchy Rollup & Product Mix -->
          <div>
            <div class="card">
              <div class="card-header">
                <div>
                  <h3 class="card-title">Manager Hierarchy Rollup</h3>
                  <p class="card-sub">Click any manager to inspect their P&amp;L</p>
                </div>
                <div style="display:flex;gap:6px;">
                  ${STATE.viewUserId ? `<button class="btn btn-soft btn-sm" onclick="window._setScope('')">← Reset</button>` : ''}
                  ${STATE.user.permissions.can_view_reports ? `<button class="btn btn-outline btn-sm" onclick="window._nav('reports')">Full Reports →</button>` : ''}
                </div>
              </div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead>
                    <tr>
                      <th>Manager &amp; Role</th>
                      <th class="num">Business</th>
                      <th class="num">Salary / Justif</th>
                      <th class="num">Net Profit</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${data.team_rollups.length ? data.team_rollups.map((t) => `
                      <tr style="cursor:pointer;" onclick="window._setScope('${t.user_id}')">
                        <td>
                          <strong>${esc(t.full_name)}</strong>
                          <div style="font-size:11px;color:#64748B;">${esc(t.role_label)} • ${t.case_count} cases</div>
                        </td>
                        <td class="num">${fmtCr(t.total_disbursal)}</td>
                        <td class="num">
                          <div>${fmtINR(t.salary_ctc)}</div>
                          <div style="font-size:11px;color:var(--indigo);">Justif: ${fmtINR(t.salary_justification)}</div>
                        </td>
                        <td class="num"><strong style="color:${t.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(t.manager_net_profit)}</strong></td>
                      </tr>
                    `).join('') : `<tr><td colspan="4" style="text-align:center;color:#64748B;padding:20px;">Individual Employee P&amp;L view</td></tr>`}
                  </tbody>
                </table>
              </div>
            </div>

            <div class="card">
              <div class="card-header">
                <div>
                  <h3 class="card-title">Month-wise P&amp;L Overview</h3>
                  <p class="card-sub">Click any month to switch and enter cases / expenses</p>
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
                        <td class="num">${fmtINR(mw.total_branch_expenses + mw.salary_ctc + mw.salary_justification)}</td>
                        <td class="num"><strong style="color:${mw.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(mw.manager_net_profit)}</strong></td>
                      </tr>
                    `).join('') || `<tr><td colspan="4" style="text-align:center;color:#64748B;">Select a month above to begin</td></tr>`}
                  </tbody>
                </table>
              </div>
            </div>

            <div class="card">
              <div class="card-header"><h3 class="card-title">Product Mix (${esc(STATE.month)})</h3></div>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>Product</th><th class="num">Cases</th><th class="num">Business</th><th class="num">Billing</th></tr></thead>
                  <tbody>
                    ${data.products.map((pr) => `
                      <tr>
                        <td><span class="badge badge-blue">${esc(pr.product)}</span></td>
                        <td class="num">${pr.cases}</td>
                        <td class="num">${fmtCr(pr.disbursal)}</td>
                        <td class="num">${fmtINR(pr.billing)}</td>
                      </tr>
                    `).join('') || `<tr><td colspan="4" style="text-align:center;color:#64748B;">No cases for this month</td></tr>`}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      `;
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // ==================== 2. MANAGER-WISE & MONTH-WISE REPORTS (REQ #8 & #15) ====================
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
            <button class="btn btn-outline btn-sm" onclick="window._exportExcel()">⬇ Export Full Excel Report</button>
          </div>` : ''}
        <div class="table-wrap" id="reportTableWrap" style="padding:0;">
          <div style="padding:24px;text-align:center;color:#64748B;">Loading report...</div>
        </div>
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
              <th>Manager &amp; Role</th>
              <th class="num">Business</th>
              <th class="num">Billing</th>
              <th class="num">10% Co. Profit</th>
              <th class="num">DSA Payout</th>
              <th class="num">Salary</th>
              <th class="num">Sal. Justif.</th>
              <th class="num">Expenses</th>
              <th class="num">Old Adj</th>
              <th class="num">Adj (Missed)</th>
              <th class="num">SDSR</th>
              <th class="num">PBS</th>
              <th class="num">NF</th>
              <th class="num">Clash</th>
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
                <td class="num">${fmtINR(m.dsa_payout)}</td>
                <td class="num"><strong>${fmtINR(m.salary_ctc)}</strong></td>
                <td class="num" style="color:var(--indigo);"><strong>${fmtINR(m.salary_justification)}</strong></td>
                <td class="num">${fmtINR(m.total_branch_expenses)}</td>
                <td class="num" style="color:var(--amber);">${fmtINR(m.old_adjustments)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.missed_adjustments)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.sdsr_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.pbs_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.nf_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.clash_cases)}</td>
                <td class="num"><strong style="color:${m.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(m.manager_net_profit)}</strong></td>
                ${isAdmin ? `<td>${m.manager_net_profit < 0 ? `<button class="btn btn-soft btn-sm" onclick="window._carryForward(${m.user_id}, '${esc(m.full_name)}', ${Math.abs(m.manager_net_profit).toFixed(2)})">→ Next Mo</button>` : '-'}</td>` : ''}
              </tr>
            `).join('') || `<tr><td colspan="16" style="text-align:center;color:#64748B;padding:24px;">No manager records found.</td></tr>`}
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
              <th class="num">Sal. Justif.</th>
              <th class="num">Branch Exp.</th>
              <th class="num">Old Adj</th>
              <th class="num">Adj (Missed)</th>
              <th class="num">SDSR</th>
              <th class="num">PBS</th>
              <th class="num">NF</th>
              <th class="num">Clash</th>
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
                <td class="num" style="color:var(--indigo);"><strong>${fmtINR(m.salary_justification)}</strong></td>
                <td class="num">${fmtINR(m.total_branch_expenses)}</td>
                <td class="num" style="color:var(--amber);">${fmtINR(m.old_adjustments)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.missed_adjustments)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.sdsr_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.pbs_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.nf_retention)}</td>
                <td class="num" style="color:var(--rose);">${fmtINR(m.clash_cases)}</td>
                <td class="num"><strong style="color:${m.manager_net_profit >= 0 ? 'var(--emerald)' : 'var(--rose)'};">${fmtINR(m.manager_net_profit)}</strong></td>
              </tr>
            `).join('') || `<tr><td colspan="16" style="text-align:center;color:#64748B;padding:24px;">No monthly data found.</td></tr>`}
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

  // ==================== 3. P&L LOAN CASES (5-COL EDIT + DSA PAYMENT UTR) ====================
  let cachedCases = [];

  async function renderCases() {
    const isAdmin = STATE.user.permissions.can_full_edit;
    const canPay = STATE.user.permissions.can_update_dsa_payment;

    $('mainContent').innerHTML = `
      <div class="info-banner" style="background:${isAdmin ? '#ECFDF5' : '#EFF6FF'};border-color:${isAdmin ? '#A7F3D0' : '#BFDBFE'};color:${isAdmin ? '#065F46' : '#1E3A8A'};">
        <span>
          ${isAdmin
            ? '🛡️ <strong>Admin / Super Admin:</strong> Full edit access + DSA Payment update (Paid / UTR / Date / Paid Amount). All updates tracked.'
            : '🔒 <strong>Post-Entry Lock Active:</strong> You can edit <strong>Loan Amount, Billing %, DSA Name, DSA Code &amp; DSA Payout %</strong>. Other fields require Admin.'}
        </span>
        <button class="btn btn-primary btn-sm" onclick="window._openNewCaseModal()">+ Enter New Loan Case</button>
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
        $('casesTbody').innerHTML = `<tr><td colspan="9" style="text-align:center;color:#64748B;padding:24px;">No cases found for ${esc(STATE.month)}.</td></tr>`;
        $('casesMobileCards').innerHTML = `<div style="text-align:center;color:#64748B;padding:24px;">No cases found.</div>`;
        return;
      }

      const editLabel = isAdmin ? 'Edit' : 'Edit 5 Cols';
      $('casesTbody').innerHTML = cachedCases.map((c, idx) => `
        <tr>
          <td>${idx + 1} 🔒</td>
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
            ${c.payment_status === 'Paid'
              ? `<span class="badge badge-emerald">Paid ${fmtINR(c.paid_amount, 2)}</span>
                 <div style="font-size:10.5px;color:#475569;">UTR: <strong>${esc(c.utr_number)}</strong><br/>Date: ${esc(c.payment_date)}</div>`
              : `<span class="badge badge-amber">Unpaid</span>`}
          </td>
          <td>${trackHtml(c)}</td>
          <td>
            <div style="display:flex;gap:4px;flex-wrap:wrap;">
              <button class="btn btn-soft btn-sm" onclick="window._openEditCaseModal(${c.id})">${editLabel}</button>
              ${canPay ? `<button class="btn btn-outline btn-sm" onclick="window._openDsaPaymentModal(${c.id})">💳 Pay</button>` : ''}
              ${isAdmin ? `<button class="btn btn-danger btn-sm" onclick="window._deleteCase(${c.id})">✕</button>` : ''}
            </div>
          </td>
        </tr>
      `).join('');

      $('casesMobileCards').innerHTML = cachedCases.slice(0, 120).map((c) => `
        <div class="m-card">
          <div class="m-card-top">
            <div>
              <strong>${esc(c.customer_name)}</strong>
              <div style="font-size:11.5px;color:#64748B;">${esc(c.bank_name)} • ${esc(c.product)} • ${esc(c.report_month)}</div>
            </div>
            <span class="badge ${c.payment_status === 'Paid' ? 'badge-emerald' : 'badge-amber'}">${esc(c.payment_status)}</span>
          </div>
          <div class="m-card-grid">
            <div><span>Loan Amount</span><strong>${fmtINR(c.disbursal_amount)}</strong></div>
            <div><span>Billing (${Number(c.bank_payout_pct).toFixed(2)}%)</span><strong style="color:var(--primary);">${fmtINR(c.total_billing, 2)}</strong></div>
            <div><span>DSA (${esc(c.dsa_code || '-')})</span><strong>${esc(c.dsa_name || 'Self')}</strong></div>
            <div><span>DSA Payout</span><strong>${fmtINR(c.dsa_amount, 2)}</strong></div>
          </div>
          ${c.payment_status === 'Paid' ? `<div style="font-size:11px;color:#059669;margin-bottom:6px;">UTR: ${esc(c.utr_number)} • Date: ${esc(c.payment_date)} • Paid: ${fmtINR(c.paid_amount, 2)}</div>` : ''}
          <div style="display:flex;gap:6px;justify-content:flex-end;">
            <button class="btn btn-soft btn-sm" onclick="window._openEditCaseModal(${c.id})">${editLabel}</button>
            ${canPay ? `<button class="btn btn-outline btn-sm" onclick="window._openDsaPaymentModal(${c.id})">💳 Pay DSA</button>` : ''}
          </div>
        </div>
      `).join('');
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
        if (match) {
          if (dsaCodeEl && match.dsa_code) dsaCodeEl.value = match.dsa_code;
          if (billPctEl && !parseFloat(billPctEl.value) && match.default_billing_pct) billPctEl.value = match.default_billing_pct;
          if (dsaPctEl && !parseFloat(dsaPctEl.value) && match.default_dsa_payout_pct) dsaPctEl.value = match.default_dsa_payout_pct;
          recalc();
        }
      });
    }
    $(`${prefix}_btn85`)?.addEventListener('click', () => {
      dsaPctEl.value = (parseFloat(billPctEl.value || 0) * 0.85).toFixed(4).replace(/\.?0+$/, '');
      recalc();
    });
    $(`${prefix}_btn90`)?.addEventListener('click', () => {
      dsaPctEl.value = (parseFloat(billPctEl.value || 0) * 0.90).toFixed(4).replace(/\.?0+$/, '');
      recalc();
    });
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

    openModal(
      'Enter New P&L Loan Case',
      `
        ${bankOptionsHtml()}${dsaOptionsHtml()}
        <form id="newCaseForm">
          <div class="form-grid-3">
            <div class="form-group">
              <label class="form-label">Loan Case Month *</label>
              <input id="nc_month" class="input" type="month" value="${esc(STATE.month)}" required />
            </div>
            <div class="form-group">
              <label class="form-label">Customer / Applicant Name *</label>
              <input id="nc_cust" class="input" required placeholder="Full applicant name" />
            </div>
            <div class="form-group">
              <label class="form-label">Application Number</label>
              <input id="nc_appno" class="input" placeholder="Loan / App ID" />
            </div>
          </div>

          <div class="form-grid-3">
            <div class="form-group">
              <label class="form-label">Bank Name *</label>
              <input id="nc_bank" class="input" list="bankDatalist" required placeholder="Select Bank" />
            </div>
            <div class="form-group">
              <label class="form-label">Product *</label>
              <select id="nc_prod" class="select" required>
                ${STATE.products.map((p) => `<option value="${esc(p.product_code)}" ${p.product_code === 'HL' ? 'selected' : ''}>${esc(p.product_code)} — ${esc(p.product_name)}</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">Location</label>
              <input id="nc_loc" class="input" value="${esc(STATE.user.location || 'TS')}" />
            </div>
          </div>

          <div class="form-grid-3">
            <div class="form-group">
              <label class="form-label">Loan Amount (₹) *</label>
              <input id="nc_disb" class="input" type="number" step="0.01" min="1" required placeholder="e.g. 2500000" />
            </div>
            <div class="form-group">
              <label class="form-label">Billing % (Bank Payout) *</label>
              <input id="nc_billpct" class="input" type="number" step="0.0001" min="0" value="1.0" required />
            </div>
            <div class="form-group">
              <label class="form-label">Sourcing Type</label>
              <select id="nc_src" class="select">
                <option value="Referral">Referral (DSA)</option>
                <option value="Self">Self (Direct)</option>
              </select>
            </div>
          </div>

          <div class="form-grid-3">
            <div class="form-group">
              <label class="form-label">DSA Name <button type="button" class="btn btn-soft btn-sm" style="padding:2px 7px;font-size:11px;" onclick="window._openQuickAddDsa('nc')">+ New DSA</button></label>
              <input id="nc_dsaname" class="input" list="dsaDatalist" placeholder="Type or select DSA" />
            </div>
            <div class="form-group">
              <label class="form-label">DSA Code</label>
              <input id="nc_dsacode" class="input" placeholder="e.g. RK030050" />
            </div>
            <div class="form-group">
              <label class="form-label">
                DSA Payout %
                <span>
                  <button type="button" id="nc_btn85" class="btn btn-outline btn-sm" style="padding:1px 6px;font-size:10.5px;">85%</button>
                  <button type="button" id="nc_btn90" class="btn btn-outline btn-sm" style="padding:1px 6px;font-size:10.5px;">90%</button>
                </span>
              </label>
              <input id="nc_dsapct" class="input" type="number" step="0.0001" min="0" value="0.90" />
            </div>
          </div>

          ${ownerSelect}
          <div id="nc_preview" style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;padding:12px;text-align:center;"></div>
        </form>
      `,
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-primary" id="saveNewCaseBtn">Save &amp; Lock Loan Case</button>
      `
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
        if (chosenMonth !== STATE.month) {
          STATE.month = chosenMonth;
          $('monthPicker').value = chosenMonth;
        }
        toast(`Loan case saved for ${chosenMonth}!`, 'success');
        navigate(STATE.currentView);
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  function openEditCaseModal(caseId) {
    const c = cachedCases.find((x) => x.id === caseId);
    if (!c) return;
    const isAdmin = STATE.user.permissions.can_full_edit;
    const lockAttr = isAdmin ? '' : 'disabled';

    openModal(
      isAdmin ? `Admin Full Edit — Case #${c.id}` : `Loan Lead Edit (5 Editable Fields) — Case #${c.id}`,
      `
        <div class="info-banner" style="background:${isAdmin ? '#ECFDF5' : '#FFFBEB'};border-color:${isAdmin ? '#A7F3D0' : '#FDE68A'};color:${isAdmin ? '#065F46' : '#92400E'};">
          ${isAdmin
            ? '🛡️ Full Admin override enabled. All changes recorded in Audit Log.'
            : '✏️ You can update <strong>Loan Amount, Billing %, DSA Name, DSA Code, and DSA Payout %</strong>. Other fields are locked.'}
        </div>
        ${bankOptionsHtml()}${dsaOptionsHtml()}
        <form id="editCaseForm">
          <div class="form-grid-3">
            <div class="form-group"><label class="form-label">Loan Month ${isAdmin ? '' : '🔒'}</label><input id="ec_month" class="input" type="month" value="${esc(c.report_month)}" ${lockAttr} /></div>
            <div class="form-group"><label class="form-label">Customer Name ${isAdmin ? '' : '🔒'}</label><input id="ec_cust" class="input" value="${esc(c.customer_name)}" ${lockAttr} /></div>
            <div class="form-group"><label class="form-label">App No ${isAdmin ? '' : '🔒'}</label><input id="ec_appno" class="input" value="${esc(c.application_number)}" ${lockAttr} /></div>
          </div>
          <div class="form-grid">
            <div class="form-group"><label class="form-label">Bank Name ${isAdmin ? '' : '🔒'}</label><input id="ec_bank" class="input" list="bankDatalist" value="${esc(c.bank_name)}" ${lockAttr} /></div>
            <div class="form-group"><label class="form-label">Product ${isAdmin ? '' : '🔒'}</label><input id="ec_prod" class="input" value="${esc(c.product)}" ${lockAttr} /></div>
          </div>

          <div style="border:1.5px solid var(--primary-border);background:#F8FAFF;border-radius:12px;padding:14px;margin-bottom:14px;">
            <div style="font-size:12px;font-weight:700;color:var(--primary);margin-bottom:10px;">✏️ Editable Fields (Loan Amount, Billing %, DSA Name, DSA Code, DSA Payout %)</div>
            <div class="form-grid-3">
              <div class="form-group"><label class="form-label">Loan Amount (₹)</label><input id="ec_disb" class="input" type="number" step="0.01" value="${c.disbursal_amount}" /></div>
              <div class="form-group"><label class="form-label">Billing %</label><input id="ec_billpct" class="input" type="number" step="0.0001" value="${c.bank_payout_pct}" /></div>
              <div class="form-group">
                <label class="form-label">DSA Payout % <span><button type="button" id="ec_btn85" class="btn btn-outline btn-sm" style="padding:1px 5px;font-size:10px;">85%</button> <button type="button" id="ec_btn90" class="btn btn-outline btn-sm" style="padding:1px 5px;font-size:10px;">90%</button></span></label>
                <input id="ec_dsapct" class="input" type="number" step="0.0001" value="${c.dsa_payout_pct}" />
              </div>
            </div>
            <div class="form-grid">
              <div class="form-group"><label class="form-label">DSA Name <button type="button" class="btn btn-soft btn-sm" style="padding:2px 7px;font-size:11px;" onclick="window._openQuickAddDsa('ec')">+ New DSA</button></label><input id="ec_dsaname" class="input" list="dsaDatalist" value="${esc(c.dsa_name)}" /></div>
              <div class="form-group"><label class="form-label">DSA Code</label><input id="ec_dsacode" class="input" value="${esc(c.dsa_code)}" /></div>
            </div>
          </div>

          ${isAdmin ? `
            <div class="form-grid">
              <div class="form-group">
                <label class="form-label">Sourcing Type</label>
                <select id="ec_src" class="select">
                  <option value="Referral" ${c.sourcing_type === 'Referral' ? 'selected' : ''}>Referral</option>
                  <option value="Self" ${c.sourcing_type === 'Self' ? 'selected' : ''}>Self</option>
                </select>
              </div>
              <div class="form-group"><label class="form-label">ERP / Audit Remarks</label><input id="ec_erp" class="input" value="${esc(c.erp_remarks)}" /></div>
            </div>
          ` : `<input type="hidden" id="ec_src" value="${esc(c.sourcing_type)}" />`}

          <div class="form-group"><label class="form-label">Change Reason (Audit Log)</label><input id="ec_reason" class="input" placeholder="Why is this being updated?" /></div>
          <div id="ec_preview" style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;padding:12px;text-align:center;"></div>
        </form>
      `,
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-primary" id="saveEditCaseBtn">Save Changes</button>
      `
    );

    wireCaseCalcHelpers('ec');
    $('saveEditCaseBtn').addEventListener('click', async () => {
      try {
        const payload = {
          disbursal_amount: $('ec_disb').value,
          bank_payout_pct: $('ec_billpct').value,
          dsa_name: $('ec_dsaname').value,
          dsa_code: $('ec_dsacode').value,
          dsa_payout_pct: $('ec_dsapct').value,
          edit_reason: $('ec_reason').value,
        };
        if (isAdmin) {
          Object.assign(payload, {
            report_month: $('ec_month').value,
            customer_name: $('ec_cust').value,
            application_number: $('ec_appno').value,
            bank_name: $('ec_bank').value,
            product: $('ec_prod').value,
            sourcing_type: $('ec_src').value,
            erp_remarks: $('ec_erp').value,
          });
        }
        await api(`/api/cases/${caseId}`, { method: 'PUT', body: payload });
        closeModal();
        toast('Case updated & tracked in Audit Log!', 'success');
        renderCases();
      } catch (err) {
        toast(err.message, 'error');
      }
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
          DSA: <strong>${esc(c.dsa_name || 'N/A')}</strong> (${esc(c.dsa_code || '-')}) • Calculated DSA Payout: <strong>${fmtINR(c.dsa_amount, 2)}</strong>
        </div>
        <div class="form-grid">
          <div class="form-group">
            <label class="form-label">Payment Status *</label>
            <select id="dp_status" class="select">
              <option value="Paid" selected>Paid</option>
              <option value="Unpaid" ${c.payment_status === 'Unpaid' ? '' : ''}>Unpaid</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Payment Date *</label>
            <input id="dp_date" class="input" type="date" value="${esc(c.payment_date || today)}" required />
          </div>
        </div>
        <div class="form-grid">
          <div class="form-group">
            <label class="form-label">UTR Number *</label>
            <input id="dp_utr" class="input" value="${esc(c.utr_number)}" placeholder="e.g. HDFCR52026101500981" required />
          </div>
          <div class="form-group">
            <label class="form-label">Paid Amount (₹) *</label>
            <input id="dp_amt" class="input" type="number" step="0.01" value="${c.paid_amount > 0 ? c.paid_amount : c.dsa_amount}" required />
          </div>
        </div>
      `,
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-success" id="saveDsaPayBtn">Confirm DSA Payment</button>
      `
    );

    $('saveDsaPayBtn').addEventListener('click', async () => {
      try {
        await api(`/api/cases/${caseId}/payment`, {
          method: 'PUT',
          body: {
            payment_status: $('dp_status').value,
            utr_number: $('dp_utr').value,
            payment_date: $('dp_date').value,
            paid_amount: $('dp_amt').value,
          },
        });
        closeModal();
        toast('DSA payment (UTR / Date / Paid Amt) saved!', 'success');
        renderCases();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  async function deleteCase(id) {
    if (!confirm('Delete this loan case?')) return;
    try {
      await api(`/api/cases/${id}`, { method: 'DELETE' });
      toast('Case deleted.', 'success');
      renderCases();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // ==================== 4. 5 SEPARATE ADJUSTMENTS / RECOVERIES + OLD BALANCE ADJ ====================
  async function renderRecoveries() {
    const t = STATE.recoveryTab;
    const canManage = STATE.user.permissions.can_manage_recoveries;

    if (t === 'OLD_BAL') {
      const canOA = STATE.user.permissions.can_manage_old_adjustments;
      $('mainContent').innerHTML = `
        <div class="card">
          <div class="tabs">
            ${['ADJUSTMENT', 'SDSR', 'PBS', 'NF', 'CLASH'].map((k) => `
              <button class="tab-btn" onclick="window._setRecTab('${k}')">${RECOVERY_META[k].label}</button>
            `).join('')}
            <button class="tab-btn active" onclick="window._setRecTab('OLD_BAL')">Old Balance Adj.</button>
          </div>
          <div class="card-body" style="padding-bottom:10px;">
            <div class="info-banner" style="background:#FFFBEB;border-color:#FDE68A;color:#92400E;margin-bottom:0;">
              <div>
                <strong>Old Balance Adjustments (Carry Forward Month)</strong>
                <div style="font-size:12px;margin-top:2px;">Previous month shortfalls / pending balances carried forward into ${esc(STATE.month)} P&amp;L.</div>
              </div>
              ${canOA ? `<button class="btn btn-primary btn-sm" onclick="window._openOldAdjModal(null)">+ Add Old Balance Adj.</button>` : '<span class="badge badge-amber">👁 View Only (Admin Only)</span>'}
            </div>
          </div>
          <div class="table-wrap" id="recOldBalWrap" style="padding:0 0 12px;"></div>
        </div>
      `;
      try {
        cachedOldAdj = await api(`/api/old-adjustments?${scopeParams()}`);
        const tot = cachedOldAdj.reduce((s, o) => s + Number(o.amount || 0), 0);
        $('recOldBalWrap').innerHTML = `
          <table class="data-table">
            <thead><tr><th>Manager</th><th>Old Balance Month (From)</th><th>Adjusted In P&amp;L Month</th><th>Remarks</th><th class="num">Amount (₹)</th><th>Tracking</th>${canOA ? '<th>Action</th>' : ''}</tr></thead>
            <tbody>
              ${cachedOldAdj.map((o) => `
                <tr>
                  <td><strong>${esc(o.owner_name || o.manager_name)}</strong></td>
                  <td><span class="badge badge-amber">${esc(o.from_month || '-')}</span></td>
                  <td><span class="badge badge-blue">${esc(o.report_month)}</span></td>
                  <td>${esc(o.remarks || '-')}</td>
                  <td class="num"><strong style="color:var(--amber);">${fmtINR(o.amount, 2)}</strong></td>
                  <td>${trackHtml(o)}</td>
                  ${canOA ? `<td><button class="btn btn-soft btn-sm" onclick="window._openOldAdjModal(${o.id})">Edit</button> <button class="btn btn-danger btn-sm" onclick="window._deleteOldAdj(${o.id})">✕</button></td>` : ''}
                </tr>
              `).join('') || `<tr><td colspan="7" style="text-align:center;color:#64748B;padding:24px;">No Old Balance Adjustments for ${esc(STATE.month)}.</td></tr>`}
              ${cachedOldAdj.length ? `<tr class="row-highlight"><td colspan="4"><strong>Total Old Balance Adjustments (${cachedOldAdj.length})</strong></td><td class="num"><strong style="color:var(--amber);">${fmtINR(tot, 2)}</strong></td><td colspan="${canOA ? 2 : 1}"></td></tr>` : ''}
            </tbody>
          </table>
        `;
      } catch (err) { toast(err.message, 'error'); }
      return;
    }

    const meta = RECOVERY_META[t];
    $('mainContent').innerHTML = `
      <div class="card">
        <div class="tabs">
          ${['ADJUSTMENT', 'SDSR', 'PBS', 'NF', 'CLASH'].map((k) => `
            <button class="tab-btn ${k === t ? 'active' : ''}" onclick="window._setRecTab('${k}')">${RECOVERY_META[k].label}</button>
          `).join('')}
          <button class="tab-btn" onclick="window._setRecTab('OLD_BAL')">Old Balance Adj.</button>
        </div>
        <div class="card-body" style="padding-bottom:10px;">
          <div class="info-banner" style="margin-bottom:0;">
            <div>
              <strong>${meta.title}</strong>
              <div style="font-size:12px;margin-top:2px;">${meta.desc}</div>
            </div>
            ${canManage
              ? `<button class="btn btn-primary btn-sm" onclick="window._openNewRecoveryModal('${t}')">+ Add ${meta.label}</button>`
              : `<span class="badge badge-amber">👁 View Only (Admin Only Entry)</span>`}
          </div>
        </div>
        <div class="table-wrap desktop-table">
          <table class="data-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Customer &amp; App No</th>
                <th>Bank &amp; DSA</th>
                <th>Manager</th>
                <th class="num">Est Rev / DSA</th>
                <th class="num">TDS (10%)</th>
                <th class="num">P&amp;L Deduction</th>
                ${t === 'PBS' ? '<th class="num">DSA DN Recov</th>' : ''}
                <th>Remarks &amp; Tracking</th>
                ${canManage ? '<th></th>' : ''}
              </tr>
            </thead>
            <tbody id="recTbody"></tbody>
          </table>
        </div>
        <div id="recMobileCards" class="mobile-cards"></div>
      </div>
    `;

    try {
      const list = await api(`/api/recoveries?${scopeParams()}&type=${t}`);
      const totRet = list.reduce((s, r) => s + Number(r.retention_amount || 0), 0);

      if (!list.length) {
        $('recTbody').innerHTML = `<tr><td colspan="10" style="text-align:center;color:#64748B;padding:24px;">No ${meta.label} entries for ${esc(STATE.month)}.</td></tr>`;
        $('recMobileCards').innerHTML = `<div style="text-align:center;color:#64748B;padding:24px;">No entries.</div>`;
        return;
      }

      $('recTbody').innerHTML = list.map((r, i) => `
        <tr>
          <td>${i + 1}</td>
          <td><strong>${esc(r.customer_name)}</strong><div style="font-size:11px;color:#64748B;">${esc(r.application_number || '-')} • ${esc(r.loan_type)}</div></td>
          <td><div>${esc(r.bank_name || '-')}</div><div style="font-size:11px;color:#64748B;">${esc(r.dsa_name || '-')}</div></td>
          <td><strong>${esc(r.owner_name || r.head_manager_name || '-')}</strong></td>
          <td class="num">${fmtINR(r.est_revenue, 2)}<div style="font-size:11px;color:#64748B;">DSA: ${fmtINR(r.est_dsa_payout || r.actual_dsa_payout, 2)}</div></td>
          <td class="num">${fmtINR(r.tds_amount, 2)}</td>
          <td class="num"><strong style="color:var(--rose);">${fmtINR(r.retention_amount, 2)}</strong></td>
          ${t === 'PBS' ? `<td class="num"><strong style="color:var(--amber);">${fmtINR(r.recovery_from_dsa, 2)}</strong></td>` : ''}
          <td>
            <div style="font-size:11.5px;max-width:210px;">${esc(r.remarks || '')}</div>
            ${trackHtml(r)}
          </td>
          ${canManage ? `<td><button class="btn btn-danger btn-sm" onclick="window._deleteRecovery(${r.id})">✕</button></td>` : ''}
        </tr>
      `).join('') + `
        <tr class="row-highlight">
          <td colspan="6"><strong>Total ${meta.label} Deduction (${list.length} cases)</strong></td>
          <td class="num"><strong style="color:var(--rose);">${fmtINR(totRet, 2)}</strong></td>
          <td colspan="${t === 'PBS' ? 3 : 2}"></td>
        </tr>
      `;

      $('recMobileCards').innerHTML = list.map((r) => `
        <div class="m-card">
          <div class="m-card-top">
            <div><strong>${esc(r.customer_name)}</strong><div style="font-size:11.5px;color:#64748B;">${esc(r.bank_name)} • ${esc(r.owner_name || '-')}</div></div>
            <span class="badge ${meta.badge}">${fmtINR(r.retention_amount, 2)}</span>
          </div>
          <div style="font-size:11.5px;color:#64748B;">${esc(r.remarks || '')}</div>
        </div>
      `).join('');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function openNewRecoveryModal(rtype) {
    const meta = RECOVERY_META[rtype];
    openModal(
      `Add ${meta.label} Entry (Admin Only)`,
      `
        <div class="info-banner" style="font-size:12px;">${meta.title}: ${meta.desc}</div>
        ${bankOptionsHtml()}
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Customer Name *</label><input id="rf_cust" class="input" required /></div>
          <div class="form-group"><label class="form-label">Application No</label><input id="rf_app" class="input" /></div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Bank Name</label><input id="rf_bank" class="input" list="bankDatalist" /></div>
          <div class="form-group"><label class="form-label">Product</label><input id="rf_prod" class="input" value="LAP" /></div>
          <div class="form-group"><label class="form-label">Original Month</label><input id="rf_omonth" class="input" placeholder="e.g. Sep-26" /></div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">DSA Name</label><input id="rf_dsa" class="input" /></div>
          <div class="form-group">
            <label class="form-label">Allot to Manager P&amp;L *</label>
            <select id="rf_owner" class="select">
              ${STATE.visibleUsers.map((vu) => `<option value="${vu.id}">${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Est Bank Revenue (₹)</label><input id="rf_erev" class="input" type="number" step="0.01" value="0" /></div>
          ${rtype === 'SDSR'
            ? `<div class="form-group"><label class="form-label">Actual Bank Revenue (₹)</label><input id="rf_arev" class="input" type="number" step="0.01" value="0" /></div>`
            : `<div class="form-group"><label class="form-label">DSA Payout Paid (₹)</label><input id="rf_edsa" class="input" type="number" step="0.01" value="0" /></div>`}
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">P&amp;L Retention Override (blank = auto)</label><input id="rf_ret" class="input" type="number" step="0.01" placeholder="Auto Revenue − 10% − DSA" /></div>
          <div class="form-group"><label class="form-label">Remarks</label><input id="rf_rem" class="input" placeholder="Details" /></div>
        </div>
      `,
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-primary" id="saveRecBtn">Save ${meta.label}</button>
      `
    );

    $('saveRecBtn').addEventListener('click', async () => {
      try {
        await api('/api/recoveries', {
          method: 'POST',
          body: {
            recovery_type: rtype,
            report_month: STATE.month,
            customer_name: $('rf_cust').value,
            application_number: $('rf_app').value,
            bank_name: $('rf_bank').value,
            loan_type: $('rf_prod').value,
            original_month: $('rf_omonth').value,
            dsa_name: $('rf_dsa').value,
            owner_user_id: $('rf_owner').value,
            est_revenue: $('rf_erev').value,
            actual_revenue: $('rf_arev') ? $('rf_arev').value : 0,
            est_dsa_payout: $('rf_edsa') ? $('rf_edsa').value : 0,
            actual_dsa_payout: $('rf_edsa') ? $('rf_edsa').value : 0,
            retention_amount: $('rf_ret').value !== '' ? $('rf_ret').value : null,
            remarks: $('rf_rem').value,
          },
        });
        closeModal();
        toast(`${meta.label} added to P&L!`, 'success');
        renderRecoveries();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  async function deleteRecovery(id) {
    if (!confirm('Delete this adjustment/recovery record?')) return;
    try {
      await api(`/api/recoveries/${id}`, { method: 'DELETE' });
      toast('Deleted.', 'success');
      renderRecoveries();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // ==================== 5. SEPARATE SALARY & SALARY JUSTIFICATION (REQ #1, #3, #4, #5) ====================
  let cachedSalaries = [];

  async function renderSalaries() {
    const canManage = STATE.user.permissions.can_manage_salary;
    const canApprove = STATE.user.permissions.can_approve_justification;

    $('mainContent').innerHTML = `<div class="card"><div class="card-body" style="text-align:center;color:#64748B;">Loading Salary &amp; Salary Justification...</div></div>`;
    try {
      cachedSalaries = await api(`/api/salaries?${scopeParams()}`);
      const totSal = cachedSalaries.reduce((s, r) => s + Number(r.actual_ctc_pm || 0), 0);
      const totJustApp = cachedSalaries.filter((r) => r.justification_approval_status === 'APPROVED').reduce((s, r) => s + Number(r.salary_justification_amount || 0), 0);
      const pendingRows = cachedSalaries.filter((r) => r.justification_approval_status === 'PENDING' && r.salary_justification_amount > 0);
      const totJustPend = pendingRows.reduce((s, r) => s + Number(r.salary_justification_amount || 0), 0);

      $('mainContent').innerHTML = `
        <div class="info-banner" style="background:${canManage ? '#EFF6FF' : '#FFFBEB'};border-color:${canManage ? '#BFDBFE' : '#FDE68A'};color:${canManage ? '#1E3A8A' : '#92400E'};">
          <span>
            ${canManage
              ? '💰 <strong>Admin / Super Admin Control:</strong> Employee Salary &amp; Salary Justification are tracked in separate columns. Any Salary Justification entered by Admin requires <strong>mandatory Super Admin approval</strong>.'
              : '🔒 <strong>Read-Only View:</strong> Salary Justification entry &amp; editing is restricted to Admin and Super Admin only.'}
          </span>
          ${canManage ? `
            <div style="display:flex;gap:6px;">
              <button class="btn btn-outline btn-sm" onclick="window._copySalaryMonth()">📋 Copy Prev Month</button>
              <button class="btn btn-primary btn-sm" onclick="window._openAddSalaryModal()">+ Add Employee Salary</button>
            </div>` : ''}
        </div>

        <div class="kpi-grid" style="grid-template-columns:repeat(3,1fr);">
          <div class="kpi-card">
            <div class="kpi-label">Total Employee Salaries (${cachedSalaries.length} staff)</div>
            <div class="kpi-value">${fmtINR(totSal)}</div>
            <div class="kpi-sub">Month: ${esc(STATE.month)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Total Approved Salary Justification</div>
            <div class="kpi-value" style="color:var(--indigo);">${fmtINR(totJustApp)}</div>
            <div class="kpi-sub">Included as separate Expense in P&amp;L</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Pending Super Admin Approval</div>
            <div class="kpi-value" style="color:${pendingRows.length ? 'var(--amber)' : 'var(--emerald)'};">${fmtINR(totJustPend)}</div>
            <div class="kpi-sub">${pendingRows.length} item(s) awaiting approval</div>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Employee Salary &amp; Salary Justification Register (${esc(STATE.month)})</h3>
              <p class="card-sub">Separate Employee Salary and Salary Justification columns with approval tracking</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Employee &amp; Code</th>
                  <th>Designation &amp; Branch</th>
                  <th>Mapped Manager</th>
                  <th class="num">Employee Salary (₹)</th>
                  <th class="num">Salary Justification (₹)</th>
                  <th>Justification Month</th>
                  <th>Justification Approval</th>
                  <th>Tracking</th>
                  ${canManage ? '<th>Action</th>' : ''}
                </tr>
              </thead>
              <tbody>
                ${cachedSalaries.map((s) => `
                  <tr style="${s.justification_approval_status === 'PENDING' && s.salary_justification_amount > 0 ? 'background:#FFFBEB;' : ''}">
                    <td><strong>${esc(s.employee_name)}</strong><div style="font-size:11px;color:#64748B;">${esc(s.emp_code || '-')} • Paid Days: ${s.paid_days}</div></td>
                    <td><div>${esc(s.designation || '-')}</div><div style="font-size:11px;color:#64748B;">${esc(s.location || '-')}</div></td>
                    <td>${esc(s.manager_or_owner_name || '-')}</td>
                    <td class="num"><strong>${fmtINR(s.actual_ctc_pm)}</strong></td>
                    <td class="num"><strong style="color:var(--indigo);">${fmtINR(s.salary_justification_amount)}</strong></td>
                    <td>${s.salary_justification_amount > 0 ? `<span class="badge badge-indigo">${esc(s.salary_justification_month || s.report_month)}</span>` : '<span style="color:#94A3B8;">-</span>'}</td>
                    <td>
                      ${s.salary_justification_amount > 0
                        ? `<span class="badge ${s.justification_approval_status === 'APPROVED' ? 'badge-emerald' : s.justification_approval_status === 'PENDING' ? 'badge-amber' : 'badge-rose'}">${esc(s.justification_approval_status)}</span>
                           ${s.justification_approved_by_name ? `<div style="font-size:10.5px;color:#64748B;">By ${esc(s.justification_approved_by_name)}</div>` : ''}
                           ${s.justification_remarks ? `<div style="font-size:10.5px;color:#475569;">${esc(s.justification_remarks)}</div>` : ''}`
                        : '<span style="color:#94A3B8;font-size:12px;">-</span>'}
                    </td>
                    <td>${trackHtml(s)}</td>
                    ${canManage ? `
                      <td>
                        <div style="display:flex;gap:4px;flex-wrap:wrap;">
                          <button class="btn btn-soft btn-sm" onclick="window._openEditSalaryModal(${s.id})">Edit</button>
                          ${canApprove && s.justification_approval_status === 'PENDING' && s.salary_justification_amount > 0 ? `
                            <button class="btn btn-success btn-sm" onclick="window._approveSalaryJust(${s.id},'APPROVE')">✓ Approve</button>
                            <button class="btn btn-danger btn-sm" onclick="window._approveSalaryJust(${s.id},'REJECT')">✕ Reject</button>
                          ` : ''}
                        </div>
                      </td>` : ''}
                  </tr>
                `).join('') || `<tr><td colspan="8" style="text-align:center;color:#64748B;padding:24px;">No salary entries for ${esc(STATE.month)}. Admin can add or copy from previous month.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function openAddSalaryModal() {
    openModal(
      `Add Employee Salary & Justification (${STATE.month})`,
      `
        <div class="info-banner" style="font-size:12px;">
          If Admin enters a <strong>Salary Justification Amount &gt; ₹0</strong>, it goes to <strong>Super Admin for mandatory approval</strong>.
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Employee Name *</label><input id="as_name" class="input" required /></div>
          <div class="form-group"><label class="form-label">Emp Code</label><input id="as_code" class="input" /></div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Designation</label><input id="as_desig" class="input" /></div>
          <div class="form-group"><label class="form-label">Branch / Location</label><input id="as_loc" class="input" /></div>
          <div class="form-group">
            <label class="form-label">Allot to Manager P&amp;L</label>
            <select id="as_uid" class="select">
              ${STATE.visibleUsers.map((vu) => `<option value="${vu.id}">${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">P&amp;L Salary Month *</label><input id="as_month" class="input" type="month" value="${esc(STATE.month)}" required /></div>
          <div class="form-group"><label class="form-label">Employee Salary (Monthly CTC ₹) *</label><input id="as_sal" class="input" type="number" step="0.01" value="0" required /></div>
          <div class="form-group"><label class="form-label">Salary Justification Amount (₹)</label><input id="as_just" class="input" type="number" step="0.01" value="0" /></div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Salary Justification Month</label><input id="as_just_mo" class="input" type="month" value="${esc(STATE.month)}" /></div>
          <div class="form-group"><label class="form-label">Justification Remarks</label><input id="as_rem" class="input" placeholder="Reason for salary justification" /></div>
        </div>
      `,
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-primary" id="saveAddSalBtn">Save Employee Salary</button>
      `
    );
    $('saveAddSalBtn').addEventListener('click', async () => {
      try {
        await api('/api/salaries', {
          method: 'POST',
          body: {
            report_month: $('as_month').value || STATE.month,
            employee_name: $('as_name').value,
            emp_code: $('as_code').value,
            designation: $('as_desig').value,
            location: $('as_loc').value,
            user_id: $('as_uid').value,
            actual_ctc_pm: $('as_sal').value,
            salary_justification_amount: $('as_just').value,
            salary_justification_month: $('as_just_mo').value || $('as_month').value || STATE.month,
            justification_remarks: $('as_rem').value,
          },
        });
        closeModal();
        toast('Employee salary saved!', 'success');
        renderSalaries();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  function openEditSalaryModal(salId) {
    const s = cachedSalaries.find((x) => x.id === salId);
    if (!s) return;
    openModal(
      `Edit Salary & Justification — ${s.employee_name}`,
      `
        <div class="info-banner" style="font-size:12px;">
          Changing <strong>Salary Justification Amount</strong> as Admin will send it for <strong>mandatory Super Admin approval</strong>.
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Employee Salary (₹)</label><input id="es_sal" class="input" type="number" step="0.01" value="${s.actual_ctc_pm}" /></div>
          <div class="form-group"><label class="form-label">Salary Justification (₹)</label><input id="es_just" class="input" type="number" step="0.01" value="${s.salary_justification_amount}" /></div>
          <div class="form-group"><label class="form-label">Salary Justification Month</label><input id="es_just_mo" class="input" type="month" value="${esc(s.salary_justification_month || s.report_month)}" /></div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Paid Days</label><input id="es_days" class="input" type="number" step="0.5" value="${s.paid_days}" /></div>
          <div class="form-group"><label class="form-label">Remarks</label><input id="es_rem" class="input" value="${esc(s.justification_remarks)}" /></div>
        </div>
      `,
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-primary" id="saveEditSalBtn">Update Salary</button>
      `
    );
    $('saveEditSalBtn').addEventListener('click', async () => {
      try {
        await api(`/api/salaries/${salId}`, {
          method: 'PUT',
          body: {
            actual_ctc_pm: $('es_sal').value,
            salary_justification_amount: $('es_just').value,
            salary_justification_month: $('es_just_mo').value,
            paid_days: $('es_days').value,
            justification_remarks: $('es_rem').value,
          },
        });
        closeModal();
        toast('Salary & Justification updated!', 'success');
        renderSalaries();
      } catch (err) {
        toast(err.message, 'error');
      }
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
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function copySalaryMonth() {
    const fromMo = prompt('Copy employee salary structure FROM which month (YYYY-MM)?', '2026-10');
    if (!fromMo) return;
    try {
      const res = await api('/api/salaries/copy-month', { method: 'POST', body: { from_month: fromMo.trim(), to_month: STATE.month } });
      toast(`Copied ${res.copied} employee salary rows into ${STATE.month}!`, 'success');
      renderSalaries();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  // ==================== 6. MONTHLY EXPENSES & OLD ADJUSTMENTS (REQ #2 & #10) ====================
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
          <button class="tab-btn ${t === 'branch' ? 'active' : ''}" onclick="window._setExpTab('branch')">Monthly Expenses (Rent / Office / Travel / Rent Advance / Others)</button>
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
            <span>🧾 <strong>Monthly Expenses (${esc(STATE.month)}):</strong> Total <strong>${fmtINR(tot)}</strong> — Variable monthly expenses (Rent, Travel, Rent Advance, Office, Others) added per Month &amp; Manager.</span>
            ${canAddExp ? `<button class="btn btn-primary btn-sm" onclick="window._openExpenseModal(null)">+ Add Monthly Expense</button>` : ''}
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Month</th><th>Category</th><th>Manager / P&amp;L Manager</th><th>Location &amp; Details</th><th class="num">Amount (₹)</th><th>Tracking</th>${canEditExp ? '<th>Action</th>' : ''}</tr></thead>
              <tbody>
                ${cachedExps.map((e) => `
                  <tr>
                    <td><span class="badge badge-slate">${esc(e.report_month)}</span></td>
                    <td><span class="badge badge-blue">${esc(EXPENSE_LABELS[e.category] || e.category)}</span></td>
                    <td><strong>${esc(e.owner_name || e.manager_name || '-')}</strong></td>
                    <td><strong>${esc(e.location || '-')}</strong><div style="font-size:11px;color:#64748B;">${esc(e.party_or_owner)} ${e.description ? '• ' + esc(e.description) : ''}</div></td>
                    <td class="num"><strong>${fmtINR(e.amount)}</strong></td>
                    <td>${trackHtml(e)}</td>
                    ${canEditExp ? `<td><div style="display:flex;gap:4px;"><button class="btn btn-soft btn-sm" onclick="window._openExpenseModal(${e.id})">Edit</button><button class="btn btn-danger btn-sm" onclick="window._deleteExpense(${e.id})">✕</button></div></td>` : ''}
                  </tr>
                `).join('') || `<tr><td colspan="7" style="text-align:center;color:#64748B;padding:24px;">No expenses recorded for ${esc(STATE.month)}. Click "+ Add Monthly Expense" to add.</td></tr>`}
              </tbody>
            </table>
          </div>
        `;
      } else {
        cachedOldAdj = await api(`/api/old-adjustments?${scopeParams()}`);
        const tot = cachedOldAdj.reduce((s, o) => s + Number(o.amount || 0), 0);
        $('expTabContent').innerHTML = `
          <div class="info-banner" style="background:#FFFBEB;border-color:#FDE68A;color:#92400E;">
            <span>🔁 <strong>Old Adjustments (${esc(STATE.month)}):</strong> Total <strong>${fmtINR(tot)}</strong> — Carried forward pending / less-profit balances adjusted in current month's P&amp;L. <strong>Admin Only</strong> entry &amp; update.</span>
            ${canOA ? `<button class="btn btn-primary btn-sm" onclick="window._openOldAdjModal(null)">+ Add Old Adjustment</button>` : '<span class="badge badge-amber">Admin Only</span>'}
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Manager</th><th>From Month</th><th>Remarks</th><th class="num">Carry Forward Amt (₹)</th><th>Tracking</th>${canOA ? '<th>Action</th>' : ''}</tr></thead>
              <tbody>
                ${cachedOldAdj.map((o) => `
                  <tr>
                    <td><strong>${esc(o.owner_name || o.manager_name)}</strong></td>
                    <td><span class="badge badge-slate">${esc(o.from_month || '-')}</span></td>
                    <td>${esc(o.remarks || '-')}</td>
                    <td class="num"><strong style="color:var(--amber);">${fmtINR(o.amount, 2)}</strong></td>
                    <td>${trackHtml(o)}</td>
                    ${canOA ? `<td><div style="display:flex;gap:4px;"><button class="btn btn-soft btn-sm" onclick="window._openOldAdjModal(${o.id})">Edit</button><button class="btn btn-danger btn-sm" onclick="window._deleteOldAdj(${o.id})">✕</button></div></td>` : ''}
                  </tr>
                `).join('') || `<tr><td colspan="6" style="text-align:center;color:#64748B;padding:24px;">No Old Adjustments carried forward into ${esc(STATE.month)}.</td></tr>`}
              </tbody>
            </table>
          </div>
        `;
      }
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function openExpenseModal(expId) {
    const existing = expId ? cachedExps.find((x) => x.id === expId) : null;
    const isEmployee = STATE.user.role === 'EMPLOYEE';
    openModal(
      existing ? 'Update Monthly Branch Expense' : `Add Monthly Expense (${STATE.month})`,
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
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-primary" id="saveExpBtn">${existing ? 'Update Expense' : 'Save Expense'}</button>
      `
    );
    $('saveExpBtn').addEventListener('click', async () => {
      try {
        const body = {
          report_month: $('ex_month').value,
          owner_user_id: $('ex_owner').value,
          category: $('ex_cat').value,
          amount: $('ex_amt').value,
          location: $('ex_loc').value,
          party_or_owner: $('ex_party').value,
          description: $('ex_desc').value,
        };
        await api(existing ? `/api/expenses/${existing.id}` : '/api/expenses', { method: existing ? 'PUT' : 'POST', body });
        closeModal();
        toast('Monthly expense saved!', 'success');
        if (STATE.currentView === 'dashboard') renderDashboard();
        else renderExpensesAndOldAdj();
      } catch (err) {
        toast(err.message, 'error');
      }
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
      existing ? 'Update Old Adjustment' : 'Add Old Adjustment (Carry Forward Balance)',
      `
        <div class="form-grid">
          <div class="form-group">
            <label class="form-label">Manager *</label>
            <select id="oa_owner" class="select" ${existing ? 'disabled' : ''}>
              ${STATE.visibleUsers.map((vu) => `<option value="${vu.id}" ${String(defUid) === String(vu.id) ? 'selected' : ''}>${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}
            </select>
          </div>
          <div class="form-group"><label class="form-label">Adjust in Month *</label><input id="oa_month" class="input" type="month" value="${esc(defMonth)}" ${existing ? 'disabled' : ''} /></div>
        </div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Carried Forward From Month</label><input id="oa_from" class="input" type="month" value="${esc(defFrom)}" /></div>
          <div class="form-group"><label class="form-label">Adjustment Amount (₹) *</label><input id="oa_amt" class="input" type="number" step="0.01" value="${defAmt}" required /></div>
        </div>
        <div class="form-group"><label class="form-label">Remarks</label><input id="oa_rem" class="input" value="${esc(defRem)}" placeholder="e.g. Oct'26 shortfall carried forward" /></div>
      `,
      `
        <button class="btn btn-outline" onclick="window._closeModal()">Cancel</button>
        <button class="btn btn-primary" id="saveOaBtn">${existing ? 'Update Old Adjustment' : 'Save Old Adjustment'}</button>
      `
    );
    $('saveOaBtn').addEventListener('click', async () => {
      try {
        if (existing) {
          await api(`/api/old-adjustments/${existing.id}`, {
            method: 'PUT',
            body: { from_month: $('oa_from').value, amount: $('oa_amt').value, remarks: $('oa_rem').value },
          });
        } else {
          await api('/api/old-adjustments', {
            method: 'POST',
            body: {
              report_month: $('oa_month').value,
              from_month: $('oa_from').value,
              owner_user_id: $('oa_owner').value,
              amount: $('oa_amt').value,
              remarks: $('oa_rem').value,
            },
          });
        }
        closeModal();
        toast('Old Balance Adjustment saved!', 'success');
        if (STATE.currentView === 'expenses') renderExpensesAndOldAdj();
        else if (STATE.currentView === 'recoveries') renderRecoveries();
        else if (STATE.currentView === 'dashboard') renderDashboard();
        else renderReports();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  // ==================== 7. MASTERS (DSAs & BANKERS) ====================
  async function renderMasters() {
    const t = STATE.mastersTab;
    const canManageBanks = STATE.user.permissions.can_manage_banks;
    $('mainContent').innerHTML = `
      <div class="card">
        <div class="tabs">
          <button class="tab-btn ${t === 'dsas' ? 'active' : ''}" onclick="window._setMastersTab('dsas')">DSA Directory (${STATE.dsas.length})</button>
          <button class="tab-btn ${t === 'banks' ? 'active' : ''}" onclick="window._setMastersTab('banks')">Bankers &amp; Codes (${STATE.banks.length})</button>
        </div>
        <div class="filter-bar">
          <input id="masterSearch" class="input input-compact" style="flex:1;min-width:200px;" placeholder="Search ${t === 'dsas' ? 'DSA name, code, PAN' : 'bank name or code'}..." />
          ${t === 'dsas'
            ? `<button class="btn btn-primary btn-sm" onclick="window._openQuickAddDsa(null)">+ Add New DSA</button>`
            : (canManageBanks
              ? `<button class="btn btn-primary btn-sm" onclick="window._openAddBankModal()">+ Add Banker &amp; Code</button>`
              : `<span class="badge badge-amber">🔒 Only Admin can create Bankers</span>`)}
        </div>
        <div class="table-wrap"><table class="data-table"><thead id="masterThead"></thead><tbody id="masterTbody"></tbody></table></div>
      </div>
    `;
    const draw = () => {
      const q = $('masterSearch').value.trim().toLowerCase();
      if (t === 'dsas') {
        $('masterThead').innerHTML = `<tr><th>DSA Name</th><th>DSA Code</th><th>PAN No</th><th class="num">Default Bill %</th><th class="num">Default Payout %</th><th>Tracking</th></tr>`;
        const rows = STATE.dsas.filter((d) => !q || d.dsa_name.toLowerCase().includes(q) || (d.dsa_code || '').toLowerCase().includes(q)).slice(0, 150);
        $('masterTbody').innerHTML = rows.map((d) => `
          <tr>
            <td><strong>${esc(d.dsa_name)}</strong></td>
            <td><span class="badge badge-blue">${esc(d.dsa_code || '-')}</span></td>
            <td>${esc(d.pan_no || '-')}</td>
            <td class="num">${d.default_billing_pct ? d.default_billing_pct + '%' : '-'}</td>
            <td class="num">${d.default_dsa_payout_pct ? d.default_dsa_payout_pct + '%' : '-'}</td>
            <td>${trackHtml(d)}</td>
          </tr>
        `).join('') || `<tr><td colspan="6" style="text-align:center;color:#64748B;padding:20px;">No matching DSAs</td></tr>`;
      } else {
        $('masterThead').innerHTML = `<tr><th>Bank / NBFC Name</th><th>Bank Code</th><th>Billing Status</th><th>Tracking</th></tr>`;
        const rows = STATE.banks.filter((b) => !q || b.bank_name.toLowerCase().includes(q) || (b.bank_code || '').toLowerCase().includes(q));
        $('masterTbody').innerHTML = rows.map((b) => `
          <tr>
            <td><strong>${esc(b.bank_name)}</strong></td>
            <td><span class="badge badge-indigo">${esc(b.bank_code || '-')}</span></td>
            <td><span class="badge ${b.billing_status === 'CENTRALIZE' ? 'badge-emerald' : 'badge-amber'}">${esc(b.billing_status)}</span></td>
            <td>${trackHtml(b)}</td>
          </tr>
        `).join('') || `<tr><td colspan="4" style="text-align:center;color:#64748B;padding:20px;">No matching banks</td></tr>`;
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
    const billPct = prompt('Default Billing % (optional):', '1.5');
    const payPct = prompt('Default DSA Payout % (optional):', '1.35');
    api('/api/masters/dsas', {
      method: 'POST',
      body: { dsa_name: dsaName.trim(), dsa_code: dsaCode.trim().toUpperCase(), default_billing_pct: parseFloat(billPct || 0), default_dsa_payout_pct: parseFloat(payPct || 0) },
    }).then((created) => {
      STATE.dsas.unshift(created);
      toast(`DSA "${created.dsa_name}" added!`, 'success');
      if (fillPrefix) {
        if ($(`${fillPrefix}_dsaname`)) $(`${fillPrefix}_dsaname`).value = created.dsa_name;
        if ($(`${fillPrefix}_dsacode`)) $(`${fillPrefix}_dsacode`).value = created.dsa_code;
        if (created.default_billing_pct && $(`${fillPrefix}_billpct`)) $(`${fillPrefix}_billpct`).value = created.default_billing_pct;
        if (created.default_dsa_payout_pct && $(`${fillPrefix}_dsapct`)) $(`${fillPrefix}_dsapct`).value = created.default_dsa_payout_pct;
        $(`${fillPrefix}_billpct`)?.dispatchEvent(new Event('input'));
      } else if (STATE.currentView === 'masters') renderMasters();
    }).catch((err) => toast(err.message, 'error'));
  }

  function openAddBankModal() {
    openModal(
      'Add New Banker & Code (Admin Only)',
      `
        <div class="form-group"><label class="form-label">Bank / NBFC Name *</label><input id="bk_name" class="input" required /></div>
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Bank Code *</label><input id="bk_code" class="input" required placeholder="CUST00310" /></div>
          <div class="form-group"><label class="form-label">Billing Status</label><select id="bk_status" class="select"><option value="CENTRALIZE">CENTRALIZE</option><option value="DECENTRALIZE">DECENTRALIZE</option></select></div>
        </div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveBankBtn">Create Banker</button>`
    );
    $('saveBankBtn').addEventListener('click', async () => {
      try {
        const created = await api('/api/masters/banks', { method: 'POST', body: { bank_name: $('bk_name').value, bank_code: $('bk_code').value, billing_status: $('bk_status').value } });
        STATE.banks.push(created);
        closeModal();
        toast(`Bank "${created.bank_name}" created!`, 'success');
        renderMasters();
      } catch (err) { toast(err.message, 'error'); }
    });
  }

  // ==================== 8. PROFILES & 8-LEVEL HIERARCHY APPROVALS ====================
  async function renderProfiles() {
    $('mainContent').innerHTML = `<div class="card"><div class="card-body" style="text-align:center;color:#64748B;">Loading Organization Profiles...</div></div>`;
    try {
      const profiles = await api('/api/profiles');
      const pending = profiles.filter((p) => p.approval_status === 'PENDING');
      const isSuper = STATE.user.permissions.can_approve_profile;

      $('mainContent').innerHTML = `
        <div class="info-banner">
          <span>🏛️ <strong>Hierarchy:</strong> Super Admin → Admin → Senior Vertical Head → Vertical Head → South Vertical Head → Head P&amp;L Manager → P&amp;L / Branch Manager → Employee.</span>
          <button class="btn btn-primary btn-sm" onclick="window._openCreateProfileModal()">+ Add Employee / Manager</button>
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
          <div class="card-header"><h3 class="card-title">All Profiles (${profiles.length})</h3></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Name &amp; Username</th><th>Role</th><th>Branch / Loc</th><th>Reports To</th><th class="num">Monthly CTC</th><th>Status</th><th>Tracking</th></tr></thead>
              <tbody>
                ${profiles.map((p) => `
                  <tr>
                    <td><strong>${esc(p.full_name)}</strong><div style="font-size:11px;color:#64748B;">@${esc(p.username)} • ${esc(p.emp_code || '-')}</div></td>
                    <td><span class="badge badge-blue">${esc(p.role_label)}</span></td>
                    <td>${esc(p.branch_name || '-')} (${esc(p.location)})</td>
                    <td>${esc(p.parent_name || '-')}</td>
                    <td class="num">${fmtINR(p.monthly_ctc)}</td>
                    <td><span class="badge ${p.approval_status === 'APPROVED' ? 'badge-emerald' : p.approval_status === 'PENDING' ? 'badge-amber' : 'badge-rose'}">${esc(p.approval_status)}</span></td>
                    <td>${trackHtml(p)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (err) { toast(err.message, 'error'); }
  }

  function openCreateProfileModal() {
    const isSuper = STATE.user.permissions.can_approve_profile;
    openModal(
      'Create Employee / Manager Profile',
      `
        <div class="form-grid">
          <div class="form-group"><label class="form-label">Full Name *</label><input id="pf_name" class="input" required /></div>
          <div class="form-group"><label class="form-label">Login Username *</label><input id="pf_user" class="input" required /></div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Password *</label><input id="pf_pass" class="input" value="123456" /></div>
          <div class="form-group">
            <label class="form-label">Role (Org Hierarchy) *</label>
            <select id="pf_role" class="select">
              ${isSuper ? '<option value="ADMIN">Admin</option>' : ''}
              <option value="SR_VERTICAL_HEAD">Senior Vertical Head</option>
              <option value="VERTICAL_HEAD">Vertical Head</option>
              <option value="SOUTH_VERTICAL_HEAD">South Vertical Head</option>
              <option value="HEAD_PNL_MANAGER">Head P&amp;L Manager</option>
              <option value="PNL_MANAGER" selected>P&amp;L Manager / Branch Manager</option>
              <option value="EMPLOYEE">Employee</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Reports To</label>
            <select id="pf_parent" class="select">
              <option value="">Head Office</option>
              ${STATE.visibleUsers.map((vu) => `<option value="${vu.id}">${esc(vu.full_name)} (${esc(vu.role_label)})</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="form-grid-3">
          <div class="form-group"><label class="form-label">Emp Code</label><input id="pf_ecode" class="input" /></div>
          <div class="form-group"><label class="form-label">Branch Name</label><input id="pf_branch" class="input" /></div>
          <div class="form-group"><label class="form-label">Monthly Salary CTC (₹)</label><input id="pf_ctc" class="input" type="number" value="40000" /></div>
        </div>
      `,
      `<button class="btn btn-outline" onclick="window._closeModal()">Cancel</button><button class="btn btn-primary" id="saveProfBtn">Create Profile</button>`
    );
    $('saveProfBtn').addEventListener('click', async () => {
      try {
        const res = await api('/api/profiles', {
          method: 'POST',
          body: {
            full_name: $('pf_name').value, username: $('pf_user').value, password: $('pf_pass').value,
            role: $('pf_role').value, parent_id: $('pf_parent').value || null,
            emp_code: $('pf_ecode').value, branch_name: $('pf_branch').value, monthly_ctc: $('pf_ctc').value,
          },
        });
        closeModal();
        toast(res.message, 'success');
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
          <div class="card-header"><h3 class="card-title">90% Payout / 10% Mandatory Company Profit Rules</h3></div>
          <div class="card-body">
            <div class="form-grid-3">
              <div class="form-group"><label class="form-label">Mandatory Company Profit %</label><input id="st_comp" class="input" type="number" step="0.5" value="${settings.company_profit_pct}" /></div>
              <div class="form-group"><label class="form-label">Manager / DSA Payout Pool % (Auto)</label><input class="input" value="${settings.manager_payout_pct}%" disabled /></div>
              <div class="form-group"><label class="form-label">Recovery TDS %</label><input id="st_tds" class="input" type="number" step="0.5" value="${settings.tds_retention_pct}" /></div>
            </div>
            <button id="saveSettingsBtn" class="btn btn-primary btn-sm">Update Rules</button>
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
          toast('P&L rules updated!', 'success');
          renderAuditAndRules();
        } catch (err) { toast(err.message, 'error'); }
      });
    } catch (err) { toast(err.message, 'error'); }
  }

  // ==================== 10. SIMPLE CLEAN UPDATES PAGE ====================
  async function renderUpdates() {
    $('mainContent').innerHTML = `
      <div class="card" style="max-width:660px;">
        <div class="card-body" style="text-align:center;color:#64748B;padding:28px;">Checking for updates...</div>
      </div>
    `;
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
            <div>
              <h3 class="card-title">Software Update</h3>
              <p class="card-sub">Current Version: v${esc(info.current_version)}${info.release_date ? ' • Released ' + esc(info.release_date) : ''}</p>
            </div>
            <div style="display:flex;gap:8px;align-items:center;">
              ${badge}
              <button class="btn btn-outline btn-sm" onclick="window._nav('updates')">↻ Check</button>
            </div>
          </div>
          <div class="card-body">
            ${!info.ok ? `<div class="warn-banner">Could not connect to update server right now. Check internet and click <strong>Check</strong> again.</div>` : ''}

            <div style="font-size:13px;font-weight:700;color:#0F172A;margin-bottom:10px;">What's Changed:</div>
            <ul style="margin:0 0 20px;padding-left:20px;line-height:1.6;">
              ${changes || '<li>Latest stability &amp; performance improvements.</li>'}
            </ul>

            <div id="updateProgressBox" class="hidden" style="margin-bottom:16px;">
              <div id="updateProgressMsg" style="font-size:13px;font-weight:600;color:var(--primary);margin-bottom:6px;">Preparing update...</div>
              <div class="meter-track" style="height:10px;"><div id="updateProgressBar" class="meter-fill" style="width:5%;background:var(--primary);"></div></div>
            </div>

            <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
              <button id="downloadUpdateBtn" class="btn btn-primary" ${!info.ok ? 'disabled' : ''}>
                ⬇ ${info.has_update ? `Download & Install v${esc(info.latest_version)}` : `Re-Download Latest (v${esc(info.latest_version)})`}
              </button>
              <span style="font-size:12px;color:#64748B;">Old data is backed up automatically &amp; stays connected after update.</span>
            </div>
          </div>
        </div>
      `;

      $('downloadUpdateBtn')?.addEventListener('click', startInAppUpdate);
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  async function startInAppUpdate() {
    const btn = $('downloadUpdateBtn');
    const box = $('updateProgressBox');
    const msgEl = $('updateProgressMsg');
    const barEl = $('updateProgressBar');
    if (btn) btn.disabled = true;
    if (box) box.classList.remove('hidden');

    try {
      await api('/api/updates/install', { method: 'POST' });
      const poll = setInterval(async () => {
        try {
          const st = await api('/api/updates/status');
          if (msgEl) msgEl.textContent = st.message || 'Updating...';
          if (barEl) barEl.style.width = `${st.progress || 10}%`;

          if (st.status === 'error') {
            clearInterval(poll);
            toast(st.error || 'Update failed', 'error');
            if (btn) btn.disabled = false;
          } else if (st.status === 'done') {
            clearInterval(poll);
            if (msgEl) msgEl.textContent = 'Backup done! Installing update & restarting app... Please wait 10 seconds.';
            if (barEl) { barEl.style.width = '100%'; barEl.style.background = 'var(--emerald)'; }
            // Wait for restarted new app version to come back online and reload page automatically
            const waitRestart = setInterval(async () => {
              try {
                const r = await fetch('/api/auth/me', { cache: 'no-store' });
                if (r.ok) {
                  clearInterval(waitRestart);
                  window.location.reload();
                }
              } catch (_) {}
            }, 2500);
          }
        } catch (_) {
          // Server is restarting during overwrite — wait for it to return!
          if (msgEl) msgEl.textContent = 'Installing new version & reconnecting your database...';
        }
      }, 900);
    } catch (err) {
      toast(err.message, 'error');
      if (btn) btn.disabled = false;
    }
  }

  function renderMobileMore() {
    const u = STATE.user;
    $('mainContent').innerHTML = `
      <div class="card"><div class="card-body">
        <div style="font-weight:700;font-size:15px;">${esc(u.full_name)}</div>
        <div style="font-size:12px;color:var(--primary);margin-bottom:14px;">${esc(u.role_label)}</div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          <button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('salaries')">💰 Salary &amp; Salary Justification</button>
          <button class="btn btn-outline btn-block" style="justify-content:flex-start;" onclick="window._nav('expenses')">🧾 Monthly Expenses &amp; Old Adjustments</button>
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
  window._openNewCaseModal = openNewCaseModal;
  window._openEditCaseModal = openEditCaseModal;
  window._openDsaPaymentModal = openDsaPaymentModal;
  window._deleteCase = deleteCase;
  window._setRecTab = (t) => { STATE.recoveryTab = t; renderRecoveries(); };
  window._openNewRecoveryModal = openNewRecoveryModal;
  window._deleteRecovery = deleteRecovery;
  window._setReportTab = (t) => { STATE.reportTab = t; renderReports(); };
  window._setExpTab = (t) => { STATE.expenseTab = t; renderExpensesAndOldAdj(); };
  window._openExpenseModal = openExpenseModal;
  window._deleteExpense = async (id) => { if (!confirm('Delete expense?')) return; await api(`/api/expenses/${id}`, { method: 'DELETE' }); toast('Deleted.', 'success'); renderExpensesAndOldAdj(); };
  window._openOldAdjModal = openOldAdjModal;
  window._deleteOldAdj = async (id) => { if (!confirm('Delete old balance adjustment?')) return; await api(`/api/old-adjustments/${id}`, { method: 'DELETE' }); toast('Deleted.', 'success'); if (STATE.currentView === 'recoveries') renderRecoveries(); else renderExpensesAndOldAdj(); };
  window._carryForward = (uid, name, amt) => {
    openOldAdjModal(null, {
      userId: uid,
      fromMonth: STATE.month,
      targetMonth: nextMonthStr(STATE.month),
      amount: amt,
      remarks: `Shortfall carried forward from ${STATE.month} (${name})`,
    });
  };
  window._openAddSalaryModal = openAddSalaryModal;
  window._openEditSalaryModal = openEditSalaryModal;
  window._approveSalaryJust = approveSalaryJust;
  window._copySalaryMonth = copySalaryMonth;
  window._setMastersTab = (t) => { STATE.mastersTab = t; renderMasters(); };
  window._openQuickAddDsa = openQuickAddDsa;
  window._openAddBankModal = openAddBankModal;
  window._openCreateProfileModal = openCreateProfileModal;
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
    } catch (err) {
      $('loginError').textContent = err.message;
      $('loginError').classList.remove('hidden');
    }
  });

  document.querySelectorAll('#sidebarNav .nav-item, #mobileBottomNav .m-nav-btn').forEach((btn) => {
    btn.addEventListener('click', () => navigate(btn.dataset.view));
  });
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
