let _lastWaShareData = null;
window._waWebWinRef = window._waWebWinRef || null;

function _hasTrackedWebTab() {
    try {
        return !!(window._waWebWinRef && !window._waWebWinRef.closed);
    } catch (e) {
        return false;
    }
}

function _ensureWaPdfModal() {
    let modal = document.getElementById('waPdfShareModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'waPdfShareModal';
    modal.className = 'fixed inset-0 bg-slate-900/60 backdrop-blur-xs z-[120] flex items-center justify-center p-4 hidden no-print';
    modal.innerHTML = `
        <div class="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
            <div class="px-5 py-3.5 bg-emerald-600 text-white flex items-center justify-between">
                <div class="flex items-center gap-2 font-extrabold text-sm">
                    <i class="fa-brands fa-whatsapp text-lg"></i>
                    <span>WhatsApp + PDF Share</span>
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
    return fetch('/api/whatsapp/recopy-pdf', {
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
            return d;
        }).catch(() => ({ success: false }));
}

function _revealWaPdfFolder(filename) {
    return fetch('/api/whatsapp/reveal-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename })
    }).catch(() => {});
}

function _setWaLaunchHint(msg, tone) {
    const el = document.getElementById('waLaunchHint');
    if (!el) return;
    el.className = `p-2.5 rounded-xl text-[11px] font-bold border ${
        tone === 'warn'
            ? 'bg-amber-50 border-amber-200 text-amber-900'
            : 'bg-emerald-50 border-emerald-200 text-emerald-900'
    }`;
    el.innerHTML = msg;
    el.classList.remove('hidden');
}

function _autoAttachWaPdf(btn, retryCount) {
    const d = _lastWaShareData;
    if (!d) return;
    const tries = retryCount || 0;
    const orig = btn ? btn.innerHTML : '';
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1.5"></i> WhatsApp Chat + PDF Open Ho Raha Hai...';
    }
    _setWaLaunchHint('<i class="fa-solid fa-spinner fa-spin mr-1"></i> WhatsApp Web me customer chat kholkar PDF + Message automatically attach ki ja rahi hai...');
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), 65000) : null;
    fetch('/api/whatsapp/auto-attach', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            filename: d.filename || '',
            phone: d.phone || '',
            wa_text: d.wa_text || ''
        }),
        signal: ctrl ? ctrl.signal : undefined
    })
        .then(r => r.json())
        .then(res => {
            if (timer) clearTimeout(timer);
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = orig;
            }
            if (res.success && res.attached) {
                _setWaLaunchHint(
                    `<i class="fa-solid fa-circle-check mr-1"></i> ${res.message || 'Chat me PDF aur Message dono attach ho gaye hain — bas Send button dabayein!'}`
                );
            } else if (res.needs_qr) {
                const qrHtml = res.qr_data_url
                    ? `<div class="my-2 text-center"><img id="waLiveQrImg" src="${res.qr_data_url}" alt="WhatsApp QR" class="w-52 h-52 mx-auto rounded-xl border-2 border-amber-300 bg-white p-2 shadow-sm"></div>`
                    : '';
                _setWaLaunchHint(
                    `<div class="space-y-1.5 text-center">
                        <div class="font-black text-amber-900"><i class="fa-solid fa-qrcode mr-1"></i>1-Time Setup: Mobile WhatsApp Se Scan Karein</div>
                        ${qrHtml}
                        <p class="text-[11px] text-slate-700">Phone me <strong>WhatsApp &rarr; Linked Devices &rarr; Link a Device</strong> kholkar yeh QR scan karein. Scan hote hi chat me PDF khud attach ho jayegi!</p>
                        <button type="button" onclick="_autoAttachWaPdf(document.getElementById('waAutoAttachBtn'))" class="px-3 py-1 bg-amber-600 hover:bg-amber-700 text-white rounded-lg font-extrabold text-[11px]">
                            <i class="fa-solid fa-rotate-right mr-1"></i> Refresh QR / Retry
                        </button>
                    </div>`,
                    'warn'
                );
                _startWaConnectPoll(() => _autoAttachWaPdf(document.getElementById('waAutoAttachBtn')));
            } else {
                _setWaLaunchHint(
                    `<i class="fa-solid fa-triangle-exclamation mr-1"></i> ${res.message || 'Auto-attach fail hua — Retry ya neeche fallback options dekhein.'}`,
                    'warn'
                );
            }
        })
        .catch(err => {
            if (timer) clearTimeout(timer);
            if (tries < 1 && !(err && err.name === 'AbortError')) {
                setTimeout(() => _autoAttachWaPdf(btn, tries + 1), 1000);
                return;
            }
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = orig;
            }
            const msg = (err && err.name === 'AbortError')
                ? 'WhatsApp Web ko load hone me zyada time lag raha hai — browser window check karke Retry dabayein.'
                : 'Local ERP server reconnect ho raha hai — 2 second baad dobara Retry button dabayein.';
            _setWaLaunchHint(`<i class="fa-solid fa-triangle-exclamation mr-1"></i> ${msg}`, 'warn');
        });
}

function _launchWaAppDirect(btn, withAutoPaste) {
    const d = _lastWaShareData;
    if (!d) return;
    const orig = btn ? btn.innerHTML : '';
    if (btn) btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1"></i> WhatsApp App me Chat + PDF Attach Ho Raha Hai...';
    _setWaLaunchHint('<i class="fa-solid fa-spinner fa-spin mr-1"></i> WhatsApp Desktop App kholkar Message + Invoice PDF attach ki ja rahi hai...');
    fetch('/api/whatsapp/launch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            target: 'app',
            filename: d.filename || '',
            wa_app_url: d.wa_app_url || '',
            auto_paste: withAutoPaste !== false
        })
    })
        .then(r => r.json())
        .then(res => {
            if (btn) btn.innerHTML = orig;
            if (res.success) {
                if (res.pdf_attached) {
                    _setWaLaunchHint(
                        '<i class="fa-solid fa-circle-check mr-1"></i> <strong>WhatsApp App</strong> me chat ke saath <strong>Message + Invoice PDF</strong> attach ho gaye hain — bas <strong>Send</strong> dabayein!'
                    );
                } else {
                    const codeTag = res.uia_code ? ` <span class="text-[10px] opacity-75">(${res.uia_code})</span>` : '';
                    _setWaLaunchHint(
                        `<i class="fa-solid fa-circle-check mr-1"></i> <strong>WhatsApp App</strong> me chat + message khul gaya hai aur auto-paste trigger hua hai.${codeTag}`,
                        'warn'
                    );
                }
            } else if (res.not_installed) {
                _setWaLaunchHint(
                    '<i class="fa-solid fa-triangle-exclamation mr-1"></i> WhatsApp Desktop App is PC par nahi mila — <strong>WhatsApp Web</strong> use ho raha hai.',
                    'warn'
                );
            } else {
                _setWaLaunchHint(res.message || 'Could not launch WhatsApp App.', 'warn');
            }
        })
        .catch(() => {
            if (btn) btn.innerHTML = orig;
            if (d.wa_app_url) window.location.href = d.wa_app_url;
        });
}

function _focusExistingWaWeb(btn) {
    const d = _lastWaShareData;
    if (!d) return;
    const orig = btn ? btn.innerHTML : '';
    if (btn) btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1"></i> Focusing WhatsApp Web...';
    fetch('/api/whatsapp/launch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target: 'web_focus', filename: d.filename || '' })
    })
        .then(r => r.json())
        .then(res => {
            if (btn) btn.innerHTML = orig;
            if (_hasTrackedWebTab()) {
                try { window._waWebWinRef.focus(); } catch (e) {}
            }
            if (res.focused || _hasTrackedWebTab()) {
                _setWaLaunchHint(
                    '<i class="fa-solid fa-circle-check mr-1"></i> Already-open <strong>WhatsApp Web</strong> window samne aa gaya (bina reload kiye). Chat kholkar <kbd class="px-1 bg-white border rounded font-mono">Ctrl + V</kbd> dabayein — PDF clipboard me ready hai!'
                );
            } else {
                _openWaWebTrackedTab();
            }
        })
        .catch(() => {
            if (btn) btn.innerHTML = orig;
            _openWaWebTrackedTab();
        });
}

function _openWaWebTrackedTab() {
    const d = _lastWaShareData;
    if (!d) return;
    const targetUrl = d.wa_web_url || d.wa_url;
    if (!targetUrl) return;
    fetch('/api/whatsapp/launch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target: 'web_chat', filename: d.filename || '' })
    }).catch(() => {});

    try {
        if (_hasTrackedWebTab()) {
            window._waWebWinRef.location.href = targetUrl;
            window._waWebWinRef.focus();
        } else {
            window._waWebWinRef = window.open(targetUrl, 'vrishali_wa_web_tab');
        }
    } catch (e) {
        window._waWebWinRef = window.open(targetUrl, 'vrishali_wa_web_tab');
    }
    _setWaLaunchHint(
        '<i class="fa-solid fa-circle-check mr-1"></i> Same WhatsApp Web tab me customer chat open ho rahi hai. Chat load hote hi <kbd class="px-1 bg-white border rounded font-mono">Ctrl + V</kbd> dabayein PDF attach karne ke liye.'
    );
}

function _copyPlainText(text, btn, doneLabel) {
    if (!text) return;
    const orig = btn ? btn.innerHTML : '';
    const ok = () => {
        if (btn) {
            btn.innerHTML = `<i class="fa-solid fa-check mr-1"></i> ${doneLabel}`;
            setTimeout(() => { btn.innerHTML = orig; }, 2000);
        }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(ok).catch(() => {});
    }
}

function _copyWaMessageText(btn) {
    const d = _lastWaShareData;
    if (!d || !d.wa_text) return;
    _copyPlainText(d.wa_text, btn, 'Msg Copied!');
    _setWaLaunchHint(
        '<i class="fa-solid fa-info-circle mr-1"></i> Text copy hua hai — agar PDF attach karni hai to msg paste karke <strong>Copy PDF</strong> dabakar <kbd class="px-1 bg-white border rounded font-mono">Ctrl + V</kbd> karein.',
        'warn'
    );
}

function _copyWaPhone(btn) {
    const d = _lastWaShareData;
    if (!d || !d.phone) return;
    const clean10 = d.phone.length === 12 && d.phone.startsWith('91') ? d.phone.slice(2) : d.phone;
    _copyPlainText(clean10, btn, 'No. Copied!');
}

async function _nativeShareWaPdf(btn) {
    const d = _lastWaShareData;
    if (!d || !d.pdf_url) return;
    const orig = btn ? btn.innerHTML : '';
    if (btn) btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1"></i> Preparing File...';
    try {
        const resp = await fetch(d.pdf_url);
        const blob = await resp.blob();
        const file = new File([blob], d.filename || 'Document.pdf', { type: 'application/pdf' });
        if (navigator.canShare && navigator.canShare({ files: [file] })) {
            await navigator.share({
                files: [file],
                title: d.filename || 'Document PDF',
                text: d.wa_text || ''
            });
            if (btn) btn.innerHTML = '<i class="fa-solid fa-check mr-1"></i> Shared!';
            setTimeout(() => { if (btn) btn.innerHTML = orig; }, 2500);
            return;
        }
    } catch (e) {
        if (e && e.name === 'AbortError') {
            if (btn) btn.innerHTML = orig;
            return;
        }
    }
    if (btn) btn.innerHTML = orig;
    _launchWaAppDirect(btn);
}

function showWaPdfModal(res, autoTrigger) {
    _lastWaShareData = res;
    const modal = _ensureWaPdfModal();
    const body = document.getElementById('waPdfModalBody');
    const fname = res.filename || 'Document.pdf';
    const escFname = fname.replace(/\\/g, '\\\\').replace(/'/g, "\\'");
    const env = res.env || {};
    const trackedTabOpen = _hasTrackedWebTab();
    const webAlreadyOpen = Boolean(env.web_open || trackedTabOpen);
    const appOpen = Boolean(env.app_open);
    const appInstalled = Boolean(env.app_installed || appOpen);
    const bridgeReady = Boolean(env.bridge_open || env.session_saved);

    const detectedChips = [];
    if (appOpen) {
        detectedChips.push('<span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-extrabold text-[10px]"><i class="fa-solid fa-circle-check mr-1"></i>WhatsApp App Open Hai ✓</span>');
    } else if (appInstalled) {
        detectedChips.push('<span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-extrabold text-[10px]"><i class="fa-brands fa-whatsapp mr-1"></i>WhatsApp App Installed ✓</span>');
    } else if (env.session_saved) {
        detectedChips.push('<span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-extrabold text-[10px]"><i class="fa-solid fa-circle-check mr-1"></i>WhatsApp Connected ✓</span>');
    } else if (webAlreadyOpen) {
        detectedChips.push('<span class="px-2 py-0.5 rounded-full bg-sky-100 text-sky-800 font-extrabold text-[10px]"><i class="fa-solid fa-globe mr-1"></i>WhatsApp Web Open ✓</span>');
    } else {
        detectedChips.push('<span class="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-bold text-[10px]"><i class="fa-solid fa-qrcode mr-1"></i>1-Time QR Scan</span>');
    }

    const custStrip = (res.customer_name || res.phone) ? `
        <div class="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
            <div class="min-w-0">
                <div class="font-extrabold text-slate-900 truncate">${res.customer_name || 'Customer'}</div>
                <div class="text-[10px] font-mono text-slate-500">${res.phone || 'Phone not saved'}</div>
            </div>
            ${res.phone ? `<button type="button" onclick="_copyWaPhone(this)" class="px-2.5 py-1 bg-white border border-slate-300 hover:bg-slate-100 rounded-lg font-bold text-[10px] shrink-0"><i class="fa-regular fa-copy mr-0.5"></i> Copy No.</button>` : ''}
        </div>` : '';

    const statusBadge = `<div class="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-950 space-y-1">
               <div class="font-black text-emerald-700 flex items-center justify-between gap-1.5">
                   <span><i class="fa-solid fa-circle-check mr-1"></i>Invoice PDF Ready</span>
                   ${detectedChips.join('')}
               </div>
           </div>`;

    const canWebShare = !!(navigator.share && navigator.canShare);
    const manualFallbacks = [];
    if (canWebShare) {
        manualFallbacks.push(`
            <button type="button" onclick="_nativeShareWaPdf(this)" class="w-full py-2 px-3 bg-slate-900 hover:bg-slate-800 text-white font-bold rounded-xl flex items-center justify-center gap-2 text-[11px]">
                <i class="fa-solid fa-share-nodes"></i>
                <span>Windows Direct File Share</span>
            </button>
        `);
    }
    if (webAlreadyOpen) {
        manualFallbacks.push(`
            <button type="button" id="waWebFocusBtn" onclick="_focusExistingWaWeb(this)" class="w-full py-2 px-3 bg-sky-50 hover:bg-sky-100 text-sky-900 border border-sky-200 font-bold rounded-xl flex items-center justify-center gap-2 text-[11px]">
                <i class="fa-solid fa-window-restore"></i>
                <span>Switch to Existing Browser WhatsApp</span>
            </button>
        `);
    }
    if (appInstalled) {
        manualFallbacks.push(`
            <button type="button" id="waAutoAttachBtn" onclick="_autoAttachWaPdf(this)" class="w-full py-2 px-3 bg-indigo-50 hover:bg-indigo-100 text-indigo-800 border border-indigo-200 font-bold rounded-xl flex items-center justify-center gap-2 text-[11px]">
                <i class="fa-solid fa-globe"></i>
                <span>Use Web Auto-Attach Instead (QR Link)</span>
            </button>
        `);
    }

    const primaryActionHtml = appInstalled
        ? `<button type="button" id="waAppPrimaryBtn" onclick="_launchWaAppDirect(this, true)" class="w-full py-3 px-4 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-extrabold rounded-xl shadow-md flex items-center justify-center gap-2 text-xs">
               <i class="fa-brands fa-whatsapp text-base"></i>
               <span>${appOpen ? 'Open Running WhatsApp App (Msg + PDF)' : 'Open Installed WhatsApp App (Msg + PDF)'}</span>
           </button>`
        : (webAlreadyOpen
            ? `<button type="button" id="waWebFocusBtn" onclick="_focusExistingWaWeb(this)" class="w-full py-3 px-4 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-extrabold rounded-xl shadow-md flex items-center justify-center gap-2 text-xs">
                   <i class="fa-solid fa-window-restore"></i>
                   <span>Open Already-Running WhatsApp Web</span>
               </button>`
            : `<button type="button" id="waAutoAttachBtn" onclick="_autoAttachWaPdf(this)" class="w-full py-3 px-4 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-extrabold rounded-xl shadow-md flex items-center justify-center gap-2 text-xs">
                   <i class="fa-brands fa-whatsapp text-base"></i>
                   <span>${bridgeReady ? 'Open WhatsApp with PDF + Message Attached' : 'Connect WhatsApp & Auto-Attach PDF + Msg'}</span>
               </button>`);

    body.innerHTML = `
        ${statusBadge}
        ${custStrip}
        <div id="waLaunchHint" class="hidden"></div>
        <div class="space-y-2">
            ${primaryActionHtml}
        </div>
        <div class="grid grid-cols-4 gap-1.5 pt-1">
            <button type="button" onclick="_copyWaPdfAgain('${escFname}', this)" class="py-1.5 px-1.5 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 rounded-lg font-bold text-[10px]">
                <i class="fa-regular fa-copy mr-0.5"></i> Copy PDF
            </button>
            <button type="button" onclick="_copyWaMessageText(this)" class="py-1.5 px-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg font-bold text-[10px]">
                <i class="fa-regular fa-message mr-0.5"></i> Copy Msg
            </button>
            <button type="button" onclick="_revealWaPdfFolder('${escFname}')" class="py-1.5 px-1.5 bg-slate-100 hover:bg-slate-200 text-slate-800 border border-slate-200 rounded-lg font-bold text-[10px]" title="Open PDF Folder">
                <i class="fa-solid fa-folder-open mr-0.5"></i> Folder
            </button>
            <a href="${res.pdf_url}" download="${fname}" class="py-1.5 px-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg font-bold text-[10px] text-center">
                <i class="fa-solid fa-download mr-0.5"></i> PDF
            </a>
        </div>
        ${manualFallbacks.length ? `
        <details class="pt-1 text-[11px]">
            <summary class="cursor-pointer font-bold text-slate-500 hover:text-slate-700 select-none">Other Options</summary>
            <div class="mt-2 space-y-1.5">${manualFallbacks.join('')}</div>
        </details>` : ''}
        <p class="text-[10px] text-slate-400 text-center break-all">${fname} · ${res.saved_path || 'Downloads/vrishali_PDFs'}</p>
    `;
    modal.classList.remove('hidden');
    // Automatically open installed WhatsApp Desktop App (never Web App when Desktop App is installed!)
    if (appInstalled) {
        _launchWaAppDirect(document.getElementById('waAppPrimaryBtn'), true);
    } else if (webAlreadyOpen) {
        _focusExistingWaWeb(document.getElementById('waWebFocusBtn'));
    } else {
        _autoAttachWaPdf(document.getElementById('waAutoAttachBtn'));
    }
}

function sendWhatsAppWithPdf(kind, objId, extraQuery, autoTrigger) {
    const q = extraQuery ? ('?' + extraQuery.replace(/^\?/, '')) : '';
    fetch(`/api/whatsapp/prepare-pdf/${kind}/${objId}${q}`, { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (!res.success) {
                alert(res.message || 'Could not generate PDF');
                return;
            }
            showWaPdfModal(res, true);
        })
        .catch(err => {
            alert('WhatsApp PDF error: ' + err);
        });
}

document.addEventListener('DOMContentLoaded', () => {
    try {
        const params = new URLSearchParams(window.location.search);
        const kind = params.get('auto_wa_kind');
        const id = params.get('auto_wa_id');
        if (kind && id) {
            sendWhatsAppWithPdf(kind, id, '', true);
        }
    } catch (e) {}
});

// ================= WHATSAPP 1-TIME CONNECT / STATUS MODAL =================
let _waPollTimer = null;

function _updateAllWaStatusBadges(connected) {
    const navBtn = document.getElementById('navWaStatusBtn');
    const navTxt = document.getElementById('navWaStatusText');
    if (navBtn && navTxt) {
        navBtn.className = `hidden sm:inline-flex items-center px-2.5 py-1.5 rounded-xl border text-[11px] font-extrabold transition ${
            connected
                ? 'bg-emerald-50 hover:bg-emerald-100 border-emerald-300 text-emerald-700'
                : 'bg-amber-50 hover:bg-amber-100 border-amber-300 text-amber-800'
        }`;
        navTxt.innerText = connected ? 'WA Connected ✓' : 'Connect WhatsApp';
    }
    document.querySelectorAll('[data-wa-status-badge]').forEach(el => {
        el.className = `px-2.5 py-0.5 rounded-full text-[10px] font-extrabold uppercase ${
            connected ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
        }`;
        el.innerText = connected ? 'Connected ✓ (Ready for 1-Click PDF)' : 'Not Connected (QR Scan Needed)';
    });
}

function _stopWaConnectPoll() {
    if (_waPollTimer) {
        clearInterval(_waPollTimer);
        _waPollTimer = null;
    }
}

function closeWaConnectModal() {
    _stopWaConnectPoll();
    const m = document.getElementById('waConnectModal');
    if (m) m.classList.add('hidden');
}

function _ensureWaConnectModal() {
    let modal = document.getElementById('waConnectModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'waConnectModal';
    modal.className = 'fixed inset-0 bg-slate-900/60 backdrop-blur-xs z-[130] flex items-center justify-center p-4 hidden no-print';
    modal.innerHTML = `
        <div class="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
            <div class="px-5 py-3.5 bg-gradient-to-r from-emerald-600 to-teal-600 text-white flex items-center justify-between">
                <div class="flex items-center gap-2 font-extrabold text-sm">
                    <i class="fa-brands fa-whatsapp text-lg"></i>
                    <span>Connect WhatsApp Mobile (1-Time)</span>
                </div>
                <button type="button" onclick="closeWaConnectModal()" class="text-white/80 hover:text-white text-lg font-bold">&times;</button>
            </div>
            <div class="p-5 space-y-3 text-xs text-slate-700" id="waConnectModalBody"></div>
        </div>
    `;
    modal.addEventListener('click', (e) => {
        if (e.target === modal) closeWaConnectModal();
    });
    document.body.appendChild(modal);
    return modal;
}

function _setWaConnectBanner(html, tone) {
    const box = document.getElementById('waConnectStatusBox');
    if (!box) return;
    const cls = tone === 'ok'
        ? 'bg-emerald-50 border-emerald-300 text-emerald-950'
        : (tone === 'warn' ? 'bg-amber-50 border-amber-300 text-amber-950' : 'bg-slate-50 border-slate-200 text-slate-800');
    box.className = `p-3 rounded-xl border text-xs space-y-1.5 ${cls}`;
    box.innerHTML = html;
}

function _renderWaQrHtml(qrUrl) {
    const imgBlock = qrUrl
        ? `<div class="my-2 text-center"><img id="waLiveQrImg" src="${qrUrl}" alt="WhatsApp QR Scanner" class="w-56 h-56 mx-auto rounded-2xl border-2 border-emerald-300 bg-white p-2 shadow-sm"></div>`
        : `<div class="py-6 text-center text-slate-500"><i class="fa-solid fa-spinner fa-spin mr-1"></i> QR code load ho raha hai...</div>`;
    return `
        <div class="text-center space-y-1.5">
            <div class="font-black text-slate-900 text-xs"><i class="fa-solid fa-qrcode text-emerald-600 mr-1"></i>Mobile WhatsApp Se QR Scan Karein</div>
            ${imgBlock}
            <p class="text-[11px] text-slate-600">Phone me <strong>WhatsApp &rarr; Linked Devices &rarr; Link a Device</strong> kholkar yeh code scan karein.</p>
        </div>
    `;
}

function _startWaConnectPoll(onConnectedCb) {
    _stopWaConnectPoll();
    let ticks = 0;
    _waPollTimer = setInterval(() => {
        ticks += 1;
        if (ticks > 48) {
            _stopWaConnectPoll();
            return;
        }
        fetch('/api/whatsapp/bridge-status')
            .then(r => r.json())
            .then(st => {
                if (st.qr_data_url) {
                    const img = document.getElementById('waLiveQrImg');
                    if (img) img.src = st.qr_data_url;
                }
                if (st.logged_in || st.session_saved) {
                    _stopWaConnectPoll();
                    _updateAllWaStatusBadges(true);
                    _setWaConnectBanner(
                        '<div class="font-black text-emerald-700 text-center py-2"><i class="fa-solid fa-circle-check mr-1"></i>WhatsApp Mobile Connected ✓</div>' +
                        '<p class="text-[11px] text-center">Ab kisi bhi bill par <strong>WhatsApp + PDF</strong> dabate hi chat me Message + PDF dono khud attach hokar khulenge.</p>',
                        'ok'
                    );
                    if (typeof onConnectedCb === 'function') {
                        onConnectedCb();
                    }
                }
            })
            .catch(() => {});
    }, 2500);
}

function _connectWaStart(btn) {
    const orig = btn ? btn.innerHTML : '';
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1.5"></i> QR Scanner Load Ho Raha Hai...';
    }
    _setWaConnectBanner('<div class="py-4 text-center"><i class="fa-solid fa-spinner fa-spin mr-1 text-emerald-600"></i> WhatsApp QR scanner load ho raha hai (5-10 sec)...</div>');
    fetch('/api/whatsapp/bridge-connect', { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = orig;
            }
            if (res.success && res.logged_in) {
                _stopWaConnectPoll();
                _updateAllWaStatusBadges(true);
                _setWaConnectBanner(
                    `<div class="font-black text-emerald-700 text-center py-2"><i class="fa-solid fa-circle-check mr-1"></i>${res.message}</div>`,
                    'ok'
                );
            } else if (res.needs_qr) {
                _updateAllWaStatusBadges(false);
                _setWaConnectBanner(_renderWaQrHtml(res.qr_data_url || ''), 'warn');
                _startWaConnectPoll();
            } else {
                _setWaConnectBanner(`<div class="font-bold text-rose-700">${res.message || 'Could not load WhatsApp QR'}</div>`, 'warn');
            }
        })
        .catch(err => {
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = orig;
            }
            _setWaConnectBanner(`<div class="font-bold text-rose-700">Connection error: ${err}</div>`, 'warn');
        });
}

function _disconnectWaFromPage(btn) {
    if (!confirm('Disconnect WhatsApp Web session? Iske baad aap naya mobile number connect kar sakenge.')) return;
    const orig = btn ? btn.innerHTML : '';
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1"></i> Disconnecting...';
    }
    fetch('/api/whatsapp/bridge-disconnect', { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = orig;
            }
            _stopWaConnectPoll();
            _updateAllWaStatusBadges(false);
            if (document.getElementById('waConnectStatusBox')) {
                _setWaConnectBanner('<div class="font-bold text-amber-800 text-center"><i class="fa-solid fa-power-off mr-1"></i>WhatsApp disconnect ho gaya. Naya mobile connect karne ke liye niche button dabayein.</div>', 'warn');
            }
            if (window.showErpToast) window.showErpToast(res.message || 'WhatsApp disconnected', 'info');
        })
        .catch(err => {
            if (btn) {
                btn.disabled = false;
                btn.innerHTML = orig;
            }
            if (window.showErpToast) window.showErpToast('Error: ' + err, 'danger');
        });
}

function openWaConnectModal() {
    const modal = _ensureWaConnectModal();
    const body = document.getElementById('waConnectModalBody');
    body.innerHTML = `
        <div id="waConnectStatusBox" class="p-3 rounded-xl border bg-slate-50 border-slate-200 text-xs">
            <div class="py-3 text-center"><i class="fa-solid fa-spinner fa-spin mr-1 text-emerald-600"></i> WhatsApp status check ho raha hai...</div>
        </div>
        <div class="space-y-2">
            <button type="button" id="waConnectStartBtn" onclick="_connectWaStart(this)" class="w-full py-2.5 px-4 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-extrabold rounded-xl shadow flex items-center justify-center gap-2 text-xs">
                <i class="fa-solid fa-qrcode"></i>
                <span>Refresh QR / Check Connection</span>
            </button>
            <button type="button" onclick="_disconnectWaFromPage(this)" class="w-full py-2 px-4 bg-white hover:bg-rose-50 text-rose-700 border border-rose-200 font-bold rounded-xl flex items-center justify-center gap-2 text-[11px]">
                <i class="fa-solid fa-power-off"></i>
                <span>Disconnect / Change Number</span>
            </button>
        </div>
    `;
    modal.classList.remove('hidden');

    fetch('/api/whatsapp/bridge-status')
        .then(r => r.json())
        .then(st => {
            if (st.app_installed) {
                _setWaConnectBanner(
                    '<div class="font-black text-emerald-700 text-center py-2"><i class="fa-solid fa-circle-check mr-1"></i>Windows WhatsApp Desktop App Installed &amp; Ready ✓</div>' +
                    '<p class="text-[11px] text-center">Aapke PC me <strong>WhatsApp App</strong> pehle se installed hai — bill par <strong>WhatsApp + PDF</strong> dabate hi seedha WhatsApp App khulkar Message + PDF attach karega (Web App nahi khulega).</p>',
                    'ok'
                );
                return;
            }
            const connected = Boolean(st.logged_in || st.session_saved);
            _updateAllWaStatusBadges(connected);
            if (connected) {
                _setWaConnectBanner(
                    '<div class="font-black text-emerald-700 text-center py-2"><i class="fa-solid fa-circle-check mr-1"></i>WhatsApp Mobile Connected Hai ✓</div>' +
                    '<p class="text-[11px] text-center">Ab har bill par <strong>WhatsApp + PDF</strong> dabate hi chat me Message + PDF dono khud attach hokar aayenge.</p>',
                    'ok'
                );
            } else if (st.needs_qr && st.qr_data_url) {
                _setWaConnectBanner(_renderWaQrHtml(st.qr_data_url), 'warn');
                _startWaConnectPoll();
            } else {
                // Immediately load the QR scanner automatically when not connected yet
                _connectWaStart(document.getElementById('waConnectStartBtn'));
            }
        })
        .catch(() => {
            _connectWaStart(document.getElementById('waConnectStartBtn'));
        });
}

function sendCustomerBirthdayWish(custId, fallbackUrl) {
    fetch(`/api/whatsapp/birthday/${custId}`, { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (!res.success) {
                alert(res.message || 'Could not prepare Birthday Wish');
                return;
            }
            if (res.launched === 'app') {
                if (typeof showToast === 'function') showToast(`Birthday Wish opened in WhatsApp App for ${res.customer_name}!`, 'success');
                return;
            }
            window.open(res.wa_web_url || res.wa_url || fallbackUrl, '_blank', 'noopener');
        })
        .catch(() => {
            if (fallbackUrl) window.open(fallbackUrl, '_blank', 'noopener');
        });
}
