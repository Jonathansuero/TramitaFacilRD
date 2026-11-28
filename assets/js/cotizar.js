/* TramitaFácil RD — cotización de un trámite: /cotizar/<palabras>. Precio detallado + datos del cliente.
   La información del trámite (qué es, cómo lo hacemos, qué recibes) vive en /servicios/<palabras>. */
(function () {
    'use strict';
    const TF = window.TF; if (!TF) return;
    const { D, C, PAISES, SERV, state, $, $$, esc, t, tc, money, waLink, saludo, toast, restart } = TF;
    const ct = TF.contacto;

    const porSlug = s => Object.keys(SERV).find(k => SERV[k].slug === s);
    const idDeUrl = () => porSlug(decodeURIComponent(location.pathname.split('/').filter(Boolean).pop() || ''));
    let id = idDeUrl();
    if (!SERV[id]) { location.replace('/servicios'); return; }   // trámite inexistente u oculto

    function render() {
        const s = SERV[id], tr = tc('servicios', id), cat = tc('categorias', s.category);
        document.title = `${t('cotizar.titulo')}: ${tr.title} | TramitaFácil RD`;
        // Trámite 100 % digital: sin Express, courier ni poder
        const dig = !!s.digital;
        ['pExpRow', 'pEnvRow', 'sExterior'].forEach(x => $(x).classList.toggle('hidden', dig));
        $('pTax').parentElement.classList.toggle('hidden', dig && !s.tax);
        if (dig) { $('pExp').checked = false; $('pEnv').checked = false; }
        $('sTiempo').innerHTML = TF.tiempoHtml(id, 'tiempo-oscuro');
        $('bcCat').textContent = cat.label;
        $('bcServ').textContent = tr.title; $('bcServ').href = TF.servUrl(id);
        $('sVolver').href = TF.servUrl(id);
        $('sTitle').textContent = tr.title;
        $('pTitulo').textContent = tr.title;
        precio();
    }

    // ---------------- Confirmar la solicitud sin salir de la ficha
    function irAConfirmar(suave = true) {
        $('confirmar').scrollIntoView({ behavior: suave ? 'smooth' : 'instant', block: 'start' });
        setTimeout(() => $('cNombre').focus({ preventScroll: true }), suave ? 450 : 0);
    }
    function renderConfirmar() {
        ct.llenar($('cPrefijo'), $('cTel'), ct.prefijoInicial());   // sincronizado con "¿Dónde resides?"
        const actual = state.pais;
        $('cPais').innerHTML = Object.keys(PAISES).map(k => `<option value="${k}">${PAISES[k].bandera} ${esc(tc('paises', k).nombre)}</option>`).join('');
        $('cPais').value = PAISES[actual] ? actual : state.pais;
    }
    function datosConfirmar() {
        const wa = ct.whatsapp($('cPrefijo').value, $('cTel').value), email = $('cEmail').value.trim();
        return { nombre: $('cNombre').value.trim(), whatsapp: wa, email, sin_whatsapp: !wa, sin_correo: !email, contacto: [wa, email].filter(Boolean).join(' · '),
            pais: $('cPais').value, servicio: id, mensaje: $('cMensaje').value.trim(), acepta: $('cAcepta').checked, web: $('cWeb').value,
            express: !SERV[id].digital && $('pExp').checked, envio: !SERV[id].digital && $('pEnv').checked, moneda: state.moneda, idioma: state.lang, pais_detalle: state.detalle || '' };
    }
    function validarConfirmar(d) {
        const err = [];
        $$('#cForm .input').forEach(i => i.classList.remove('is-invalid'));
        if (d.nombre.length < 2) { err.push(t('sol.e.nombre')); $('cNombre').classList.add('is-invalid'); }
        if (!d.whatsapp && !d.email) { err.push(t('sol.e.contacto')); $('cTel').classList.add('is-invalid'); $('cEmail').classList.add('is-invalid'); }
        else {
            if (d.whatsapp && !ct.waValido(d.whatsapp)) { err.push(t('sol.e.wa')); $('cTel').classList.add('is-invalid'); }
            if (d.email && !ct.correoValido(d.email)) { err.push(t('sol.e.email')); $('cEmail').classList.add('is-invalid'); }
        }
        if (!d.acepta) err.push(t('sol.e.acepta'));
        return err.length ? t('sol.e.falta', { lista: err.join(', ') }) : '';
    }
    function mensajeConfirmar(d, codigo) {
        return [t('wa.cot.hola'), '',
            codigo ? `${t('wa.sol.codigo')}: *${codigo}*` : null,
            `${t('wa.cot.servicio')}: *${tc('servicios', d.servicio).title}*`,
            `${t('calc.total')}: ${$('pTotal').textContent}${(d.express || d.envio) ? ` (${[d.express && t('calc.exp'), d.envio && t('calc.envio')].filter(Boolean).join(' + ')})` : ''}`,
            `${t('wa.sol.nombre')}: ${d.nombre}`,
            `${t('wa.sol.reside')}: ${TF.lugar()}`,
            d.whatsapp ? `${t('wa.sol.whatsapp')}: ${d.whatsapp}` : null,
            d.email ? `${t('wa.sol.email')}: ${d.email}` : null,
            d.mensaje ? `${t('wa.sol.detalles')}: ${d.mensaje}` : null].filter(x => x !== null).join('\n');
    }
    function mostrarError(msg) { const e = $('cError'); e.textContent = msg; e.classList.toggle('hidden', !msg); if (msg) restart(e, 'shake'); }
    function mostrarCodigo(codigo, d) {
        const ok = $('cOk'); ok.classList.remove('hidden');
        ok.innerHTML = codigo
            ? `<div class="font-bold text-base">✅ ${esc(t('ok.t'))}</div>
               <p class="mt-1">${esc(t('ok.codigo'))}</p>
               <div class="conf-codigo">${esc(codigo)}</div>
               <p class="text-xs text-emerald-800">${esc(t('ok.guarda'))}</p>
               <div class="flex flex-wrap gap-2 mt-3"><a class="bg-domBlue text-white text-xs font-bold px-4 py-2 rounded-lg" href="/rastreo?c=${encodeURIComponent(codigo)}">${esc(t('ok.estado'))}</a>
               <button type="button" class="border border-emerald-300 bg-white text-xs font-bold px-4 py-2 rounded-lg" data-copiar-codigo="${esc(codigo)}">${esc(t('ok.copiar'))}</button>
               <a class="bg-emerald-600 text-white text-xs font-bold px-4 py-2 rounded-lg" target="_blank" rel="noopener" href="${waLink(mensajeConfirmar(d, codigo))}"><i class="fa-brands fa-whatsapp mr-1"></i>${esc(t('ok.confirmar'))}</a></div>`
            : `<div class="font-bold">✅ ${esc(t('ok.wa.t'))}</div><p class="mt-1">${esc(t('ok.wa.d'))}</p>`;
        ok.insertAdjacentHTML('beforeend', TF.avisoOficial('mt-3'));
        restart(ok, 'pop');
        ['cNombre', 'cTel', 'cEmail', 'cMensaje'].forEach(i => { $(i).value = ''; }); $('cAcepta').checked = false;
        mostrarError(''); ok.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    function initConfirmar() {
        renderConfirmar();
        $('sSolicitar').addEventListener('click', e => { e.preventDefault(); irAConfirmar(); });
        $('cPrefijo').addEventListener('change', e => { ct.elegirPrefijo(e.target.value); $('cTel').focus(); });
        $('cPais').addEventListener('change', e => TF.setPais(e.target.value, { animate: false }));
        $('cForm').addEventListener('input', e => { if (e.target.classList.contains('is-invalid')) { e.target.classList.remove('is-invalid'); if (!$('cForm').querySelector('.is-invalid')) mostrarError(''); } });
        $('cForm').addEventListener('click', async e => {
            const b = e.target.closest('[data-copiar-codigo]'); if (!b) return;
            try { await navigator.clipboard.writeText(b.dataset.copiarCodigo); toast(t('toast.copiado')); } catch (err) { toast(b.dataset.copiarCodigo); }
        });
        $('cForm').addEventListener('submit', async e => {
            e.preventDefault();
            const d = datosConfirmar(), msg = validarConfirmar(d);
            mostrarError(msg); if (msg) return;
            const btn = $('cEnviar'); btn.disabled = true; btn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> ${esc(t('sol.enviando'))}`;
            try {
                if (!state.api) { window.open(waLink(mensajeConfirmar(d)), '_blank', 'noopener'); mostrarCodigo(null, d); return; }
                const r = await TF.api('/solicitud', { method: 'POST', body: JSON.stringify(d) });
                mostrarCodigo(r.codigo, d);
            } catch (err) { mostrarError(err.message === 'offline' ? t('sol.e.offline') : err.message); }
            finally { btn.disabled = false; btn.textContent = t('conf.enviar'); }
        });
        $('cWa').addEventListener('click', () => {
            const d = datosConfirmar(), msg = validarConfirmar({ ...d, acepta: true });
            mostrarError(msg); if (msg) return;
            window.open(waLink(mensajeConfirmar(d)), '_blank', 'noopener');
        });
    }

    /** Lo que incluye el precio (catálogo o panel), debajo del total. */
    function incluye() {
        const box = $('sIncluye'); if (!box) return;
        const html = TF.incluyeHtml(id);
        box.hidden = !html; box.innerHTML = html ? html.replace(/^<div class="serv-incluye">|<\/div>$/g, '') : '';
    }

    function precio() {
        incluye();
        const s = SERV[id], exp = !s.digital && $('pExp').checked, env = !s.digital && $('pEnv').checked;
        $$('#monedaToggle button').forEach(b => b.classList.toggle('is-active', b.dataset.moneda === state.moneda));
        const pr = TF.precio(s, exp, env), total = pr.total;
        $('pTax').textContent = money(s.tax); $('pFee').textContent = money(s.fee); $('pItbis').textContent = money(pr.itbis);
        $('pExpV').textContent = '+ ' + money(TF.precio(s, true, false).express); $('pEnvV').textContent = '+ ' + money(C.delivery_fee);
        $('pTotal').textContent = money(total);
        // pago en dos partes: la mitad (o la tasa oficial, si es más) al iniciar y el resto al entregar, igual que en el panel
        $('pHoy').textContent = money(pr.hoy); $('pFin').textContent = money(pr.fin);
        restart($('pTotal'), 'bump');
        $('sAgregar').href = `/?cesta=${encodeURIComponent(id)}#cotizador`;   // sigue en la calculadora con este trámite ya cargado
        $('sWa').href = waLink(saludo(t('wa.servicio', { s: tc('servicios', id).title, total: $('pTotal').textContent })));
    }


    document.addEventListener('DOMContentLoaded', () => {
        const dePedido = TF.leerEnlace();      // enlace del gestor: opciones ya elegidas
        render();
        initConfirmar();
        if (dePedido) { $('pExp').checked = dePedido.express; $('pEnv').checked = dePedido.envio; $('sCotizacion').classList.remove('hidden'); }
        precio();
        ['pExp', 'pEnv'].forEach(i => $(i).addEventListener('change', precio));
        $('monedaToggle').addEventListener('click', e => { const b = e.target.closest('[data-moneda]'); if (b) TF.setMoneda(b.dataset.moneda); });
        $('sShare').addEventListener('click', () => {
            const url = (location.protocol.startsWith('http') && TF.enlaceCliente(id, { express: $('pExp').checked, envio: $('pEnv').checked })) || location.href;
            TF.compartirTramite(tc('servicios', id).title, url);
        });
        TF.on('lang', () => { render(); renderConfirmar(); }); TF.on('pais', () => { render(); renderConfirmar(); }); TF.on('moneda', precio);
        if (location.hash === '#datos') setTimeout(() => irAConfirmar(false), 50);
    });
})();
