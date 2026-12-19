/* ==========================================================
   TramitaFácil RD — catálogo de servicios (compartido)
   Búsqueda, filtros por área y ubicación, y páginas de 6 servicios.
   Lo usan la página de Servicios y el bloque «Otros servicios» de cada ficha.
   TF.catalogo({ url, excluir }) → { refrescar }
     url     : true guarda los filtros en la dirección (solo en /servicios)
     excluir : función que devuelve el trámite que NO debe aparecer (la ficha abierta)
   ========================================================== */
(function () {
    'use strict';
    const TF = window.TF; if (!TF) return;
    const { D, PAISES, SERV, SYM, state, $, $$, esc, t, tc, money, waLink, saludo, restart, normal } = TF;

    const POR_VISTA = { tarjetas: 6, cuadricula: 12, filas: 8 };   // servicios por página según la vista
    const VISTAS = [['tarjetas', 'fa-table-cells-large'], ['cuadricula', 'fa-grip'], ['filas', 'fa-list']];
    const leerVista = () => { try { const v = localStorage.getItem('tf_vista'); return POR_VISTA[v] ? v : 'tarjetas'; } catch (_) { return 'tarjetas'; } };
    const servUrl = TF.servUrl;
    const flagsOf = k => SERV[k].paises.map(p => PAISES[p].bandera).join(' ');

    TF.catalogo = function ({ url = false, excluir = null } = {}) {
        if (!$('catGrid')) return null;             // la página no lleva catálogo
        const params = new URLSearchParams(location.search);
        const ui = {
            cat: (url && (params.get('cat') || '').split(',').every(k => D.categorias[k])) ? params.get('cat') : 'todos',   // una o varias categorías, separadas por coma
            catPais: (url && params.get('pais') === 'mio') ? 'mio' : 'todos',
            catQuery: url ? (params.get('q') || '').slice(0, 60) : '',
            catPage: 0, catPaginas: 0, catTotal: 0,
            vista: $('catVistas') ? leerVista() : 'tarjetas'   // la vista elegida se recuerda en este navegador
        };
        const porPagina = () => POR_VISTA[ui.vista];

        function tarjeta(k, i) {
            const s = SERV[k], tr = tc('servicios', k), cat = tc('categorias', s.category);
            return `<article class="cat-card" style="animation-delay:${i * 40}ms">
                <div class="cat-top flex items-start justify-between gap-2 mb-2">
                    <span class="text-[10px] font-bold uppercase tracking-wider text-slate-400"><i class="fa-solid ${D.categorias[s.category].icono} mr-1 text-domBlue"></i>${esc(cat.label)}</span>
                    <span class="cat-flags" title="${esc(t('serv.ideal'))}">${flagsOf(k)}</span></div>
                <h3><a href="${servUrl(k)}" class="hover:text-domBlue">${esc(tr.title)}</a></h3><p>${esc(tr.desc)}</p>
                ${TF.tiempo(k) ? `<div class="tiempo-chip"><i class="fa-regular fa-clock" aria-hidden="true"></i>${esc(TF.tiempo(k).txt)}</div>` : ''}
                ${s.inst.length ? `<div class="cat-insts flex flex-wrap gap-1 mt-3">${s.inst.map(id => `<a href="/instituciones#${id}" class="inst-tag">${esc(D.instituciones[id].sigla)}</a>`).join('')}</div>` : ''}
                <div class="cat-bottom flex items-end justify-between gap-2 mt-4">
                    ${TF.porWa(s) ? `<div class="cat-precio cat-precio-wa"><strong>${esc(t('precio.wa'))}</strong></div>
                    <div class="flex gap-1.5"><a class="cat-btn cat-btn-ghost" href="${servUrl(k)}">${esc(t('cat.ver'))}</a><a class="cat-btn cat-btn-primary" href="${TF.waConsulta(k)}" target="_blank" rel="noopener"><i class="fa-brands fa-whatsapp" aria-hidden="true"></i> ${esc(t('cat.wa'))}</a></div>`
                    : `<div class="cat-precio">${esc(t('precio.desde'))}<strong>${money(TF.precio(s).final)}</strong></div>
                    <div class="flex gap-1.5"><a class="cat-btn cat-btn-ghost" href="${servUrl(k)}">${esc(t('cat.ver'))}</a><a class="cat-btn cat-btn-primary" href="/#cotizar=${encodeURIComponent(k)}">${esc(t('cat.cotizar'))}</a></div>`}
                </div></article>`;
        }

        function renderCatalogo() {
            $('catChips').innerHTML = `<button class="chip ${ui.cat === 'todos' ? 'is-active' : ''}" data-cat="todos">${esc(t('cat.todos'))}</button>` +
                Object.keys(D.categorias).map(k => `<button class="chip ${ui.cat === k ? 'is-active' : ''}" data-cat="${k}">${D.categorias[k].emoji} ${esc(tc('categorias', k).label)}</button>`).join('');
            const P = tc('paises', state.pais);
            $('catPaisFilter').innerHTML = `<button class="chip ${ui.catPais === 'mio' ? 'is-active' : ''}" data-cpais="mio">${P.bandera} ${esc(t('cat.para', { lugar: P.corto }))}</button><button class="chip ${ui.catPais === 'todos' ? 'is-active' : ''}" data-cpais="todos">🌐 ${esc(t('cat.todos'))}</button>`;
            if ($('catVistas')) $('catVistas').innerHTML = VISTAS.map(([v, ic]) => `<button type="button" class="vista-btn ${ui.vista === v ? 'is-active' : ''}" data-vista="${v}" aria-pressed="${ui.vista === v}" aria-label="${esc(t('cat.vista.' + v))}" title="${esc(t('cat.vista.' + v))}"><i class="fa-solid ${ic}" aria-hidden="true"></i></button>`).join('');
            const ml = $('catMonedaLabel'); if (ml) ml.textContent = SYM[state.moneda];
            const palabras = normal(ui.catQuery.trim()).split(/\s+/).filter(Boolean), fuera = excluir ? excluir() : null;
            const items = Object.keys(SERV).filter(k => {
                const s = SERV[k], tr = tc('servicios', k);
                return k !== fuera && (ui.cat === 'todos' || ui.cat.split(',').includes(s.category)) && (ui.catPais === 'todos' || s.paises.includes(state.pais)) &&
                    (!palabras.length || (txt => palabras.every(w => txt.includes(w)))(normal(tr.title + ' ' + tr.desc + ' ' + s.title + ' ' + s.inst.map(i => D.instituciones[i].sigla).join(' '))));
            });
            ui.catTotal = items.length;
            if (!items.length) {
                ui.catPaginas = 0; ui.catPage = 0;
                $('catGrid').style.transform = '';
                $('catGrid').innerHTML = `<div class="cat-page"><div class="text-center py-10 text-sm text-slate-500">${esc(t('cat.vacio'))} <button class="text-domBlue font-bold underline" data-reset-cat>${esc(t('cat.vertodos'))}</button> · <a class="text-emerald-700 font-bold underline" target="_blank" rel="noopener" href="${waLink(saludo(t('wa.buscar', { q: ui.catQuery })))}">${esc(t('cat.preguntar'))}</a>${ui.catQuery.trim() ? ` · <a class="text-domBlue font-bold underline" href="/directorio?q=${encodeURIComponent(ui.catQuery.trim())}">${esc(t('cat.directorio'))}</a>` : ''}</div></div>`;
                $('catPager').innerHTML = '';
                $('catCount').textContent = t('cat.count', { n: 0 });
                ajustarAlto();
                return;
            }
            const paginas = [];
            for (let i = 0; i < items.length; i += porPagina()) paginas.push(items.slice(i, i + porPagina()));
            ui.catPaginas = paginas.length;
            ui.catPage = Math.min(ui.catPage, paginas.length - 1);
            $('catGrid').innerHTML = paginas.map((pg, n) => `<div class="cat-page ${ui.vista === 'tarjetas' ? 'grid sm:grid-cols-2 lg:grid-cols-3 gap-4' : 'v-' + ui.vista}" data-pagina="${n}">${pg.map(tarjeta).join('')}</div>`).join('');
            irAPagina(ui.catPage, { animar: false });
        }

        /** Muestra la página n del catálogo deslizándola desde la derecha (o izquierda). */
        function irAPagina(n, { animar = true } = {}) {
            const total = ui.catPaginas; if (!total) return;
            n = Math.max(0, Math.min(total - 1, n));
            ui.catPage = n;
            const track = $('catGrid');
            if (!animar) { track.style.transition = 'none'; requestAnimationFrame(() => { track.style.transition = ''; }); }
            track.style.transform = `translateX(-${n * 100}%)`;
            $$('#catGrid .cat-page').forEach(pg => {
                const activa = +pg.dataset.pagina === n;
                pg.inert = !activa; pg.setAttribute('aria-hidden', String(!activa));
                if (activa && animar) pg.querySelectorAll('.cat-card').forEach(c => restart(c, 'cat-card'));
            });
            // números debajo: ‹ 1 2 3 … ›
            $('catPager').innerHTML = total < 2 ? '' :
                `<button type="button" class="cat-arrow" data-cat-page="${n - 1}" ${n === 0 ? 'disabled' : ''} aria-label="${esc(t('cat.anterior'))}"><i class="fa-solid fa-chevron-left"></i></button>` +
                Array.from({ length: total }, (_, i) => `<button type="button" class="cat-num ${i === n ? 'is-active' : ''}" data-cat-page="${i}" aria-label="${esc(t('cat.pagina', { n: i + 1 }))}" ${i === n ? 'aria-current="page"' : ''}>${i + 1}</button>`).join('') +
                `<button type="button" class="cat-arrow" data-cat-page="${n + 1}" ${n === total - 1 ? 'disabled' : ''} aria-label="${esc(t('cat.siguiente'))}"><i class="fa-solid fa-chevron-right"></i></button>`;
            const desde = n * porPagina() + 1, hasta = Math.min(ui.catTotal, (n + 1) * porPagina());
            $('catCount').textContent = t(ui.catTotal === 1 ? 'cat.count1' : 'cat.count', { n: ui.catTotal }) + (total > 1 ? ` · ${desde}–${hasta}` : '');
            ajustarAlto();
            if (animar) {   // si el inicio del catálogo quedó arriba de la pantalla, lo trae a la vista
                const top = $('catViewport').getBoundingClientRect().top;
                if (top < 80) window.scrollBy({ top: top - 140, behavior: 'smooth' });
            }
        }

        /** La ventana del catálogo toma la altura de la página visible. */
        function ajustarAlto() {
            const pg = $$('#catGrid .cat-page')[ui.catPaginas ? ui.catPage : 0];
            $('catViewport').style.height = pg ? pg.offsetHeight + 'px' : '';
        }

        /** Deja los filtros en la dirección para poder compartir o volver al mismo listado. */
        function guardarFiltros() {
            if (!url) return;
            const p = new URLSearchParams();
            if (ui.cat !== 'todos') p.set('cat', ui.cat);
            if (ui.catPais === 'mio') p.set('pais', 'mio');
            if (ui.catQuery.trim()) p.set('q', ui.catQuery.trim());
            history.replaceState(null, '', location.pathname + (p.toString() ? '?' + p : ''));
        }

        const filtrar = () => { ui.catPage = 0; renderCatalogo(); guardarFiltros(); };
        $('catChips').addEventListener('click', e => { const b = e.target.closest('[data-cat]'); if (b) { ui.cat = b.dataset.cat; filtrar(); } });
        if ($('catVistas')) $('catVistas').addEventListener('click', e => {
            const b = e.target.closest('[data-vista]'); if (!b || b.dataset.vista === ui.vista) return;
            ui.vista = b.dataset.vista; ui.catPage = 0;
            try { localStorage.setItem('tf_vista', ui.vista); } catch (_) { /* sin almacenamiento */ }
            renderCatalogo();
        });
        $('catPaisFilter').addEventListener('click', e => { const b = e.target.closest('[data-cpais]'); if (b) { ui.catPais = b.dataset.cpais; filtrar(); } });
        $('catSearch').addEventListener('input', e => { ui.catQuery = e.target.value; filtrar(); });
        $('catPager').addEventListener('click', e => { const b = e.target.closest('[data-cat-page]'); if (b && !b.disabled) irAPagina(+b.dataset.catPage); });
        $('catPager').addEventListener('keydown', e => {
            if (e.key === 'ArrowRight') { e.preventDefault(); irAPagina(ui.catPage + 1); $('catPager').querySelector('.is-active')?.focus(); }
            if (e.key === 'ArrowLeft') { e.preventDefault(); irAPagina(ui.catPage - 1); $('catPager').querySelector('.is-active')?.focus(); }
        });
        // deslizar con el dedo
        let x0 = null, y0 = null;
        $('catViewport').addEventListener('touchstart', e => { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; }, { passive: true });
        $('catViewport').addEventListener('touchend', e => {
            if (x0 === null) return;
            const dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0; x0 = null;
            if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) irAPagina(ui.catPage + (dx < 0 ? 1 : -1));
        }, { passive: true });
        window.addEventListener('resize', ajustarAlto);
        if ('ResizeObserver' in window) new ResizeObserver(ajustarAlto).observe($('catViewport'));
        document.fonts?.ready.then(ajustarAlto);
        document.addEventListener('click', e => {
            if (!e.target.closest('[data-reset-cat]')) return;
            ui.cat = 'todos'; ui.catPais = 'todos'; ui.catQuery = ''; ui.catPage = 0;
            $('catSearch').value = ''; renderCatalogo(); guardarFiltros();
        });

        $('catSearch').value = ui.catQuery;
        renderCatalogo();
        TF.on('lang', renderCatalogo);
        TF.on('pais', renderCatalogo);
        TF.on('moneda', renderCatalogo);

        return { refrescar: () => { ui.catPage = 0; renderCatalogo(); } };
    };
})();
