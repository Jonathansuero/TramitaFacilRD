/* TramitaFácil RD — información del trámite: /servicios/<palabras> (la vieja servicio?id=<clave> redirige).
   El precio detallado y el formulario están en /cotizar/<palabras> (cotizar.js). */
(function () {
    'use strict';
    const TF = window.TF; if (!TF) return;
    const { D, PAISES, SERV, state, $, esc, t, tc, money, waLink, saludo } = TF;

    let keys = Object.keys(SERV);   // se actualiza si el panel oculta algún trámite
    let otros = null;               // bloque «Otros servicios» del final
    /** El trámite sale de la dirección: /servicios/<palabras>, o del ?id= de los enlaces viejos. */
    const porSlug = s => Object.keys(SERV).find(k => SERV[k].slug === s);
    const idDeUrl = () => porSlug(decodeURIComponent(location.pathname.split('/').filter(Boolean).pop() || ''))
        || new URLSearchParams(location.search).get('id');
    let id = idDeUrl();
    if (!SERV[id]) id = PAISES[state.pais].destacados[0];

    function render() {
        const s = SERV[id], tr = tc('servicios', id), cat = tc('categorias', s.category);
        // En español manda el título pensado para Google; en otros idiomas, el nombre traducido
        document.title = (state.lang === 'es' && s.seo_titulo) || tr.title;
        // Trámite 100 % digital: sin Express, courier, institución ni poder. Se adapta la página.
        const dig = !!s.digital, wa = TF.porWa(s);
        ['sPasosBox', 'sInstBox'].forEach(x => $(x).classList.toggle('hidden', dig));
        // Trámite legal con abogado: el precio se determina por WhatsApp, así que no hay pasos de pago ni garantía de repetir
        ['sPasosBox', 'sPagoBox', 'sCnf'].forEach(x => $(x).classList.toggle('hidden', wa || (x === 'sPasosBox' && dig)));
        $('sInstBox').classList.toggle('hidden', dig || (wa && !s.inst.length));
        $('sAvisoLegal').classList.toggle('hidden', !TF.conAbogado(s));   // el aviso de «abogado aliado» solo va en los trámites legales
        pintarExtra();
        $('bcCat').textContent = cat.label;
        $('sCat').innerHTML = `<i class="fa-solid ${D.categorias[s.category].icono} mr-1"></i>${esc(cat.label)}`;
        $('sFlags').textContent = s.paises.map(p => PAISES[p].bandera).join(' ');
        $('sFlags').title = t('serv.ideal');
        $('sTitle').textContent = tr.title;
        $('sDesc').textContent = tr.desc;
        $('sInstHero').innerHTML = s.inst.map(i => `<a href="/instituciones#${i}" class="inst-chip-dark">${esc(D.instituciones[i].sigla)} · ${esc(tc('instituciones', i).nombre)}</a>`).join('');

        // pasos genéricos del proceso
        $('sSteps').innerHTML = [1, 2, 3, 4].map(n => { const k = 'serv.p' + n + (n === 3 && !s.inst.length ? 'b' : ''); return `<li><span>${n}</span><div><strong>${esc(t(k + '.t'))}</strong><p>${esc(t(k + '.d', { inst: s.inst.map(i => D.instituciones[i].sigla).join(', ') }))}</p></div></li>`; }).join('');

        // instituciones
        $('sInst').innerHTML = s.inst.length ? s.inst.map(i => { const it = tc('instituciones', i);
            return `<a href="/instituciones#${i}" class="flex items-start gap-3 p-3 rounded-2xl border border-slate-200 hover:border-domBlue hover:bg-sky-50 transition-colors">${TF.instBadge(i, 'sm')}<span><strong class="block text-sm text-slate-900">${esc(it.nombre)}</strong><span class="block text-xs text-slate-500">${esc(it.desc)}</span></span></a>`; }).join('')
            : `<p class="text-sm text-slate-500">${esc(t('serv.sininst'))}</p>`;

        cotizar(); pintarDivisas();
        pintarBloques();
        if (otros) otros.refrescar();   // «Otros servicios»: que no se liste la ficha abierta
    }

    /** Pestañas del detalle: «Cómo lo hacemos», «Qué recibes», «¿Cómo funciona?», «Cómo pagas» y «Dónde lo gestionamos» en una sola
        tarjeta; se ve una a la vez. Las cajas son las mismas de siempre (con su texto en el HTML, para Google): aquí solo se arman los
        botones y se esconden las que no están elegidas. Sin JavaScript, o si solo queda una caja, se ven como antes, una tras otra. */
    const BL = [['como', 'list-check'], ['rec', 'box-open'], ['fun', 'route'], ['pag', 'wallet'], ['ins', 'building-columns']];
    const BL_INICIAL = ['fun', 'como', 'pag', 'rec', 'ins'];   // cuál abre primero, si existe
    let blSel = null;
    const blCaja = k => document.querySelector('#sBloques [data-bl="' + k + '"]');
    const blVisible = k => { const e = blCaja(k); return !!e && !e.classList.contains('hidden') && !e.closest('[hidden]'); };
    function marcarBloque() {
        document.querySelectorAll('#sBlqTabs [data-tab]').forEach(b => { const on = b.dataset.tab === blSel; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; });
        BL.forEach(([k]) => { const e = blCaja(k); if (e) e.classList.toggle('bl-off', k !== blSel); });
    }
    function pintarBloques() {
        const wrap = $('sBloques'), bar = $('sBlqTabs'); if (!wrap || !bar) return;
        const s = SERV[id], hay = BL.filter(([k]) => blVisible(k) && (k !== 'ins' || (s && s.inst.length)));
        wrap.classList.toggle('hidden', !BL.some(([k]) => blVisible(k)));
        if (hay.length < 2) {   // una sola caja (o ninguna): sin pestañas
            wrap.classList.remove('bl-js'); bar.hidden = true; bar.innerHTML = '';
            BL.forEach(([k]) => { const e = blCaja(k); if (e) { e.classList.remove('bl-off'); e.removeAttribute('role'); e.removeAttribute('aria-labelledby'); } });
            return;
        }
        if (!hay.some(([k]) => k === blSel)) blSel = BL_INICIAL.find(k => hay.some(([x]) => x === k));
        const pr = TF.porWa(s) ? null : TF.precio(s, false, false);
        const sub = {
            como: t('bl.como.s', { n: blCaja('como') ? blCaja('como').querySelectorAll('li').length : 0 }), rec: t('bl.rec.s'),
            fun: t('bl.fun.s', { n: $('sSteps').children.length }),
            pag: pr ? t('bl.pag.s', { hoy: money(pr.hoy), fin: money(pr.fin) }) : '',
            ins: s.inst.length === 1 ? tc('instituciones', s.inst[0]).nombre : s.inst.map(i => D.instituciones[i].sigla).join(' · ') };
        bar.style.setProperty('--n', hay.length);
        bar.setAttribute('aria-label', t('bl.aria'));
        bar.innerHTML = hay.map(([k, ic]) => `<button type="button" role="tab" class="bl-tab" data-tab="${k}" id="blt-${k}"><span class="bl-ic"><i class="fa-solid fa-${ic}" aria-hidden="true"></i></span><b>${esc(t('bl.' + k + '.t'))}</b><small>${esc(sub[k])}</small></button>`).join('');
        hay.forEach(([k]) => { const e = blCaja(k); e.setAttribute('role', 'tabpanel'); e.setAttribute('aria-labelledby', 'blt-' + k); });
        bar.hidden = false; wrap.classList.add('bl-js');
        marcarBloque();
    }
    function elegirBloque(k, subir) {
        if (!blCaja(k) || k === blSel) return;
        blSel = k; marcarBloque();
        if (subir && innerWidth < 760) {   // en el celular el detalle queda debajo de los botones: se baja hasta él si no se ve
            const e = blCaja(k), r = e.getBoundingClientRect();
            if (r.top > innerHeight * 0.6 || r.top < 0) e.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
        }
    }
    document.addEventListener('click', e => {
        const b = e.target.closest && e.target.closest('#sBlqTabs [data-tab]');
        if (b) elegirBloque(b.dataset.tab, true);
    });
    document.addEventListener('keydown', e => {   // flechas, Inicio y Fin para moverse entre los botones
        const b = e.target.closest && e.target.closest('#sBlqTabs [data-tab]'); if (!b) return;
        const bs = [...document.querySelectorAll('#sBlqTabs [data-tab]')], i = bs.indexOf(b);
        const j = { ArrowRight: (i + 1) % bs.length, ArrowLeft: (i - 1 + bs.length) % bs.length, Home: 0, End: bs.length - 1 }[e.key];
        if (j === undefined) return;
        e.preventDefault(); elegirBloque(bs[j].dataset.tab, false); bs[j].focus();
    });

    /** «En resumen»: el precio en la moneda que eligió el cliente (la misma del resto de la página) y el botón de esa moneda marcado. */
    function pintarDivisas() {
        document.querySelectorAll('#sResumen [data-dop][data-sel]').forEach(el => {
            const dop = parseFloat(el.dataset.dop);
            if (dop > 0 && state.rates[state.moneda]) el.textContent = money(dop, state.moneda);
        });
        document.querySelectorAll('#sResumen .serv-mon').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.cur === state.moneda)));
    }
    // Los botones de moneda cambian la moneda de toda la página (y se recuerda): el resumen se vuelve a escribir al cambiar de trámite, por eso va delegado
    document.addEventListener('click', e => {
        const b = e.target.closest && e.target.closest('#sResumen .serv-mon');
        if (b && b.dataset.cur) TF.setMoneda(b.dataset.cur);
    });

    /** El botón Cotizar lleva a la página con el precio detallado y el formulario. */
    function cotizar() {
        const wa = TF.porWa(id);
        // el servidor ya marcó lo que no corresponde con `hidden` (para quien lee el HTML sin JavaScript): desde aquí manda la clase
        ['sDesdeHero', 'sCtaNormal', 'sPrecioWa', 'sCtaWa'].forEach(x => $(x).removeAttribute('hidden'));
        ['sDesdeHero', 'sCtaNormal'].forEach(x => $(x).classList.toggle('hidden', wa));
        ['sPrecioWa', 'sCtaWa'].forEach(x => $(x).classList.toggle('hidden', !wa));
        if (wa) {   // «A determinar por WhatsApp»: no hay precio ni cotización
            const ab = TF.conAbogado(id), tx = ab ? [t('serv.cta.wa.t'), t('serv.cta.wa.d')] : [t('serv.cta.wa2.t'), t('serv.cta.wa2.d')];
            [['sCtaWaT', 't'], ['sCtaWaD', 'd']].forEach(([x, suf], n) => { $(x).dataset.i18n = (ab ? 'serv.cta.wa.' : 'serv.cta.wa2.') + suf; $(x).textContent = tx[n]; });
            $('sWaBtn').href = TF.waConsulta(id); return;
        }
        const total = money(TF.precio(SERV[id], false, false).total);
        $('sDesde').textContent = $('sDesde2').textContent = total;
        $('sDesdeOtras').innerHTML = $('sDesdeOtras2').innerHTML = TF.otrasDivisas(TF.precio(SERV[id], false, false).total);
        const pr = TF.precio(SERV[id], false, false);
        // el monto no se parte en dos líneas («RD$» arriba y la cifra abajo)
        $('sPagoHoy').innerHTML = `${esc(t('pago.hoy'))}: <span class="nw">${esc(money(pr.hoy))}</span>`;
        $('sPagoFin').innerHTML = `${esc(t('pago.fin'))}: <span class="nw">${esc(money(pr.fin))}</span>`;
        // la barra de las dos partes del pago (alto proporcional a cada una)
        const bh = $('sPagoBarraHoy'), bf = $('sPagoBarraFin');
        bh.innerHTML = `<b>${esc(t('pago.hoy'))}</b> · ${esc(money(pr.hoy))}`; bf.innerHTML = `<b>${esc(t('pago.fin'))}</b> · ${esc(money(pr.fin))}`;
        bh.style.flex = String(Math.max(pr.hoy, 1)); bf.style.flex = String(Math.max(pr.fin, 1)); bf.hidden = !(pr.fin > 0);
        $('sPdf').href = `/cotizacion.pdf?servicios=${encodeURIComponent(id)}&moneda=${state.moneda}`;
        $('sCotizar').href = '/cotizar/' + SERV[id].slug;
        $('sWa').href = waLink(saludo(t('wa.servicio', { s: tc('servicios', id).title, total })));
    }

    /** Cambia de servicio sin recargar la página (relacionados, anterior/siguiente y botón atrás). */
    /* ----------------------------------------------------------
       Contenido propio del trámite (qué es, cómo lo hacemos, qué recibes, preguntas).
       En la primera carga ya viene escrito en el HTML desde el servidor; al cambiar de
       trámite sin recargar, se pide a /api/servicio/<id> y se vuelve a pintar.
       ---------------------------------------------------------- */
    const extraCache = {};
    let extraPuesto = id;   // en la primera carga, el bloque lo escribió el servidor para este trámite

    function extraHtml(d) {
        const caja = (titulo, dentro, bl) => `<div class="bg-white rounded-3xl border border-slate-200 p-6 sm:p-8"${bl ? ` data-bl="${bl}"` : ''}><h2 class="text-lg font-extrabold text-slate-900">${esc(titulo)}</h2>${dentro}</div>`;
        const corto = String(d.titulo || '').replace(/\s*\([^)]*\)/g, '').trim();
        let html = d.resumen || '';   // «En resumen»: lo arma el servidor (precio, qué incluye, dónde se gestiona)
        const intro = d.intro ? caja('¿Qué es y cuándo te lo piden?', `<p class="mt-3 text-slate-600 text-sm leading-relaxed">${esc(d.intro)}</p>`) : '';   // va después de las preguntas
        // «Cómo lo hacemos» y «Qué recibes» van dentro de las pestañas (con cómo funciona, cómo pagas y la institución)
        let bloques = '';
        if ((d.como || []).length) bloques += caja('Cómo lo hacemos, estés donde estés', `<ol class="serv-como mt-4">${d.como.map(x => `<li>${esc(x)}</li>`).join('')}</ol>`, 'como');
        if (d.entrega) bloques += caja('Qué recibes', `<p class="mt-3 text-slate-600 text-sm leading-relaxed">${esc(d.entrega).replace(/^Recibes\b/, '<b class="rb">Recibes</b>')}</p>`, 'rec');
        const faq = (d.faq || []).length ? caja(`Preguntas frecuentes sobre ${corto}`,
            `<div class="mt-4">${d.faq.map(f => `<details class="serv-faq"><summary>${esc(f.q)}</summary><p>${esc(f.a)}</p></details>`).join('')}</div>`) : '';
        return { arriba: html ? `<div class="space-y-6">${html}</div>` : '', intro: intro ? `<div class="space-y-6">${intro}</div>` : '', bloques, faq: faq ? `<div class="space-y-6">${faq}</div>` : '', guias: d.guias || '' };   // las guías las arma el servidor
    }

    async function pintarExtra() {
        const caja = $('sExtra'), faq = $('sFaq'), blq = $('sBlqExtra'), gui = $('sGuias'), intro = $('sIntro'); if (!caja) return;
        caja.hidden = faq.hidden = blq.hidden = intro.hidden = state.lang !== 'es';   // está escrito en español
        if (gui) gui.hidden = state.lang !== 'es' || !gui.innerHTML.trim();
        if (id === extraPuesto) return;             // ya está en pantalla (lo puso el servidor o una pasada anterior)
        const poner = d => { const h = extraHtml(d); caja.innerHTML = h.arriba; intro.innerHTML = h.intro; blq.innerHTML = h.bloques; faq.innerHTML = h.faq; if (gui) { gui.innerHTML = h.guias; gui.hidden = state.lang !== 'es' || !h.guias; } pintarDivisas(); pintarBloques(); };
        if (extraCache[id]) { poner(extraCache[id]); extraPuesto = id; return; }
        caja.innerHTML = ''; intro.innerHTML = ''; faq.innerHTML = ''; blq.innerHTML = ''; if (gui) { gui.innerHTML = ''; gui.hidden = true; }    // que no se quede el del trámite anterior
        if (!state.api) return;
        const pedido = id;
        try {
            const d = await TF.api('/servicio/' + encodeURIComponent(pedido));
            extraCache[pedido] = d;
            if (id !== pedido) return;              // cambió de trámite mientras cargaba
            poner(d); extraPuesto = pedido;
            mantenerAncla();                        // este texto va arriba: no debe empujar la página
        } catch (e) { /* sin contenido: la página funciona igual */ }
    }

    /** Sube al principio de la página y lo repite en los cuadros siguientes: al cambiar la
     *  dirección, algunos navegadores (Safari) devuelven la página a donde estaba. */
    function subirArriba() {
        const arriba = () => {
            try { saltar(0); } catch (e) { /* navegador antiguo */ }
            document.documentElement.scrollTop = 0; document.body.scrollTop = 0;
        };
        arriba();
        requestAnimationFrame(() => { arriba(); requestAnimationFrame(arriba); });
        setTimeout(arriba, 150);
    }

    /** Mueve la página al instante: la hoja de estilos pide desplazamiento suave y aquí estorba. */
    function saltar(y) {
        const raiz = document.documentElement, antes = raiz.style.scrollBehavior;
        raiz.style.scrollBehavior = 'auto';
        window.scrollTo(0, y);
        raiz.style.scrollBehavior = antes;
    }

    function irA(nuevo, { guardar = true, subir = true } = {}) {
        if (!SERV[nuevo] || nuevo === id) return;
        id = nuevo;
        if (subir) subirArriba();       // antes de pushState: el navegador guarda esta posición
        render();
        if (guardar) history.pushState({ id }, '', TF.servUrl(id));
        if (subir) subirArriba();
    }

    document.addEventListener('DOMContentLoaded', () => {
        // Enlaces viejos del gestor (con opciones o #confirmar) → directo a la cotización
        if (location.hash === '#confirmar' || TF.leerEnlace()) { location.replace('/cotizar/' + SERV[id].slug + location.search + '#datos'); return; }
        render();
        history.replaceState({ id }, '', location.href);
        otros = TF.catalogo ? TF.catalogo({ excluir: () => id }) : null;
        document.addEventListener('click', e => {
            const a = e.target.closest('a[href^="/servicios/"], a[href^="servicio?id="]');
            if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || a.target === '_blank') return;
            const href = a.getAttribute('href');
            const nuevo = href.startsWith('/servicios/') ? porSlug(href.split('/').pop())
                : new URLSearchParams(href.split('?')[1]).get('id');
            if (!SERV[nuevo]) return;
            e.preventDefault(); e.stopPropagation();
            irA(nuevo);
        }, true);
        window.addEventListener('popstate', e => { const nuevo = (e.state && e.state.id) || idDeUrl(); if (nuevo) irA(nuevo, { guardar: false }); });
        TF.on('lang', render); TF.on('pais', render);
        TF.on('moneda', () => { const n = keys.length; keys = Object.keys(SERV); if (keys.length !== n && SERV[id]) render(); cotizar(); pintarDivisas(); pintarBloques(); });
    });
})();
