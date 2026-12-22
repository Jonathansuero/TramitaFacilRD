/* /abogados — sitio exclusivo para quien busca un abogado.
   Esta página trae su propio encabezado y pie; core.js se encarga de los idiomas y de los textos (data-i18n). */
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
        $$('[data-wa]').forEach(a => { a.href = waLink(mensajeWa(a.dataset.wa)); });
        $$('[data-wa-display]').forEach(a => { a.textContent = waTexto(); });   // el número, como en el pie del sitio principal
    }

    /** Los textos que cambian según dónde vive (data-ab="clave" → «clave.rd» o «clave.fuera») y el selector. */
    function pintarDonde() {
        $$('[data-ab]').forEach(el => { el.textContent = t(`${el.dataset.ab}.${donde}`); });
        $$('[data-donde]').forEach(b => b.setAttribute('aria-pressed', b.dataset.donde === donde));
    }

    // Los enlaces al sitio principal (pie y «Ir al sitio principal»), por si el servidor no los dejó ya completos
    if (ENLACE_PRINCIPAL) $$('a[data-main]').forEach(a => { const h = a.getAttribute('href'); if (h && h.startsWith('/')) a.href = ENLACE_PRINCIPAL + h; });

    function pintar() { pintarListas(); pintarDonde(); pintarWhatsApp(); }
    pintar();
    TF.on('lang', pintar);
    TF.on('pais', pintarWhatsApp);
    $$('[data-donde]').forEach(b => b.addEventListener('click', () => {
        donde = b.dataset.donde;
        TF.store.set('tf_ab_donde', donde);
        pintarDonde(); pintarWhatsApp();
    }));

    // Menú del celular
    const btn = $('abMenuBtn'), menu = $('abMenu');
    if (btn && menu) {
        const poner = abierto => {
            menu.classList.toggle('is-open', abierto);
            btn.setAttribute('aria-expanded', abierto);
            btn.innerHTML = `<i class="fa-solid ${abierto ? 'fa-xmark' : 'fa-bars'}" aria-hidden="true"></i>`;
        };
        btn.addEventListener('click', () => poner(!menu.classList.contains('is-open')));
        menu.addEventListener('click', e => { if (e.target.closest('a')) poner(false); });
    }

    const anio = $('abAnio');
    if (anio) anio.textContent = new Date().getFullYear();
})();
