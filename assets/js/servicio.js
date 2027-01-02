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
        const wa = TF.porWa(s);
        // Trámite legal con abogado: el precio se determina por WhatsApp, así que no hay garantía de repetir
        $('sCnf').classList.toggle('hidden', wa);
        $('sAvisoLegal').classList.toggle('hidden', !TF.conAbogado(s));   // el aviso de «abogado aliado» solo va en los trámites legales
        pintarExtra();
        $('bcCat').textContent = cat.label;
        $('sCat').innerHTML = `<i class="fa-solid ${D.categorias[s.category].icono} mr-1"></i>${esc(cat.label)}`;
        $('sFlags').textContent = s.paises.map(p => PAISES[p].bandera).join(' ');
        $('sFlags').title = t('serv.ideal');
        $('sTitle').textContent = tr.title;
        $('sDesc').textContent = tr.desc;
        $('sInstHero').innerHTML = s.inst.map(i => `<a href="/instituciones#${i}" class="inst-chip-dark">${esc(D.instituciones[i].sigla)} · ${esc(tc('instituciones', i).nombre)}</a>`).join('');

        cotizar(); pintarDivisas();
        pintarFaqGenerica();
        if (otros) otros.refrescar();   // «Otros servicios»: que no se liste la ficha abierta
    }

    /** Preguntas frecuentes en acordeón: al abrir una, se cierran las demás (sirve también para las que se escriben al cambiar de trámite). */
    document.addEventListener('toggle', e => {
        const d = e.target;
        if (!d.open || !d.matches || !d.matches('#sFaq details.serv-faq, #sFaqGen details.serv-faq')) return;
        d.parentElement.querySelectorAll('details.serv-faq[open]').forEach(x => { if (x !== d) x.open = false; });
    }, true);   // «toggle» no sube por el documento: se escucha en la fase de captura

    /** En inglés y francés las preguntas frecuentes del trámite (escritas en español) no salen; en su lugar van tres preguntas generales
        armadas con los textos traducidos: cómo funciona, cuánto cuesta y cómo se paga, y dónde se gestiona. Mismas reglas que en español:
        los trámites digitales no llevan «cómo funciona» ni institución, y los de «a determinar por WhatsApp» no llevan «cómo funciona» ni pago. */
    function pintarFaqGenerica() {
        const box = $('sFaqGen'); if (!box) return;
        const s = SERV[id];
        if (state.lang === 'es' || !s) { box.hidden = true; box.innerHTML = ''; return; }
        const dig = !!s.digital, wa = TF.porWa(s), sig = s.inst.map(i => D.instituciones[i].sigla).join(', ');
        const preg = [];
        if (!dig && !wa) preg.push([t('faq.fun.q'), [t('faq.fun.a')].concat([1, 2, 3, 4].map(n => { const k = 'serv.p' + n + (n === 3 && !s.inst.length ? 'b' : ''); return `${n}. ${t(k + '.t')}: ${t(k + '.d', { inst: sig })}`; }))]);
        if (!wa) { const pr = TF.precio(s, false, false); preg.push([t('faq.pag.q'), [t('faq.pag.a', { total: money(pr.total), hoy: money(pr.hoy), fin: money(pr.fin) })]]); }
        if (!dig && s.inst.length) preg.push([t('faq.ins.q'), [t('serv.ante.t') + ': ' + s.inst.map(i => `${tc('instituciones', i).nombre} (${D.instituciones[i].sigla})`).join('; ')]]);
        const corto = String(tc('servicios', id).title || '').replace(/\s*\([^)]*\)/g, '').trim();
        box.hidden = !preg.length;
        box.innerHTML = preg.length ? `<div class="bg-white rounded-3xl border border-slate-200 p-6 sm:p-8"><h2 class="text-lg font-extrabold text-slate-900">${esc(t('serv.faq.t', { n: corto }))}</h2><div class="mt-4">${preg.map(([q, a], n) => `<details class="serv-faq"${n === 0 ? ' open' : ''}><summary>${esc(q)}</summary>${a.map(x => `<p>${esc(x)}</p>`).join('')}</details>`).join('')}</div></div>` : '';
    }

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
        $('sPdf').href = `/cotizacion.pdf?servicios=${encodeURIComponent(id)}&moneda=${state.moneda}`;
        $('sCotizar').href = '/cotizar/' + SERV[id].slug;
        $('sWa').href = waLink(saludo(t('wa.servicio', { s: tc('servicios', id).title, total })));
    }

    /** Cambia de servicio sin recargar la página (relacionados, anterior/siguiente y botón atrás). */
    /* ----------------------------------------------------------
       Contenido propio del trámite (resumen, preguntas frecuentes y guías).
       En la primera carga ya viene escrito en el HTML desde el servidor; al cambiar de
       trámite sin recargar, se pide a /api/servicio/<id> y se vuelve a pintar.
       ---------------------------------------------------------- */
    const extraCache = {};
    let extraPuesto = id;   // en la primera carga, el bloque lo escribió el servidor para este trámite

    function extraHtml(d) {
        const corto = String(d.titulo || '').replace(/\s*\([^)]*\)/g, '').trim();
        const html = d.resumen || '';   // «En resumen»: lo arma el servidor (precio, qué incluye, dónde se gestiona)
        // Preguntas frecuentes: el servidor ya las manda juntas (qué es, cómo lo hacemos, cómo funciona, qué recibes, precio, institución y las propias del trámite)
        const preg = (d.faq || []).map((f, n) => `<details class="serv-faq"${n === 0 ? ' open' : ''}><summary>${esc(f.q)}</summary>${String(f.a).split('\n').filter(x => x.trim()).map(x => `<p>${esc(x)}</p>`).join('')}</details>`).join('');
        const faq = preg ? `<div class="bg-white rounded-3xl border border-slate-200 p-6 sm:p-8"><h2 class="text-lg font-extrabold text-slate-900">Preguntas frecuentes sobre ${esc(corto)}</h2><div class="mt-4">${preg}</div></div>` : '';
        return { arriba: html ? `<div class="space-y-6">${html}</div>` : '', faq: faq ? `<div class="space-y-6">${faq}</div>` : '', guias: d.guias || '' };   // las guías las arma el servidor
    }

    async function pintarExtra() {
        const caja = $('sExtra'), faq = $('sFaq'), gui = $('sGuias'); if (!caja) return;
        caja.hidden = faq.hidden = state.lang !== 'es';   // está escrito en español
        if (gui) gui.hidden = state.lang !== 'es' || !gui.innerHTML.trim();
        if (id === extraPuesto) return;             // ya está en pantalla (lo puso el servidor o una pasada anterior)
        const poner = d => { const h = extraHtml(d); caja.innerHTML = h.arriba; faq.innerHTML = h.faq; if (gui) { gui.innerHTML = h.guias; gui.hidden = state.lang !== 'es' || !h.guias; } pintarDivisas(); };
        if (extraCache[id]) { poner(extraCache[id]); extraPuesto = id; return; }
        caja.innerHTML = ''; faq.innerHTML = ''; if (gui) { gui.innerHTML = ''; gui.hidden = true; }    // que no se quede el del trámite anterior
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
        TF.on('moneda', () => { const n = keys.length; keys = Object.keys(SERV); if (keys.length !== n && SERV[id]) render(); cotizar(); pintarDivisas(); pintarFaqGenerica(); });
    });
})();
