/* TramitaFácil RD — directorio de trámites del Estado (/directorio)
   La lista ya viene escrita en el HTML (la leen Google y los asistentes de IA). Aquí solo se añaden el buscador,
   los filtros y el botón de WhatsApp de cada trámite. */
(function () {
    'use strict';
    const TF = window.TF; if (!TF) return;
    const { $, $$, esc, t, waLink, saludo, normal } = TF;

    const ui = { q: '', sector: '', canal: '', gratis: false, hacemos: false };
    let items = [], secciones = [], timer = null;

    const CANALES = ['w', 't', 'p'];
    const etiquetaCanal = c => t(c === 'w' ? 'dir.c.w' : c === 't' ? 'dir.c.t' : 'dir.c.p');

    function iniciar() {
        const lista = $('dirLista'); if (!lista) return;
        secciones = $$('.dir-sec', lista).map(el => ({ el, nombre: el.dataset.n, total: +el.querySelector('.dir-sec-c').dataset.total, cuenta: el.querySelector('.dir-sec-c') }));
        secciones.forEach(sec => {
            $$('.dir-it', sec.el).forEach(el => {
                const nombre = el.querySelector('.dir-n').textContent, inst = el.querySelector('.dir-i').textContent;
                el.querySelector('.dir-acc').insertAdjacentHTML('afterbegin', '<a class="dir-wa" target="_blank" rel="noopener"><i class="fa-brands fa-whatsapp" aria-hidden="true"></i> <span></span></a>');
                items.push({ el, sec, nombre, inst, q: normal(nombre + ' ' + inst), c: el.dataset.c, g: el.dataset.g === '1', h: el.dataset.h === '1', hon: el.dataset.hon || '', wa: el.querySelector('.dir-wa') });
            });
        });
        $('dLinea').textContent = items.filter(i => i.c.includes('w')).length;
        $('dGratis').textContent = items.filter(i => i.g).length;
        $('dTot').textContent = items.length;

        const params = new URLSearchParams(location.search);
        ui.q = (params.get('q') || '').slice(0, 80);
        $('dSearch').value = ui.q;

        $('dSearch').addEventListener('input', e => { ui.q = e.target.value; clearTimeout(timer); timer = setTimeout(filtrar, 120); });
        $('dSector').addEventListener('change', e => { ui.sector = e.target.value; filtrar(); });
        $('dChips').addEventListener('click', e => {
            const b = e.target.closest('[data-f]'); if (!b) return;
            const f = b.dataset.f;
            if (f === 'gratis') ui.gratis = !ui.gratis;
            else if (f === 'hacemos') ui.hacemos = !ui.hacemos;
            else ui.canal = f === 'todos' ? '' : f;
            if (f === 'todos') ui.gratis = ui.hacemos = false;
            pintarControles(); filtrar();
        });

        textos();
        TF.on('lang', textos); TF.on('pais', refrescarWa);
        filtrar();
    }

    /** Todo lo que depende del idioma o del país del visitante. */
    function textos() {
        pintarControles(); refrescarWa(); contar(visibles);
        const f = $('dFuente');
        if (f && f.dataset.fecha) {
            const d = new Date(f.dataset.fecha + 'T12:00:00');
            const lang = TF.state.lang === 'es' ? 'es-DO' : TF.state.lang;
            f.textContent = t('dir.fuente', { fecha: isNaN(d) ? f.dataset.fecha : d.toLocaleDateString(lang, { day: 'numeric', month: 'long', year: 'numeric' }) });
        }
        $('dCtaWa').href = waLink(saludo(t('dir.wa.general')));
    }

    function pintarControles() {
        const sel = $('dSector'), actual = ui.sector;
        sel.innerHTML = `<option value="">${esc(t('dir.sector.todos'))}</option>` +
            secciones.map(s => `<option value="${esc(s.nombre)}">${esc(s.nombre)} (${s.total})</option>`).join('');
        sel.value = actual;
        const chip = (f, txt, on) => `<button type="button" class="chip ${on ? 'is-active' : ''}" data-f="${f}" aria-pressed="${on}">${esc(txt)}</button>`;
        $('dChips').innerHTML = chip('todos', t('dir.f.todos'), !ui.canal && !ui.gratis && !ui.hacemos) +
            CANALES.map(c => chip(c, etiquetaCanal(c), ui.canal === c)).join('') + chip('gratis', t('dir.f.gratis'), ui.gratis) +
            chip('hacemos', t('dir.f.hacemos'), ui.hacemos);
    }

    function refrescarWa() {
        items.forEach(i => {
            i.wa.href = waLink(saludo(i.hon ? t('dir.wa.fijo', { tramite: i.nombre, inst: i.inst, hon: i.hon }) : t('dir.wa', { tramite: i.nombre, inst: i.inst })));
            i.wa.lastElementChild.textContent = i.hon ? t('dir.pedir') : t('dir.consultar');
        });
    }

    let visibles = 0;
    function contar(n) {
        $('dCount').textContent = t('dir.count', { n, total: items.length });
    }

    function filtrar() {
        const tokens = normal(ui.q.trim()).split(/\s+/).filter(Boolean);
        const filtrando = !!(tokens.length || ui.canal || ui.gratis || ui.hacemos || ui.sector);
        const porSector = new Map(secciones.map(s => [s, 0]));
        visibles = 0;
        items.forEach(i => {
            const ok = (!ui.sector || i.sec.nombre === ui.sector) && (!ui.canal || i.c.includes(ui.canal)) && (!ui.gratis || i.g) && (!ui.hacemos || i.h) &&
                tokens.every(tk => i.q.includes(tk));
            i.el.hidden = !ok;
            if (ok) { visibles++; porSector.set(i.sec, porSector.get(i.sec) + 1); }
        });
        secciones.forEach(s => {
            const n = porSector.get(s);
            s.el.hidden = n === 0;
            s.cuenta.textContent = n;
            s.el.open = filtrando && n > 0;
        });
        contar(visibles);
        const vacio = visibles === 0;
        $('dVacio').classList.toggle('hidden', !vacio);
        if (vacio) $('dVacioWa').href = waLink(saludo(t('dir.wa.general') + (ui.q.trim() ? ` «${ui.q.trim()}»` : '')));
    }

    document.addEventListener('DOMContentLoaded', iniciar);
})();
