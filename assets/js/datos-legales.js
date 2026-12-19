/* TramitaFácil RD — datos legales (/datos-legales)
   Botones para copiar cada dato, aviso del número oficial y mensaje de WhatsApp según el idioma. */
(function () {
    'use strict';
    const TF = window.TF; if (!TF) return;
    const { $, $$, t, toast, waLink, saludo, avisoOficial } = TF;

    /** Copia al portapapeles; si el navegador no deja (página sin https, navegador viejo) usa el método clásico. */
    function copiar(texto) {
        if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(texto);
        return new Promise((ok, no) => {
            const a = document.createElement('textarea');
            a.value = texto; a.setAttribute('readonly', ''); a.style.cssText = 'position:fixed;opacity:0;top:0;left:0';
            document.body.appendChild(a); a.select();
            try { document.execCommand('copy') ? ok() : no(); } catch (e) { no(e); }
            a.remove();
        });
    }

    document.addEventListener('click', e => {
        const b = e.target.closest('[data-copiar]'); if (!b) return;
        const dato = b.dataset.copiar;
        copiar(dato).then(() => {
            const rotulo = b.querySelector('span');
            if (rotulo) { rotulo.textContent = t('lg.copiado'); clearTimeout(b._t); b._t = setTimeout(() => { rotulo.textContent = t('lg.copiar'); }, 1600); }
            toast(t('lg.toast', { dato }));
        }).catch(() => toast(dato));
    });

    function textos() {
        const o = $('lgOficial'); if (o) o.innerHTML = avisoOficial();
        const w = $('lgWa'); if (w) w.href = waLink(saludo(t('lg.wa')));
        const w2 = $('lgWa2'); if (w2) w2.href = waLink(saludo(t('lg.wa2')));
        $$('[data-copiar] span').forEach(s => { if (!s.closest('[data-copiar]')._t) s.textContent = t('lg.copiar'); });
    }
    document.addEventListener('DOMContentLoaded', () => { textos(); TF.on('lang', textos); TF.on('pais', textos); });
})();
