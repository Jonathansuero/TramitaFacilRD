/* /abogados — sitio para quien busca un abogado.
   El encabezado y el pie son los del sitio principal (core.js); aquí se pintan las listas de trámites,
   la opción «¿dónde vives?» y los enlaces de WhatsApp. core.js se encarga de los idiomas y de los textos (data-i18n). */
(function () {
    'use strict';
    const TF = window.TF;
    if (!TF) return;
    const { $, $$, esc, t, tc, servUrl, SERV, waLink, waTexto, lugar, C } = TF;

    /** En el site aparte (abogados.tramitafacilrd.com) los trámites y las demás páginas viven en el sitio principal. */
    const ENLACE_PRINCIPAL = C.abogados_host && location.hostname === C.abogados_host ? String(C.sitio || '').replace(/\/$/, '') : '';

    /** Cada tarjeta de área trae en data-servs los trámites que muestra (sin los que estén ocultos en el panel). */
    function pintarListas() {
        $$('ul[data-servs]').forEach(ul => {
            const ids = ul.dataset.servs.split(',').map(s => s.trim()).filter(id => SERV[id]);
            ul.innerHTML = ids.map(id => `<li><a data-serv="${esc(id)}" href="${esc(ENLACE_PRINCIPAL + servUrl(id))}">${esc(tc('servicios', id).title)}</a></li>`).join('');
            // En el celular cada tarjeta muestra los primeros 3; el botón despliega el resto (en pantallas grandes se ven todos).
            const tarjeta = ul.closest('.ab-area');
            let mas = tarjeta.querySelector('.ab-mas');
            if (ids.length <= 3) { if (mas) mas.remove(); return; }
            if (!mas) {
                mas = document.createElement('button');
                mas.type = 'button'; mas.className = 'ab-mas'; mas.setAttribute('aria-expanded', 'false');
                mas.addEventListener('click', () => { tarjeta.classList.toggle('is-open'); textoMas(mas, ids.length, tarjeta); });
                ul.after(mas);
            }
            textoMas(mas, ids.length, tarjeta);
        });
    }
    function textoMas(boton, n, tarjeta) {
        const abierto = tarjeta.classList.contains('is-open');
        boton.setAttribute('aria-expanded', abierto);
        boton.textContent = abierto ? t('ab.menos') : t('ab.mas', { n });
    }

    /** ¿Dónde vive la persona? «rd» (en República Dominicana) o «fuera» (en el exterior).
        Si ya eligió antes, se respeta; si no, se parte del país que el sitio detectó (los extranjeros en RD también cuentan como «rd»). */
    let donde = TF.store.get('tf_ab_donde', null);
    if (donde !== 'rd' && donde !== 'fuera') donde = ['rd', 'ext'].includes(TF.state.pais) ? 'rd' : 'fuera';

    /** Mensaje de WhatsApp: desde RD, desde el exterior con el país si lo sabemos, o desde el exterior sin país. */
    function mensajeWa(clave) {
        if (donde === 'rd') return t(`${clave}.rd`);
        return ['us', 'es', 'mundo'].includes(TF.state.pais) ? t(clave, { lugar: lugar() }) : t(`${clave}.fuera`);
    }

    function pintarWhatsApp() {
        ['navWa', 'floatWa'].forEach(id => { const a = $(id); if (a) a.dataset.wa = 'ab.wa.general'; });   // botones del encabezado y flotante
        $$('[data-wa]').forEach(a => { a.href = waLink(mensajeWa(a.dataset.wa)); });
        $$('[data-wa-display]').forEach(a => { a.textContent = waTexto(); });   // el número, como en el pie del sitio principal
    }

    /** Los textos que cambian según dónde vive (data-ab="clave" → «clave.rd» o «clave.fuera») y el selector. */
    function pintarDonde() {
        $$('[data-ab]').forEach(el => { el.textContent = t(`${el.dataset.ab}.${donde}`); });
        $$('[data-donde]').forEach(b => { const on = b.dataset.donde === donde; b.setAttribute('aria-pressed', on); b.classList.toggle('is-active', on); });
    }

    function pintar() { pintarListas(); pintarDonde(); pintarWhatsApp(); }
    pintar();
    TF.on('lang', pintar);
    TF.on('pais', pintarWhatsApp);
    $$('[data-donde]').forEach(b => b.addEventListener('click', () => {
        donde = b.dataset.donde;
        TF.store.set('tf_ab_donde', donde);
        pintarDonde(); pintarWhatsApp();
    }));
})();
