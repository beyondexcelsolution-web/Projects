// table_tools.js - Universal Select All, Multi-Select, Bulk Edit/Save, Bulk Delete, Excel & PDF Export

(function () {
    function getSelectedIds(tableScope) {
        const scope = tableScope || document;
        return Array.from(scope.querySelectorAll('.row-select-cb:checked')).map(cb => cb.value);
    }

    window.toggleSelectAllRows = function (masterCb) {
        const checked = masterCb.checked;
        document.querySelectorAll('.row-select-cb').forEach(cb => {
            cb.checked = checked;
            const tr = cb.closest('tr');
            if (tr) tr.classList.toggle('bg-indigo-50/70', checked);
        });
        window.updateBulkBar();
    };

    window.onRowSelectChange = function (cb) {
        const tr = cb.closest('tr');
        if (tr) tr.classList.toggle('bg-indigo-50/70', cb.checked);
        const all = document.querySelectorAll('.row-select-cb');
        const checked = document.querySelectorAll('.row-select-cb:checked');
        const master = document.getElementById('selectAllCb');
        if (master) {
            master.checked = all.length > 0 && all.length === checked.length;
            master.indeterminate = checked.length > 0 && checked.length < all.length;
        }
        window.updateBulkBar();
    };

    window.updateBulkBar = function () {
        const bar = document.getElementById('bulkActionBar');
        const cntEl = document.getElementById('bulkSelectedCount');
        if (!bar) return;
        const ids = getSelectedIds();
        if (cntEl) cntEl.innerText = ids.length;
        if (ids.length > 0) {
            bar.classList.remove('hidden');
        } else {
            bar.classList.add('hidden');
        }
    };

    window.clearBulkSelection = function () {
        document.querySelectorAll('.row-select-cb').forEach(cb => {
            cb.checked = false;
            const tr = cb.closest('tr');
            if (tr) tr.classList.remove('bg-indigo-50/70');
        });
        const master = document.getElementById('selectAllCb');
        if (master) { master.checked = false; master.indeterminate = false; }
        window.updateBulkBar();
    };

    // Export Excel or PDF (automatically exports ONLY selected rows if checkboxes are ticked, else all rows!)
    window.exportPageData = function (entity, format, extraParams) {
        const ids = getSelectedIds();
        const params = new URLSearchParams(extraParams || {});
        if (ids.length > 0) {
            params.set('ids', ids.join(','));
        }
        const qs = params.toString() ? `?${params.toString()}` : '';
        window.location.href = `/export/${entity}/${format}${qs}`;
    };

    // Bulk Delete
    window.runBulkDelete = function (entity) {
        const ids = getSelectedIds();
        if (ids.length === 0) { alert('Please select at least one row first.'); return; }
        if (!confirm(`Are you sure you want to delete/void ${ids.length} selected record(s)?`)) return;

        fetch(`/api/bulk/${entity}/delete`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ids: ids })
        })
        .then(r => r.json())
        .then(res => {
            if (res.success) {
                const msg = res.message || `Deleted ${res.affected} record(s).`;
                if (window.queueErpToast) window.queueErpToast(msg, 'delete');
                window.location.reload();
            } else {
                if (window.showErpToast) window.showErpToast(res.message || 'Bulk delete failed.', 'danger');
                else alert(res.message || 'Bulk delete failed.');
            }
        })
        .catch(err => {
            if (window.showErpToast) window.showErpToast('Error: ' + err, 'danger');
            else alert('Error: ' + err);
        });
    };

    // Bulk Edit Modal Controller
    window.openBulkEditModal = function () {
        const ids = getSelectedIds();
        if (ids.length === 0) { alert('Please select at least one row to bulk edit.'); return; }
        const modal = document.getElementById('bulkEditModal');
        const cnt = document.getElementById('bulkEditCount');
        if (cnt) cnt.innerText = ids.length;
        if (modal) modal.classList.remove('hidden');
    };

    window.closeBulkEditModal = function () {
        const modal = document.getElementById('bulkEditModal');
        if (modal) modal.classList.add('hidden');
    };

    window.submitBulkEdit = function (entity) {
        const ids = getSelectedIds();
        if (ids.length === 0) { alert('No rows selected.'); return; }
        const form = document.getElementById('bulkEditForm');
        const fd = new FormData(form);
        const updates = {};
        for (const [k, v] of fd.entries()) {
            if (v !== '' && v !== null) {
                updates[k] = v;
            }
        }
        if (Object.keys(updates).length === 0) {
            alert('Please fill at least one field to update.');
            return;
        }

        fetch(`/api/bulk/${entity}/edit`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ids: ids, updates: updates })
        })
        .then(r => r.json())
        .then(res => {
            if (res.success) {
                window.closeBulkEditModal();
                const msg = res.message || `Saved changes to ${res.affected} record(s)!`;
                if (window.queueErpToast) window.queueErpToast(msg, 'success');
                window.location.reload();
            } else {
                if (window.showErpToast) window.showErpToast(res.message || 'Bulk edit failed.', 'danger');
                else alert(res.message || 'Bulk edit failed.');
            }
        })
        .catch(err => {
            if (window.showErpToast) window.showErpToast('Error: ' + err, 'danger');
            else alert('Error: ' + err);
        });
    };
})();
