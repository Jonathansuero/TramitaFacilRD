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
    let modalidad = new URLSearchParams(location.search).get('modalidad') === 'asesoria' ? 'asesoria' : 'completo';
    if (!SERV[id]) id = PAISES[state.pais].destacados[0];

    function render() {
        const s = SERV[id], tr = tc('servicios', id), cat = tc('categorias', s.category);
        // En español manda el título pensado para Google; en otros idiomas, el nombre traducido
        document.title = (state.lang === 'es' && s.seo_titulo) || tr.title;
        // Trámite 100 % digital: sin Express, courier, institución ni poder. Se adapta la página.
        const dig = !!s.digital, wa = TF.porWa(s);
        ['sPasosBox', 'sInstBox', 'sExterior'].forEach(x => $(x).classList.toggle('hidden', dig));
        // Trámite legal con abogado: el precio se determina por WhatsApp, así que no hay pasos de pago ni garantía de repetir
        ['sPasosBox', 'sPagoBox', 'sCnf'].forEach(x => $(x).classList.toggle('hidden', wa || (x === 'sPasosBox' && dig)));
        $('sInstBox').classList.toggle('hidden', dig || (wa && !s.inst.length));
        $('sAvisoLegal').classList.toggle('hidden', !TF.conAbogado(s));   // el aviso de «abogado aliado» solo va en los trámites legales
        document.querySelectorAll('input[name="sModalidad"]').forEach(r => { r.checked = r.value === modalidad; });
        const descAsesoria = TF.conAbogado(s) ? 'mod.asesoria.legal.d' : 'mod.asesoria.d';
        $('sModAsesoriaDesc').dataset.i18n = descAsesoria; $('sModAsesoriaDesc').textContent = t(descAsesoria);
        if (modalidad === 'asesoria' && !wa) { $('sPasosBox').classList.add('hidden'); $('sExterior').classList.add('hidden'); $('sCnf').classList.add('hidden'); }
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
        if (otros) otros.refrescar();   // «Otros servicios»: que no se liste la ficha abierta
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
        $('sModCompletoPrecio').textContent = wa ? t('precio.wa') : money(TF.precio(SERV[id], false, false, 'completo').total);
        $('sModAsesoriaPrecio').textContent = wa ? t('precio.wa') : money(TF.precio(SERV[id], false, false, 'asesoria').total);
        if (wa) {   // «A determinar por WhatsApp»: no hay precio ni cotización, pero sí elección de modalidad
            const ab = TF.conAbogado(id), tx = ab ? [t('serv.cta.wa.t'), t('serv.cta.wa.d')] : [t('serv.cta.wa2.t'), t('serv.cta.wa2.d')];
            [['sCtaWaT', 't'], ['sCtaWaD', 'd']].forEach(([x, suf], n) => { $(x).dataset.i18n = (ab ? 'serv.cta.wa.' : 'serv.cta.wa2.') + suf; $(x).textContent = tx[n]; });
            $('sWaBtn').href = TF.waConsulta(id, modalidad); return;
        }
        const pr = TF.precio(SERV[id], false, false, modalidad), total = money(pr.total);
        $('sDesde').textContent = $('sDesde2').textContent = total;
        $('sDesdeOtras').innerHTML = $('sDesdeOtras2').innerHTML = TF.otrasDivisas(pr.total);
        $('sPagoHoy').textContent = `${t('pago.hoy')}: ${money(pr.hoy)}`;
        $('sPagoFin').textContent = `${t('pago.fin')}: ${money(pr.fin)}`;
        const textosPago = modalidad === 'asesoria'
            ? [['sPago2D', 'pago.asesoria.2.d'], ['sPago3T', 'pago.asesoria.3.t'], ['sPago3D', 'pago.asesoria.3.d'], ['sPago4T', 'pago.asesoria.4.t']]
            : [['sPago2D', 'pago.2.d'], ['sPago3T', 'pago.3.t'], ['sPago3D', 'pago.3.d'], ['sPago4T', 'pago.4.t']];
        textosPago.forEach(([x, k]) => { $(x).dataset.i18n = k; $(x).textContent = t(k); });
        $('sPdf').href = `/cotizacion.pdf?servicios=${encodeURIComponent(id)}&modalidades=${modalidad}&moneda=${state.moneda}`;
        $('sCotizar').href = '/cotizar/' + SERV[id].slug + (modalidad === 'asesoria' ? '?modalidad=asesoria' : '');
        $('sCotizar').dataset.i18n = modalidad === 'asesoria' ? 'serv.cotizar.asesoria' : 'serv.cotizar';
        $('sCotizar').textContent = t($('sCotizar').dataset.i18n);
        $('sWa').href = waLink(saludo(t('wa.servicio.modalidad', { s: tc('servicios', id).title, modalidad: t('mod.' + modalidad + '.t'), total })));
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
        const caja = (titulo, dentro) => `<div class="bg-white rounded-3xl border border-slate-200 p-6 sm:p-8"><h2 class="text-lg font-extrabold text-slate-900">${esc(titulo)}</h2>${dentro}</div>`;
        const corto = String(d.titulo || '').replace(/\s*\([^)]*\)/g, '').trim();
        let html = d.resumen || '';   // «En resumen»: lo arma el servidor (precio, qué incluye, dónde se gestiona)
        if (d.intro) html += caja('¿Qué es y cuándo te lo piden?', `<p class="mt-3 text-slate-600 text-sm leading-relaxed">${esc(d.intro)}</p>`);
        if ((d.como || []).length) html += caja('Cómo lo hacemos, estés donde estés', `<ol class="serv-como mt-4">${d.como.map(x => `<li>${esc(x)}</li>`).join('')}</ol>`);
        if (d.entrega) html += caja('Qué recibes', `<p class="mt-3 text-slate-600 text-sm leading-relaxed">${esc(d.entrega)}</p>`);
        const faq = (d.faq || []).length ? caja(`Preguntas frecuentes sobre ${corto}`,
            `<div class="mt-4">${d.faq.map(f => `<details class="serv-faq"><summary>${esc(f.q)}</summary><p>${esc(f.a)}</p></details>`).join('')}</div>`) : '';
        const faqYRel = faq + (d.relacionados || '');   // las preguntas y, debajo, los trámites relacionados (los arma el servidor)
        return { arriba: html ? `<div class="space-y-6">${html}</div>` : '', faq: faqYRel ? `<div class="space-y-6">${faqYRel}</div>` : '' };
    }

    async function pintarExtra() {
        const caja = $('sExtra'), faq = $('sFaq'); if (!caja) return;
        caja.hidden = faq.hidden = state.lang !== 'es';   // está escrito en español
        if (id === extraPuesto) return;             // ya está en pantalla (lo puso el servidor o una pasada anterior)
        const poner = d => { const h = extraHtml(d); caja.innerHTML = h.arriba; faq.innerHTML = h.faq; pintarDivisas(); };
        if (extraCache[id]) { poner(extraCache[id]); extraPuesto = id; return; }
        caja.innerHTML = ''; faq.innerHTML = '';    // que no se quede el del trámite anterior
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
        document.querySelectorAll('input[name="sModalidad"]').forEach(r => r.addEventListener('change', () => { modalidad = r.value; render(); }));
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
        TF.on('moneda', () => { const n = keys.length; keys = Object.keys(SERV); if (keys.length !== n && SERV[id]) render(); cotizar(); pintarDivisas(); });
    });
})();
