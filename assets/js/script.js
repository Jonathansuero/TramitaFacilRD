/* ==========================================================
   TramitaFácil RD — portada (/)
   Usa window.TF (core.js). Se redibuja al cambiar idioma, país o moneda.
   Enlaces que llegan desde otras páginas:
     /#cotizar=<servicio>  #requisitos=<servicio>  #solicitar=<servicio>  #pais=<rd|us|es|ext|mundo>
   ========================================================== */
(function () {
    'use strict';
    const TF = window.TF; if (!TF) return;
    const { D, C, PAISES, SERV, SYM, state, $, $$, esc, t, tc, money, waLink, saludo, toast, restart, normal, goTo, flagOf, countryName } = TF;

    const ui = { quizKey: null, checklistKey: null };
    const servUrl = TF.servUrl;

    // ============================================================
    // PAÍS Y PRESENCIA
    // ============================================================
    function renderPais(animate = true) {
        const p = state.pais, P = tc('paises', p);
        $('heroFlag').textContent = P.bandera;
        $('heroEyebrow').textContent = P.eyebrow;
        $('heroPitch').textContent = P.pitch;
        $('heroPaises').innerHTML = Object.keys(PAISES).map(k => `<button class="hero-chip ${k === p ? 'is-active' : ''}" data-pais="${k}">${PAISES[k].bandera} ${esc(tc('paises', k).corto)}</button>`).join('');
        $('paisTabs').innerHTML = Object.keys(PAISES).map(k => { const Q = tc('paises', k); return `<button role="tab" class="pais-tab ${k === p ? 'is-active' : ''}" data-pais="${k}" aria-selected="${k === p}"><span class="flag">${Q.bandera}</span><span class="nm">${esc(Q.nombre)}</span><span class="sub">${esc(Q.ciudad)}</span></button>`; }).join('');
        renderHeroQuick();
        renderMapa();
        renderPanel(animate);
        $('fPais').innerHTML = Object.keys(PAISES).map(k => `<option value="${k}">${PAISES[k].bandera} ${esc(tc('paises', k).nombre)}</option>`).join('');
        $('fPais').value = p;
        $('foreignCard').classList.toggle('hidden', p !== 'ext');
        if (p === 'ext') { $('foreignText').textContent = PAISES.ext.pitch_en || ''; $('foreignWa').href = waLink(t('wa.saludo.ext')); }
        $('asesoriaWa').href = waLink(saludo(t('wa.asesoria')));
        tickClocks();
    }

    function renderHeroQuick() {
        const P = tc('paises', state.pais);
        $('heroQuickBadge').textContent = `${P.bandera} ${P.corto}`;
        $('heroQuick').innerHTML = PAISES[state.pais].destacados.map(k => {
            const s = tc('servicios', k), cat = D.categorias[SERV[k].category];
            return `<a class="quick-btn group" href="${servUrl(k)}">
                <span class="flex items-center gap-3"><span class="ico"><i class="fa-solid ${cat.icono}"></i></span>
                <span><span class="block font-bold text-xs text-slate-800">${esc(s.title)}</span><span class="block text-[10px] text-slate-500">${esc(t('precio.desde'))} ${money(TF.precio(SERV[k]).final)}</span></span></span>
                <i class="fa-solid fa-chevron-right text-slate-400 text-xs"></i></a>`;
        }).join('');
        $('verTodos').textContent = t('quick.todos', { n: Object.keys(SERV).length });
    }

    function renderMapa() {
        const p = state.pais;
        // solo se ven el lugar elegido y Santo Domingo (la casa): el resto sería ruido sobre un mapa real
        $$('#mapa .nodo').forEach(n => {
            const activo = n.dataset.pais === p || (p === 'ext' && n.dataset.pais === 'rd');
            n.classList.toggle('is-active', activo);
            n.classList.toggle('nodo-oculto', !activo && n.dataset.pais !== 'rd');
        });
        $$('#mapa .ruta').forEach(r => r.classList.remove('is-active'));
        const ruta = { us: 'ruta-us', es: 'ruta-es', mundo: 'ruta-mundo', ext: 'ruta-ext' }[p];
        if (ruta) $(ruta).classList.add('is-active');
        $('anilloExt').classList.toggle('is-on', p === 'ext');
        if (window.TF_MAPA_UI) window.TF_MAPA_UI.mostrar(p);
    }

    function renderPanel(animate) {
        const p = state.pais, P = tc('paises', p);
        const detalle = state.detalle && state.detalle !== 'DO' ? `<span class="inline-flex items-center gap-1 text-xs font-bold bg-white border border-slate-200 rounded-full px-2.5 py-1 mt-3">${flagOf(state.detalle)} ${esc(countryName(state.detalle))}</span>` : '';
        const enMsg = p === 'ext' && PAISES.ext.pitch_en && state.lang !== 'en' ? `<p class="text-xs text-slate-500 italic mt-2" lang="en">${esc(PAISES.ext.pitch_en)}</p>` : '';
        const panel = $('paisPanel');
        panel.innerHTML = `
            <div class="flex items-center gap-3"><span class="text-4xl">${P.bandera}</span>
                <div><p class="text-[10px] font-bold uppercase tracking-wider text-domRed">${esc(P.eyebrow)}</p><h3 class="text-xl font-extrabold text-slate-900">${esc(P.titulo)}</h3></div></div>
            ${detalle}
            <p class="text-sm text-slate-600 mt-4">${esc(P.pitch)}</p>${enMsg}
            <ul class="space-y-2.5 mt-5">${P.beneficios.map(b => `<li class="beneficio"><i class="fa-solid fa-circle-check"></i><span>${esc(b)}</span></li>`).join('')}</ul>
            <p class="text-[10px] font-bold uppercase tracking-wider text-slate-400 mt-6 mb-2">${esc(t('pres.mas', { lugar: P.corto }))}</p>
            <div class="flex flex-wrap gap-2">${PAISES[p].destacados.map(k => `<a class="mini-serv" href="${servUrl(k)}"><i class="fa-solid ${D.categorias[SERV[k].category].icono}"></i>${esc(shortTitle(tc('servicios', k).title))}</a>`).join('')}</div>
            <div class="mt-auto pt-6 grid sm:grid-cols-2 gap-2">
                ${p === 'mundo' || p === 'us' || p === 'es'
                    ? `<a href="/diaspora" class="bg-domBlue hover:bg-domBlueHover text-white text-xs font-bold py-3 rounded-xl text-center">${esc(t('pres.guia'))} →</a>`
                    : `<button class="bg-domBlue hover:bg-domBlueHover text-white text-xs font-bold py-3 rounded-xl" data-ver-catalogo>${esc(t('pres.ver', { lugar: P.corto }))} →</button>`}
                <a class="bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold py-3 rounded-xl text-center" target="_blank" rel="noopener" href="${waLink(saludo())}"><i class="fa-brands fa-whatsapp mr-1"></i>${esc(t('pres.escribir'))}</a>
            </div>`;
        if (animate) restart(panel, 'panel-anim');
    }
    const shortTitle = s => s.replace(/\s*\(.*?\)\s*/g, ' ').replace(/\s+\/.*$/, '').trim();

    // relojes: RD, EE.UU., España y el país exacto si eligió otro
    function relojes() {
        // p = vista del mapa a la que lleva cada reloj al hacer clic
        const list = [{ tz: TF.RD_TZ, c: 'Santo Domingo', p: 'rd' }, { tz: 'America/New_York', c: 'NY · Miami', p: 'us' }, { tz: 'Europe/Madrid', c: 'Madrid', p: 'es' }];
        const row = state.detalle && D.paises_mundo.find(r => r[0] === state.detalle);
        if (row && !list.some(l => l.tz === row[1])) list[2] = { tz: row[1], c: countryName(row[0]), p: state.pais };
        else if (state.pais === 'mundo' && !row) list[2] = { tz: PAISES.mundo.tz, c: 'Toronto', p: 'mundo' };
        return list;
    }
    function tickClocks() {
        const active = (state.detalle && D.paises_mundo.find(r => r[0] === state.detalle)?.[1]) || PAISES[state.pais].tz;
        $('relojes').innerHTML = relojes().map(r => {
            const off = TF.offsetMin(r.tz), h = off / 60;
            const diff = off === 0 ? t('reloj.igual') : t('reloj.diff', { h: `${h > 0 ? '+' : ''}${Number.isInteger(h) ? h : h.toFixed(1)}` });
            return `<div class="reloj ${r.tz === active ? 'is-active' : ''}" role="button" tabindex="0" data-pais="${r.p}" aria-label="${esc(t('reloj.ver', { lugar: r.c }))}"><div class="c">${esc(r.c)}</div><div class="t">${TF.fmtHora(r.tz)}</div><div class="d">${diff}</div></div>`;
        }).join('');
        $('rdHora2').textContent = TF.fmtHora(TF.RD_TZ);
        $('tuHora').textContent = new Intl.DateTimeFormat(state.lang === 'en' ? 'en-US' : state.lang === 'fr' ? 'fr-FR' : 'es-DO', { hour: '2-digit', minute: '2-digit' }).format(new Date());
    }

    // El mapa (165 KB de países) no hace falta para pintar la portada: se carga al acercarse a la sección o cuando el navegador está libre
    function cargarMapa() {
        if (cargarMapa.hecho) return; cargarMapa.hecho = true;
        const add = src => new Promise(ok => { const s = document.createElement('script'); s.src = src; s.onload = s.onerror = ok; document.body.appendChild(s); });
        add('/assets/js/mapa-data.js?v=92dbae5f').then(() => add('/assets/js/mapa.js?v=3a9c8bd3')).then(() => { if (window.TF_MAPA_UI) window.TF_MAPA_UI.mostrar(state.pais); });
    }
    function initMapaDiferido() {
        const zona = $('presencia');
        if (!zona || !('IntersectionObserver' in window)) return cargarMapa();
        new IntersectionObserver((es, io) => { if (es.some(e => e.isIntersecting)) { io.disconnect(); cargarMapa(); } }, { rootMargin: '200px 0px' }).observe(zona);
        /* sin precarga en idle: el mapa solo se descarga al acercarse a la sección */
    }

    function initPresencia() {
        const pick = e => { const b = e.target.closest('[data-pais]'); if (b) TF.setPais(b.dataset.pais, { toast: true }); return b; };
        $('heroPaises').addEventListener('click', e => { if (pick(e)) goTo('presencia'); });
        $('paisTabs').addEventListener('click', pick);
        $$('#mapa .nodo').forEach(n => {
            const go = () => TF.setPais(n.dataset.pais, { toast: true });
            n.addEventListener('click', go);
            n.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
        });
        // al tocar un reloj, el mapa se mueve a esa zona
        const irZona = e => { const r = e.target.closest('.reloj[data-pais]'); if (r) TF.setPais(r.dataset.pais, { toast: true }); };
        $('relojes').addEventListener('click', irZona);
        $('relojes').addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); irZona(e); } });
        setInterval(tickClocks, 15000);
    }

    // ============================================================
    // DOMINICANOS EN CUALQUIER PAÍS
    // ============================================================
    function renderMundo() {
        const rows = D.paises_mundo.filter(r => r[0] !== 'DO');
        $('mundoList').innerHTML = rows.map(r => `<option value="${esc(countryName(r[0]))}"></option>`).join('');
        const chip = r => `<a class="flag-chip" href="/diaspora?c=${r[0]}" tabindex="-1">${flagOf(r[0])} ${esc(countryName(r[0]))}</a>`;
        const half = Math.ceil(rows.length / 2);
        const a = rows.slice(0, half).map(chip).join(''), b = rows.slice(half).map(chip).join('');
        $('mundoMarquee').innerHTML = a + a;   // duplicado para que el desplazamiento sea continuo
        $('mundoMarquee2').innerHTML = b + b;
        $('mundoCount').textContent = rows.length;
    }
    function initMundo() {
        $('mundoForm').addEventListener('submit', e => {
            e.preventDefault();
            const q = normal($('mundoInput').value.trim());
            const row = D.paises_mundo.find(r => normal(countryName(r[0])) === q) || D.paises_mundo.find(r => q && normal(countryName(r[0])).startsWith(q));
            if (!row) { restart($('mundoInput'), 'shake'); toast(t('mundo.noencontrado')); return; }
            location.href = `diaspora?c=${row[0]}`;
        });
    }

    // ============================================================
    // SERVICIOS (resumen por áreas; el catálogo completo está en servicios)
    // ============================================================
    // ============================================================
    // ASISTENTE
    // ============================================================
    const quizDots = n => $$('.quiz-dot').forEach(d => d.classList.toggle('is-on', +d.dataset.dot <= n));
    function renderQuizCats() {
        if (!$('quizCats')) return;
        $('quizCats').innerHTML = Object.keys(D.categorias).map(k => { const c = tc('categorias', k);
            return `<button class="quiz-card group" data-qcat="${k}"><i class="fa-solid ${D.categorias[k].icono} text-domBlue text-2xl mb-2 group-hover:scale-110 transition-transform"></i>
             <div class="font-bold text-slate-800 text-sm">${esc(c.label)}</div><div class="text-xs text-slate-500 mt-1">${esc(c.resumen)}</div></button>`; }).join('');
    }
    function selectQuizCategory(cat) {
        const keys = Object.keys(SERV).filter(k => SERV[k].category === cat)
            .sort((a, b) => SERV[b].paises.includes(state.pais) - SERV[a].paises.includes(state.pais));
        $('quizOptionsContainer').innerHTML = keys.map(k => `<button class="quiz-card text-xs font-bold text-slate-800" data-qserv="${k}">${esc(tc('servicios', k).title)}
             ${SERV[k].paises.includes(state.pais) ? `<span class="block mt-1 text-[10px] font-semibold text-emerald-700">${PAISES[state.pais].bandera} ${esc(t('quiz.recomendado'))}</span>` : ''}</button>`).join('');
        $('quizStep1').classList.add('hidden'); $('quizStep3').classList.add('hidden'); $('quizStep2').classList.remove('hidden'); quizDots(2);
    }
    function showQuizResult(k) {
        ui.quizKey = k;
        const s = SERV[k], tr = tc('servicios', k);
        $('quizResultBox').innerHTML = `
            <span class="text-[10px] font-bold uppercase text-domBlue bg-sky-100 px-2 py-0.5 rounded">${esc(t('quiz.encontrada'))}</span>
            <h4 class="font-extrabold text-slate-900 text-base mt-2">${esc(tr.title)}</h4>
            <p class="text-xs text-slate-600 mt-1">${esc(tr.desc)}</p>
            <p class="text-xs text-slate-500 mt-2">${esc(t('serv.ideal'))}: ${s.paises.map(p => `${PAISES[p].bandera} ${esc(tc('paises', p).corto)}`).join(' · ')}</p>
            ${s.inst.length ? `<p class="text-xs text-slate-500 mt-1">${esc(t('serv.ante'))}: ${s.inst.map(i => `<a class="font-bold text-domBlue hover:underline" href="/instituciones#${i}">${esc(D.instituciones[i].sigla)}</a>`).join(', ')}</p>` : ''}
            <div class="mt-3 text-xs font-bold text-emerald-700 bg-emerald-50 p-2.5 rounded-lg border border-emerald-200">${TF.porWa(s) ? esc(t('precio.wa')) : `${esc(t('quiz.base'))} ${money(TF.precio(s).final)}`}</div>`;
        $('quizCalcBtn').classList.toggle('hidden', TF.porWa(s));   // a determinar por WhatsApp: no hay cálculo, solo la ficha
        $('quizPageBtn').href = servUrl(k);
        $('quizStep2').classList.add('hidden'); $('quizStep3').classList.remove('hidden'); quizDots(3);
    }
    function resetQuiz() { $('quizStep2').classList.add('hidden'); $('quizStep3').classList.add('hidden'); $('quizStep1').classList.remove('hidden'); quizDots(1); }
    function initQuiz() {
        if (!$('quizCats')) return;
        $('quizCats').addEventListener('click', e => { const b = e.target.closest('[data-qcat]'); if (b) selectQuizCategory(b.dataset.qcat); });
        $('quizOptionsContainer').addEventListener('click', e => { const b = e.target.closest('[data-qserv]'); if (b) showQuizResult(b.dataset.qserv); });
        $('quizBack').addEventListener('click', resetQuiz);
        $('quizReset').addEventListener('click', resetQuiz);
        $('quizCalcBtn').addEventListener('click', () => ui.quizKey && quickSelect(ui.quizKey));
    }

    // ============================================================
    // COTIZADOR (módulo compartido: assets/js/cotizador.js)
    // ============================================================
    function buildFormServicios() {
        const cur = $('fServicio').value;
        $('fServicio').innerHTML = Object.keys(D.categorias).map(cat => [cat, TF.cotizables().filter(k => SERV[k].category === cat)]).filter(([, ks]) => ks.length)
            .map(([cat, ks]) => `<optgroup label="${D.categorias[cat].emoji} ${esc(tc('categorias', cat).label)}">` +
            ks.map(k => `<option value="${k}">${esc(tc('servicios', k).title)}</option>`).join('') + '</optgroup>').join('');
        if (cur) $('fServicio').value = cur;
    }
    function quickSelect(k) {
        TF.cotizador.seleccionar(k);
        goTo('cotizador');
    }
    /** Con 2 o más trámites el formulario muestra la lista en lugar del selector de un solo trámite. */
    function renderCestaForm() {
        const lista = TF.cotizador.ids(), m = lista.length > 1;
        $('fServicioBox').classList.toggle('hidden', m);
        $('fCesta').classList.toggle('hidden', !m);
        if (!m) { $('fCesta').innerHTML = ''; return; }
        const o = TF.cotizador.opciones(), c = TF.cesta(lista, o.express, o.envio, o.modalidades);
        $('fCesta').innerHTML = `<span class="form-label">${esc(t('cart.formulario'))}</span><ol>${[...lista.reduce((mp, k, i) => { const clave = k + '|' + o.modalidades[i]; const a = mp.get(clave) || { k, modalidad: o.modalidades[i], n: 0 }; a.n++; return mp.set(clave, a); }, new Map()).values()].map(({ k, modalidad, n }) => `<li>${esc(tc('servicios', k).title)}${modalidad === 'asesoria' ? ` (${esc(t('mod.asesoria.t'))})` : ''}${n > 1 ? ` × ${esc(t('cart.xn', { n }))}` : ''}</li>`).join('')}</ol>
            ${lista.length > new Set(lista).size ? `<p class="cesta-ayuda">${esc(t('cart.familia'))}</p>` : ''}
            <small>${esc(t('calc.total'))}: <b>${esc(money(c.total))}</b> · ${esc(t('pago.inicio'))}: <b>${esc(money(c.hoy))}</b></small>`;
    }
    function irASolicitud(k) {
        if (k) $('fServicio').value = k;
        goTo('solicitud');
        setTimeout(() => $('fNombre').focus({ preventScroll: true }), 650);
    }

    // ============================================================
    // REQUISITOS
    // ============================================================
    const CK_STORE = 'tf_checklist_v2';
    /** Varias variantes pueden compartir etiqueta y requisitos (p. ej. las 9 de «Cedula JCE»):
        en las pestanas sale una sola; las demas claves apuntan a esa. */
    function checklistCanonico(k) {
        const c = tc('checklists', k), firma = c.label + '|' + c.items.join('|');
        return Object.keys(D.checklists).find(x => { const o = tc('checklists', x); return o.label + '|' + o.items.join('|') === firma; }) || k;
    }
    function renderChecklistTabs() {
        const vistas = new Set(), claves = Object.keys(D.checklists).filter(k => {
            const c = checklistCanonico(k); if (vistas.has(c)) return false; vistas.add(c); return true;
        });
        $('checklistTabs').innerHTML = claves.map(k => `<button role="tab" class="req-tab ${k === ui.checklistKey ? 'req-tab-active' : ''}" data-key="${k}">${esc(tc('checklists', k).label)}</button>`).join('');
    }
    function openChecklist(k) { loadChecklist(k); goTo('requisitos'); }
    function loadChecklist(k) {
        if (!D.checklists[k]) return;
        k = checklistCanonico(k);
        ui.checklistKey = k;
        $$('#checklistTabs .req-tab').forEach(tab => {
            const on = tab.dataset.key === k; tab.classList.toggle('req-tab-active', on); tab.setAttribute('aria-selected', on);
            if (on) { const strip = $('checklistTabs'); strip.scrollTo({ left: tab.offsetLeft - strip.clientWidth / 2 + tab.clientWidth / 2, behavior: 'smooth' }); }
        });
        const saved = TF.store.get(CK_STORE, {})[k] || [];
        $('checklistItemsContainer').innerHTML = tc('checklists', k).items.map((text, i) =>
            `<label class="flex items-start gap-3 p-3 bg-white rounded-xl border border-slate-200 cursor-pointer hover:bg-slate-100 hover:translate-x-1 transition-all pop" style="animation-delay:${i * 40}ms">
                <input type="checkbox" class="mt-0.5 rounded text-domBlue check-item" ${saved[i] ? 'checked' : ''}><span class="text-xs font-semibold text-slate-700">${esc(text)}</span></label>`).join('');
        $$('#checklistItemsContainer .check-item').forEach(cb => cb.addEventListener('change', updateChecklistProgress));
        updateChecklistProgress();
    }
    function updateChecklistProgress() {
        const boxes = $$('#checklistItemsContainer .check-item'), checked = boxes.filter(c => c.checked).length, total = boxes.length;
        const pct = total ? Math.round(checked / total * 100) : 0;
        $('checklistBar').style.transform = 'scaleX(' + (pct / 100) + ')';
        $('checklistPercentage').textContent = t('req.listo', { pct });
        const all = TF.store.get(CK_STORE, {}); all[ui.checklistKey] = boxes.map(c => c.checked); TF.store.set(CK_STORE, all);
        const done = $('checklistDone');
        if (total && checked === total) {
            const title = tc('servicios', ui.checklistKey).title;
            done.className = 'mt-4 p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex flex-col sm:flex-row items-center justify-between gap-3 pop';
            done.innerHTML = `<span class="font-semibold">🎉 ${esc(t('req.completo'))}</span>
                <span class="flex gap-2"><button class="bg-domBlue text-white font-bold px-4 py-2 rounded-lg" data-solicitar="${ui.checklistKey}">${esc(t('calc.iniciar'))}</button>
                <a href="${waLink(saludo(t('wa.docs', { s: title })))}" target="_blank" rel="noopener" class="bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-4 py-2 rounded-lg whitespace-nowrap"><i class="fa-brands fa-whatsapp mr-1"></i>WhatsApp</a></span>`;
        } else { done.className = 'hidden'; done.innerHTML = ''; }
    }

    // ============================================================
    // SOLICITUD
    // ============================================================
    // ---------------- WhatsApp con código de país + correo (utilidades en core.js)
    // el código de país y "¿Dónde resides?" siempre van sincronizados
    const renderPrefijos = () => TF.contacto.llenar($('fPrefijo'), $('fTel'), TF.contacto.prefijoInicial());
    const whatsapp = () => TF.contacto.whatsapp($('fPrefijo').value, $('fTel').value);
    const correoValido = TF.contacto.correoValido;

    function datosForm() {
        const f = $('solicitudForm');
        const wa = whatsapp(), email = f.email.value.trim();
        const lista = TF.cotizador.ids(), varios = lista.length > 1;
        return { nombre: f.nombre.value.trim(), whatsapp: wa, email, contacto: [wa, email].filter(Boolean).join(' · '), pais: f.pais.value, servicio: varios ? lista[0] : f.servicio.value,
            ...(varios ? { servicios: lista } : {}),
            mensaje: f.mensaje.value.trim(), acepta: f.acepta.checked, web: f.web.value, moneda: state.moneda,
            idioma: state.lang, pais_detalle: state.detalle || '', ...TF.cotizador.opciones() };
    }
    function validar(d) {
        const err = [];
        $$('#solicitudForm .input').forEach(i => i.classList.remove('is-invalid'));
        if (d.nombre.length < 2) { err.push(t('sol.e.nombre')); $('fNombre').classList.add('is-invalid'); }
        // WhatsApp y correo son obligatorios; el comentario es opcional
        const dig = d.whatsapp.replace(/\D/g, '');
        if (!d.whatsapp || dig.length < 8 || dig.length > 15) { err.push(t('sol.e.wa')); $('fTel').classList.add('is-invalid'); }
        if (!d.email || !correoValido(d.email)) { err.push(t('sol.e.email')); $('fEmail').classList.add('is-invalid'); }
        if (!d.acepta) err.push(t('sol.e.acepta'));
        return err.length ? t('sol.e.falta', { lista: err.join(', ') }) : '';
    }
    function mensajeSolicitud(d, codigo) {
        return [
            t('wa.cot.hola'),
            '',
            codigo ? `${t('wa.sol.codigo')}: *${codigo}*` : null,
            d.servicios ? `${t('wa.cot.servicios')}:\n${d.servicios.map((x, i) => `${i + 1}. *${tc('servicios', x).title}*${d.modalidades && d.modalidades[i] === 'asesoria' ? ` (${t('mod.asesoria.t')})` : ''}`).join('\n')}` : `${t('wa.cot.servicio')}: *${tc('servicios', d.servicio).title}*`,
            `${t('wa.cot.modalidad')}: *${[...new Set(d.modalidades || [d.modalidad || 'completo'])].map(m => t('mod.' + m + '.t')).join(' + ')}*`,
            `${t('wa.sol.nombre')}: ${d.nombre}`,
            `${t('wa.sol.reside')}: ${TF.lugar()}`,
            d.whatsapp ? `${t('wa.sol.whatsapp')}: ${d.whatsapp}` : null,
            d.email ? `${t('wa.sol.email')}: ${d.email}` : null,
            d.mensaje ? `${t('wa.sol.detalles')}: ${d.mensaje}` : null
        ].filter(x => x !== null).join('\n');
    }
    function initSolicitud() {
        const form = $('solicitudForm'), errBox = $('formError');
        const showErr = msg => { errBox.textContent = msg; errBox.classList.toggle('hidden', !msg); if (msg) restart(errBox, 'shake'); };
        $('fPais').addEventListener('change', e => TF.setPais(e.target.value, { animate: false }));
        $('fPrefijo').addEventListener('change', e => { TF.contacto.elegirPrefijo(e.target.value); $('fTel').focus(); });
        // al corregir un campo, se quita el aviso rojo
        form.addEventListener('input', e => { if (e.target.classList.contains('is-invalid')) { e.target.classList.remove('is-invalid'); if (!form.querySelector('.is-invalid')) showErr(''); } });
        form.addEventListener('submit', async e => {
            e.preventDefault();
            const d = datosForm(), msg = validar(d);
            showErr(msg); if (msg) return;
            const btn = $('formSubmit'); btn.disabled = true; btn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> ${esc(t('sol.enviando'))}`;
            try {
                if (!state.api) { window.open(waLink(mensajeSolicitud(d)), '_blank', 'noopener'); showOk(null, d); return; }
                const r = await TF.api('/solicitud', { method: 'POST', body: JSON.stringify(d) });
                showOk(r.codigo, d);
            } catch (err) { showErr(err.message === 'offline' ? t('sol.e.offline') : err.message); }
            finally { btn.disabled = false; btn.textContent = t('sol.enviar'); }
        });
        $('formWa').addEventListener('click', () => {
            const d = datosForm(), msg = validar({ ...d, acepta: true });
            showErr(msg); if (msg) return;
            window.open(waLink(mensajeSolicitud(d)), '_blank', 'noopener');
        });
    }
    function showOk(codigo, d) {
        const ok = $('formOk'); ok.classList.remove('hidden');
        ok.innerHTML = codigo
            ? `<div class="font-bold text-base">✅ ${esc(t('ok.t'))}</div>
               <p class="mt-1">${esc(t('ok.codigo'))} <strong class="font-mono text-lg">${esc(codigo)}</strong>. ${esc(t('ok.guarda'))}</p>
               <div class="flex flex-wrap gap-2 mt-3"><a class="bg-domBlue text-white text-xs font-bold px-4 py-2 rounded-lg" href="/rastreo?c=${encodeURIComponent(codigo)}">${esc(t('ok.estado'))}</a>
               <button type="button" class="border border-emerald-300 text-xs font-bold px-4 py-2 rounded-lg" data-copy="${esc(codigo)}">${esc(t('ok.copiar'))}</button>
               <a class="bg-emerald-600 text-white text-xs font-bold px-4 py-2 rounded-lg" target="_blank" rel="noopener" href="${waLink(mensajeSolicitud(d, codigo))}"><i class="fa-brands fa-whatsapp mr-1"></i>${esc(t('ok.confirmar'))}</a></div>`
            : `<div class="font-bold">✅ ${esc(t('ok.wa.t'))}</div><p class="mt-1">${esc(t('ok.wa.d'))}</p>`;
        ok.insertAdjacentHTML('beforeend', TF.avisoOficial('mt-3'));
        restart(ok, 'pop');
        $('solicitudForm').reset(); $('fPais').value = state.pais; $('fServicio').value = d.servicio;
        $('formError').classList.add('hidden'); $$('#solicitudForm .is-invalid').forEach(i => i.classList.remove('is-invalid'));
        renderPrefijos();
    }

    // Los datos estructurados de la empresa (Google y asistentes de IA) los escribe el servidor en el HTML
    // (app.py → _org_completa): aquí no se vuelven a agregar, para que no haya dos fichas de la misma empresa.

    // ============================================================
    // NAVEGACIÓN, EFECTOS, ENLACES PROFUNDOS
    // ============================================================
    // las cifras ya vienen escritas en el HTML: no se animan desde cero, para que la portada no parezca estar cargando
    function runCounter() {}
    function initScrollSpy() {
        // incluye el menú móvil: al abrirlo, queda sombreada la sección que se está viendo
        const links = $$('nav a.nav-link, nav a.mobile-link').filter(a => a.getAttribute('href').startsWith('#')), map = {};
        links.forEach(a => (map[a.getAttribute('href').slice(1)] ||= []).push(a));
        if (!('IntersectionObserver' in window)) return;
        const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { links.forEach(l => l.classList.remove('nav-active')); (map[e.target.id] || []).forEach(l => l.classList.add('nav-active')); } }), { rootMargin: '-45% 0px -50% 0px' });
        Object.keys(map).forEach(id => $(id) && io.observe($(id)));
    }
    function initDelegacion() {
        document.addEventListener('click', e => {
            const q = e.target.closest('[data-quick]'); if (q) { e.preventDefault(); quickSelect(q.dataset.quick); return; }
            const r = e.target.closest('[data-req]'); if (r) { openChecklist(r.dataset.req); return; }
            const s = e.target.closest('[data-solicitar]'); if (s) { irASolicitud(s.dataset.solicitar); return; }
            const c = e.target.closest('[data-copy]'); if (c) { navigator.clipboard?.writeText(c.dataset.copy).then(() => toast(t('toast.copiado'))); return; }
            if (e.target.closest('[data-ver-catalogo]')) { location.href = 'servicios?pais=mio'; return; }
        });
    }
    function handleHash() {
        if (location.hash === '#solicitar') { irASolicitud(); return; }   // enlace compartido con varios trámites
        const m = location.hash.match(/^#(cotizar|requisitos|solicitar|pais)=([\w-]+)$/); if (!m) return;
        const [, tipo, val] = m;
        if ((tipo === 'cotizar' || tipo === 'solicitar') && TF.porWa(val)) { location.replace(servUrl(val)); return; }   // se cotiza por WhatsApp desde su ficha
        if (tipo === 'cotizar' && SERV[val]) quickSelect(val);
        if (tipo === 'requisitos' && D.checklists[val]) openChecklist(val);
        if (tipo === 'solicitar' && SERV[val]) irASolicitud(val);
        if (tipo === 'pais' && PAISES[val]) { TF.setPais(val); goTo('presencia'); }
    }

    /** Todo lo que depende de idioma/moneda/país. */
    function renderTodo(animate = false) {
        renderPais(animate);
        renderMundo();
        renderQuizCats();
        if (ui.quizKey && $('quizStep3') && !$('quizStep3').classList.contains('hidden')) showQuizResult(ui.quizKey);
        buildFormServicios();
        renderPrefijos();
        renderChecklistTabs();
        loadChecklist(ui.checklistKey);
    }


    // Acordeón de confianza: botones reales, paneles cerrados por defecto.
    function initConfianza() {
        $$('.cnf-ac-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const panel = $(btn.getAttribute('aria-controls'));
                if (!panel) return;
                const open = btn.getAttribute('aria-expanded') !== 'true';
                btn.setAttribute('aria-expanded', String(open));
                panel.hidden = !open;
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        ui.checklistKey = PAISES[state.pais].destacados.find(k => D.checklists[k]) || Object.keys(D.checklists)[0];
        TF.cotizador.mount('cotizadorApp', { onSolicitar: k => irASolicitud(k), formSelect: 'fServicio' });
        TF.cotizador.onCambio(renderCestaForm);
        // enlace con varios trámites: /?cesta=a,b&express=1&pais=us#solicitar
        const cesta = new URLSearchParams(location.search).get('cesta');
        if (cesta) { const o = TF.leerEnlace(); TF.cotizador.cargarCesta(cesta.split(','), o ? o.modalidades : []); if (o) TF.cotizador.fijar(o); if (location.hash === '#cotizador') setTimeout(() => goTo('cotizador'), 300); }
        initConfianza(); initPresencia(); initMapaDiferido(); initMundo(); initQuiz(); initSolicitud(); initDelegacion();
        $('checklistTabs').addEventListener('click', e => { const b = e.target.closest('[data-key]'); if (b) loadChecklist(b.dataset.key); });
        renderTodo(false);

        TF.on('lang', () => renderTodo(false));
        TF.on('pais', d => renderTodo(d.animate !== false));
        TF.on('moneda', renderHeroQuick);

        TF.observe($$('[data-count]'), runCounter, { threshold: 0.5 });
        initScrollSpy();
        handleHash();
        window.addEventListener('hashchange', handleHash);
    });
})();
