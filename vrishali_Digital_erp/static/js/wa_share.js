function showWaPdfToast(msg) {
    let toast = document.getElementById('waPdfToast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'waPdfToast';
        toast.className = 'fixed bottom-5 right-5 z-[100] max-w-sm bg-slate-900 text-white px-4 py-3 rounded-2xl shadow-2xl border border-emerald-400 text-xs flex items-start gap-2.5 no-print';
        document.body.appendChild(toast);
    }
    toast.innerHTML = '<i class="fa-brands fa-whatsapp text-emerald-400 text-lg mt-0.5"></i><div>' + msg + '</div>';
    toast.classList.remove('hidden');
    clearTimeout(window._waToastTimer);
    window._waToastTimer = setTimeout(() => toast.classList.add('hidden'), 11000);
}

function sendWhatsAppWithPdf(kind, objId, extraQuery) {
    const q = extraQuery ? ('?' + extraQuery.replace(/^\?/, '')) : '';
    fetch(`/api/whatsapp/prepare-pdf/${kind}/${objId}${q}`, { method: 'POST' })
        .then(r => r.json())
        .then(res => {
            if (!res.success) {
                alert(res.message || 'Could not generate PDF');
                return;
            }
            const a = document.createElement('a');
            a.href = res.pdf_url;
            a.download = res.filename || 'Document.pdf';
            document.body.appendChild(a);
            a.click();
            a.remove();

            let blocked = false;
            if (res.wa_url) {
                const win = window.open(res.wa_url, '_blank');
                if (!win) blocked = true;
            }

            const openLinkHtml = (res.wa_url && blocked)
                ? `<div class="mt-2"><a href="${res.wa_url}" target="_blank" class="inline-block px-3 py-1 bg-emerald-500 text-white rounded-lg font-bold">Open WhatsApp Chat</a></div>`
                : '';

            if (res.clipboard_copied) {
                showWaPdfToast(`<b>${res.filename}</b> PDF ready &amp; copied to Clipboard!<br><span class="text-emerald-300">WhatsApp chat me click karke <b>Ctrl + V</b> dabate hi PDF attach ho jayegi.</span>${openLinkHtml}`);
            } else {
                showWaPdfToast(`<b>${res.filename}</b> saved in <b>Downloads/vrishali_PDFs</b>! WhatsApp me attach karein.${openLinkHtml}`);
            }
        })
        .catch(err => alert('WhatsApp PDF error: ' + err));
}

document.addEventListener('DOMContentLoaded', () => {
    try {
        const params = new URLSearchParams(window.location.search);
        const kind = params.get('auto_wa_kind');
        const id = params.get('auto_wa_id');
        if (kind && id) {
            sendWhatsAppWithPdf(kind, id);
        }
    } catch (e) {}
});
