/* TramitaFácil RD — ficha de un trámite del Estado (/directorio/<trámite>)
   El contenido ya viene escrito en el HTML (lo leen Google y los asistentes de IA). Aquí solo se ajusta el mensaje de WhatsApp
   al país y al idioma del visitante y se escribe la fecha de la fuente en su idioma. */
(function () {
    'use strict';
    const TF = window.TF; if (!TF) return;
    const { $, $$, t, waLink, saludo } = TF;

    function whatsapp() {
        $$('[data-wa]').forEach(a => {
            const p = { tramite: a.dataset.n, inst: a.dataset.i, hon: a.dataset.hon };
            a.href = waLink(saludo(a.dataset.hon ? t('dir.wa.fijo', p) : t('dir.wa', p)));
        });
    }

    function fuente() {
        const f = $('dtFuente'); if (!f || !f.dataset.fecha) return;
        const d = new Date(f.dataset.fecha + 'T12:00:00');
        const lang = TF.state.lang === 'es' ? 'es-DO' : TF.state.lang;
        f.textContent = t('dir.fuente', { fecha: isNaN(d) ? f.dataset.fecha : d.toLocaleDateString(lang, { day: 'numeric', month: 'long', year: 'numeric' }) });
    }

    function todo() { whatsapp(); fuente(); }
    document.addEventListener('DOMContentLoaded', () => { todo(); TF.on('lang', todo); TF.on('pais', whatsapp); });
})();
