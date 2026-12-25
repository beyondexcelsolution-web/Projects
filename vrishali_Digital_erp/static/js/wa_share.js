function _ensureWaPdfModal() {
    let modal = document.getElementById('waPdfShareModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'waPdfShareModal';
    modal.className = 'fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-[120] flex items-center justify-center p-4 hidden no-print';
    modal.innerHTML = `
        <div class="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
            <div class="px-5 py-3.5 bg-emerald-600 text-white flex items-center justify-between">
                <div class="flex items-center gap-2 font-extrabold text-sm">
                    <i class="fa-brands fa-whatsapp text-lg"></i>
                    <span>WhatsApp + PDF Ready</span>
                </div>
                <button type="button" onclick="closeWaPdfModal()" class="text-white/80 hover:text-white text-lg font-bold">&times;</button>
            </div>
            <div class="p-5 space-y-3 text-xs text-slate-700" id="waPdfModalBody"></div>
        </div>
    `;
    modal.addEventListener('click', (e) => {
        if (e.target === modal) closeWaPdfModal();
    });
    document.body.appendChild(modal);
    return modal;
}

function closeWaPdfModal() {
    const m = document.getElementById('waPdfShareModal');
    if (m) m.classList.add('hidden');
}

function _copyWaPdfAgain(filename, btn) {
    fetch('/api/whatsapp/recopy-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename })
    })
        .then(r => r.json())
        .then(d => {
            if (btn) {
                const orig = btn.innerHTML;
                btn.innerHTML = d.success ? '<i class="fa-solid fa-check mr-1"></i> PDF Copied!' : 'Saved in Downloads';
                setTimeout(() => { btn.innerHTML = orig; }, 2500);
            }
        }).catch(() => {});
}

function _revealWaPdfFolder(filename) {
    fetch('/api/whatsapp/reveal-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename })
    }).catch(() => {});
}

function showWaPdfModal(res, wasBlocked) {
    const modal = _ensureWaPdfModal();
    const body = document.getElementById('waPdfModalBody');
    const fname = res.filename || 'Document.pdf';
    const escFname = fname.replace(/\\/g, '\\\\').replace(/'/g, "\\'");

    const statusBadge = res.clipboard_copied
        ? `<div class="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-950 space-y-1">
               <div class="font-black text-emerald-700 flex items-center gap-1.5">
                   <i class="fa-solid fa-circle-check"></i>
                   <span>PDF Copied to Clipboard! (${fname})</span>
               </div>
               <p class="text-[11px] leading-relaxed">
                   <strong>WhatsApp chat me click karke <kbd class="px-1.5 py-0.5 bg-white border border-emerald-300 rounded font-mono font-black">Ctrl + V</kbd> dabayein</strong> — PDF turant attach ho jayegi!
               </p>
           </div>`
        : `<div class="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-950 space-y-1">
               <div class="font-black text-amber-800">PDF Saved in Downloads/vrishali_PDFs</div>
               <p class="text-[11px]">WhatsApp chat me <strong>Attach (&plus; / Clip) &rarr; Document</strong> se <strong>${fname}</strong> select karein (ya niche <em>Open PDF Folder</em> se drag-drop karein).</p>
           </div>`;

    const waBtn = res.wa_url
        ? `<a href="${res.wa_url}" target="_blank" class="w-full py-2.5 px-4 bg-emerald-600 hover:bg-emerald-700 text-white font-extrabold rounded-xl shadow flex items-center justify-center gap-2 text-xs">
               <i class="fa-brands fa-whatsapp text-base"></i>
               <span>${wasBlocked ? 'Open WhatsApp Chat (Click Here)' : 'Re-Open WhatsApp Chat'}</span>
           </a>`
        : '';

    body.innerHTML = `
        ${statusBadge}
        ${waBtn}
        <div class="grid grid-cols-3 gap-2 pt-1">
            <button type="button" onclick="_copyWaPdfAgain('${escFname}', this)" class="py-2 px-2 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 rounded-lg font-bold text-[11px]">
                <i class="fa-regular fa-copy mr-1"></i> Copy PDF
            </button>
            <button type="button" onclick="_revealWaPdfFolder('${escFname}')" class="py-2 px-2 bg-slate-100 hover:bg-slate-200 text-slate-800 border border-slate-200 rounded-lg font-bold text-[11px]">
                <i class="fa-solid fa-folder-open mr-1"></i> Open Folder
            </button>
            <a href="${res.pdf_url}" download="${fname}" class="py-2 px-2 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg font-bold text-[11px] text-center">
                <i class="fa-solid fa-download mr-1"></i> Save PDF
            </a>
        </div>
        <p class="text-[10px] text-slate-400 text-center">Saved at: ${res.saved_path || 'Downloads/vrishali_PDFs'}</p>
    `;
    modal.classList.remove('hidden');
}

function sendWhatsAppWithPdf(kind, objId, extraQuery) {
    // Pre-open blank tab synchronously during click so Edge/Chrome never blocks WhatsApp popup
    let waWin = null;
    try {
        waWin = window.open('about:blank', '_blank');
    } catch (e) {
        waWin = null;
    }

    const q = extraQuery ? ('?' + extraQuery.replace(/^\?/, '')) : '';
    fetch(`/api/whatsapp/prepare-pdf/${kind}/${objId}${q}`, { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (!res.success) {
                if (waWin && !waWin.closed) waWin.close();
                alert(res.message || 'Could not generate PDF');
                return;
            }
            let blocked = false;
            if (res.wa_url) {
                if (waWin && !waWin.closed) {
                    waWin.location.href = res.wa_url;
                } else {
                    const win2 = window.open(res.wa_url, '_blank');
                    if (!win2) blocked = true;
                }
            } else if (waWin && !waWin.closed) {
                waWin.close();
            }
            showWaPdfModal(res, blocked);
        })
        .catch(err => {
            if (waWin && !waWin.closed) waWin.close();
            alert('WhatsApp PDF error: ' + err);
        });
}

document.addEventListener('DOMContentLoaded', () => {
    try {
        const params = new URLSearchParams(window.location.search);
        const kind = params.get('auto_wa_kind');
        const id = params.get('auto_wa_id');
        if (kind && id) {
            // Async DOMContentLoaded has no user click gesture, so fetch prepare-pdf and show clear button modal without triggering popup block
            fetch(`/api/whatsapp/prepare-pdf/${kind}/${id}`, { method: 'POST' })
                .then(r => r.json())
                .then(res => { if (res.success) showWaPdfModal(res, true); })
                .catch(() => {});
        }
    } catch (e) {}
});
