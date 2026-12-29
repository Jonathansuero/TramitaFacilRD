/* ==========================================================
   TramitaFácil RD — catálogo de guías (/guias)
   Misma estructura que el catálogo de servicios: búsqueda, filtro por tema, tres formas de verlo
   (tarjetas, cuadrícula, filas), páginas deslizables y el precio del trámite en la moneda del cliente.
   Las tarjetas vienen escritas en el HTML (Google las lee sin JavaScript); aquí solo se ordenan en páginas.
   ========================================================== */
(function () {
    'use strict';
    const TF = window.TF; if (!TF || !document.getElementById('catGrid')) return;
    const { $, $$, esc, state, SYM, money, restart } = TF;

    const POR_VISTA = { tarjetas: 6, cuadricula: 12, filas: 8 };   // guías por página según la vista (igual que en servicios)
    const VISTAS = [['tarjetas', 'fa-table-cells-large', 'Tarjetas'], ['cuadricula', 'fa-grip', 'Cuadrícula'], ['filas', 'fa-list', 'Filas']];
    const leerVista = () => { try { const v = localStorage.getItem('tf_vista'); return POR_VISTA[v] ? v : 'tarjetas'; } catch (_) { return 'tarjetas'; } };
    const norm = s => (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

    const tarjetas = $$('#catGrid .gd-item');
    const params = new URLSearchParams(location.search);
    const temas = $$('#catChips [data-cat]').map(b => b.dataset.cat);
    const ui = {
        cat: temas.includes(params.get('tema')) ? params.get('tema') : 'todos',
        q: (params.get('q') || '').slice(0, 60),
        page: 0, paginas: 0, total: 0, vista: leerVista()
    };
    const porPagina = () => POR_VISTA[ui.vista];
    const nombreTema = k => { const b = $$('#catChips [data-cat]').find(x => x.dataset.cat === k); return b ? b.textContent.replace(/^[^A-Za-zÁÉÍÓÚÜáéíóúüñÑ]+/, '').trim() : ''; };

    /** Precio del trámite en la moneda elegida, y las etiquetas de moneda del encabezado. */
    function pintarPrecios() {
        $$('#catGrid [data-dop][data-sel]').forEach(el => {
            const dop = parseFloat(el.dataset.dop);
            if (dop > 0 && state.rates[state.moneda]) el.textContent = money(dop, state.moneda);
        });
        const ml = $('catMonedaLabel'); if (ml) ml.textContent = SYM[state.moneda];
    }

    function render() {
        $$('#catChips [data-cat]').forEach(b => b.classList.toggle('is-active', b.dataset.cat === ui.cat));
        $('catVistas').innerHTML = VISTAS.map(([v, ic, n]) => `<button type="button" class="vista-btn ${ui.vista === v ? 'is-active' : ''}" data-vista="${v}" aria-pressed="${ui.vista === v}" aria-label="${esc(n)}" title="${esc(n)}"><i class="fa-solid ${ic}" aria-hidden="true"></i></button>`).join('');
        const palabras = norm(ui.q.trim()).split(/\s+/).filter(Boolean);
        const items = tarjetas.filter(a => (ui.cat === 'todos' || a.dataset.tema === ui.cat) && palabras.every(w => norm(a.dataset.buscar).includes(w)));
        ui.total = items.length;
        const pista = $('catGrid');
        if (!items.length) {
            ui.paginas = 0; ui.page = 0; pista.style.transform = '';
            pista.innerHTML = `<div class="cat-page"><div class="text-center py-10 text-sm text-slate-500">No hay guías que coincidan. <button type="button" class="text-domBlue font-bold underline" data-reset-cat>Ver todas</button> · <a class="text-emerald-700 font-bold underline" target="_blank" rel="noopener" id="catPedir" href="#">Pídenos la tuya por WhatsApp</a></div></div>`;
            enlazarWa();
            $('catPager').innerHTML = '';
            $('catCount').textContent = '0 guías';
            ajustarAlto();
            return;
        }
        const paginas = [];
        for (let i = 0; i < items.length; i += porPagina()) paginas.push(items.slice(i, i + porPagina()));
        ui.paginas = paginas.length; ui.page = Math.min(ui.page, paginas.length - 1);
        pista.replaceChildren(...paginas.map((pg, n) => {
            const d = document.createElement('div');
            d.className = 'cat-page ' + (ui.vista === 'tarjetas' ? 'grid sm:grid-cols-2 lg:grid-cols-3 gap-4' : 'v-' + ui.vista);
            d.dataset.pagina = n; d.append(...pg); return d;
        }));
        irAPagina(ui.page, { animar: false });
    }

    /** Muestra la página n deslizándola, como en el catálogo de servicios. */
    function irAPagina(n, { animar = true } = {}) {
        const total = ui.paginas; if (!total) return;
        n = Math.max(0, Math.min(total - 1, n)); ui.page = n;
        const pista = $('catGrid');
        if (!animar) { pista.style.transition = 'none'; requestAnimationFrame(() => { pista.style.transition = ''; }); }
        pista.style.transform = `translateX(-${n * 100}%)`;
        $$('#catGrid .cat-page').forEach(pg => {
            const activa = +pg.dataset.pagina === n;
            pg.inert = !activa; pg.setAttribute('aria-hidden', String(!activa));
            if (activa && animar) pg.querySelectorAll('.cat-card').forEach(c => restart(c, 'cat-card'));
        });
        $('catPager').innerHTML = total < 2 ? '' :
            `<button type="button" class="cat-arrow" data-cat-page="${n - 1}" ${n === 0 ? 'disabled' : ''} aria-label="Página anterior"><i class="fa-solid fa-chevron-left"></i></button>` +
            Array.from({ length: total }, (_, i) => `<button type="button" class="cat-num ${i === n ? 'is-active' : ''}" data-cat-page="${i}" aria-label="Página ${i + 1}" ${i === n ? 'aria-current="page"' : ''}>${i + 1}</button>`).join('') +
            `<button type="button" class="cat-arrow" data-cat-page="${n + 1}" ${n === total - 1 ? 'disabled' : ''} aria-label="Página siguiente"><i class="fa-solid fa-chevron-right"></i></button>`;
        const desde = n * porPagina() + 1, hasta = Math.min(ui.total, (n + 1) * porPagina());
        $('catCount').textContent = ui.total + (ui.total === 1 ? ' guía' : ' guías') + (ui.cat !== 'todos' ? ' en ' + nombreTema(ui.cat) : '') + (total > 1 ? ` · ${desde}–${hasta}` : '');
        ajustarAlto();
        if (animar) { const top = $('catViewport').getBoundingClientRect().top; if (top < 80) window.scrollBy({ top: top - 140, behavior: 'smooth' }); }
    }

    function ajustarAlto() {
        const pg = $$('#catGrid .cat-page')[ui.paginas ? ui.page : 0];
        $('catViewport').style.height = pg ? pg.offsetHeight + 'px' : '';
    }

    function guardarFiltros() {
        const p = new URLSearchParams();
        if (ui.cat !== 'todos') p.set('tema', ui.cat);
        if (ui.q.trim()) p.set('q', ui.q.trim());
        history.replaceState(null, '', location.pathname + (p.toString() ? '?' + p : ''));
    }
    const filtrar = () => { ui.page = 0; render(); guardarFiltros(); };

    function enlazarWa() {
        const a = $('catPedir'); if (!a) return;
        try { a.href = 'https://api.whatsapp.com/send?phone=' + TF_DATA.config.whatsapp + '&text=' + encodeURIComponent('Hola, me gustaría una guía sobre: ' + ui.q.trim()); } catch (_) { /* sin número */ }
    }

    $('catChips').addEventListener('click', e => { const b = e.target.closest('[data-cat]'); if (b) { ui.cat = b.dataset.cat; filtrar(); } });
    $('catVistas').addEventListener('click', e => {
        const b = e.target.closest('[data-vista]'); if (!b || b.dataset.vista === ui.vista) return;
        ui.vista = b.dataset.vista; ui.page = 0;
        try { localStorage.setItem('tf_vista', ui.vista); } catch (_) { /* sin almacenamiento */ }
        render();
    });
    $('catSearch').addEventListener('input', e => { ui.q = e.target.value; filtrar(); });
    $('catPager').addEventListener('click', e => { const b = e.target.closest('[data-cat-page]'); if (b && !b.disabled) irAPagina(+b.dataset.catPage); });
    $('catPager').addEventListener('keydown', e => {
        if (e.key === 'ArrowRight') { e.preventDefault(); irAPagina(ui.page + 1); $('catPager').querySelector('.is-active')?.focus(); }
        if (e.key === 'ArrowLeft') { e.preventDefault(); irAPagina(ui.page - 1); $('catPager').querySelector('.is-active')?.focus(); }
    });
    let x0 = null, y0 = null;   // deslizar con el dedo
    $('catViewport').addEventListener('touchstart', e => { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; }, { passive: true });
    $('catViewport').addEventListener('touchend', e => {
        if (x0 === null) return;
        const dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0; x0 = null;
        if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) irAPagina(ui.page + (dx < 0 ? 1 : -1));
    }, { passive: true });
    window.addEventListener('resize', ajustarAlto);
    if ('ResizeObserver' in window) new ResizeObserver(ajustarAlto).observe($('catViewport'));
    document.fonts?.ready.then(ajustarAlto);
    document.addEventListener('click', e => {
        if (!e.target.closest('[data-reset-cat]')) return;
        ui.cat = 'todos'; ui.q = ''; ui.page = 0; $('catSearch').value = ''; render(); guardarFiltros();
    });

    const wa = $('gdWa');   // «Pedir una guía por WhatsApp»
    if (wa) { try { wa.href = 'https://api.whatsapp.com/send?phone=' + TF_DATA.config.whatsapp + '&text=' + encodeURIComponent('Hola, me gustaría una guía sobre: '); } catch (_) { /* sin número */ } }
    $('catSearch').value = ui.q;
    render(); pintarPrecios();
    ['moneda', 'pais'].forEach(ev => TF.on(ev, pintarPrecios));
    document.addEventListener('DOMContentLoaded', pintarPrecios);
})();
