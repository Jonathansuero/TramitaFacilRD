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
    if (TF.porWa(id)) { location.replace(TF.servUrl(id)); return; }   // «a determinar por WhatsApp»: se consulta desde su ficha
    // Varios trámites bajo un solo código: la lista parte del trámite de la página (+ ?cesta=a,b de un enlace). Repetido = otra persona.
    let lista = [id];
    const q0 = new URLSearchParams(location.search);
    let modalidades = [q0.get('modalidad') === 'asesoria' ? 'asesoria' : 'completo'];
    const deEnlace = (q0.get('cesta') || '').split(',').filter(k => SERV[k] && !TF.porWa(k));
    if (deEnlace.length) { lista = deEnlace.slice(0, TF.MAX_CESTA); id = lista[0]; const ms = (q0.get('modalidades') || '').split(','); modalidades = lista.map((k, i) => ms[i] === 'asesoria' ? 'asesoria' : 'completo'); }
    const grupos = () => { const m = new Map(); lista.forEach((k, i) => { const clave = k + '|' + modalidades[i]; const g = m.get(clave) || { k, modalidad: modalidades[i], n: 0 }; g.n++; m.set(clave, g); }); return [...m.values()]; };
    const todosDigitales = () => lista.every(k => SERV[k].digital);
    const hayCompletoGestionable = () => lista.some((k, i) => modalidades[i] === 'completo' && !SERV[k].digital);
    const tituloLista = () => grupos().map(({ k, modalidad, n }) => tc('servicios', k).title + (modalidad === 'asesoria' ? ` (${t('mod.asesoria.t')})` : '') + (n > 1 ? ` ×${n}` : '')).join(' + ');
    const aviso = msg => { const e = $('sAviso'); e.textContent = msg; e.classList.toggle('hidden', !msg); };

    /** Sin ningún trámite en la cotización: solo queda el buscador abierto para elegir uno desde cero. */
    function vistaVacia(vacio) {
        ['sFormas', 'sResto', 'confirmar', 'sVolver', 'sExterior'].forEach(x => { const e = $(x); if (e) e.classList.toggle('hidden', vacio); });
        const nav = document.querySelector('nav.breadcrumb'); if (nav) nav.classList.toggle('hidden', vacio);
        $('sCambiar').classList.toggle('hidden', vacio); $('sAgregar').classList.toggle('hidden', vacio);
        $('sVacio').classList.toggle('hidden', !vacio);
    }
    function render() {
        vistaVacia(!lista.length);
        if (!lista.length) {
            document.title = `${t('cotizar.titulo')} | TramitaFácil RD`;
            $('sTitle').textContent = t('cart.eligeNuevo'); $('pTitulo').classList.add('hidden'); $('sLista').innerHTML = '';
            abrirPicker(null, true);
            return;
        }
        const s = SERV[id], tr = tc('servicios', id), cat = tc('categorias', s.category), varios = lista.length > 1;
        $('sCambiar').classList.toggle('hidden', varios);   // con varios, cada trámite trae su propio «Cambiar»
        document.title = `${t('cotizar.titulo')}: ${varios ? t('cart.titulos', { n: lista.length }) : tr.title} | TramitaFácil RD`;
        // Trámite 100 % digital: sin Express, courier ni poder
        const dig = todosDigitales(), gestionable = hayCompletoGestionable();
        ['pExpRow', 'pEnvRow'].forEach(x => $(x).classList.toggle('hidden', !gestionable));
        $('sExterior').classList.toggle('hidden', dig || !modalidades.includes('completo'));
        if (!gestionable) { $('pExp').checked = false; $('pEnv').checked = false; }
        document.querySelectorAll('#sModalidadBox .mod-grid, #sModalidadBox > .cot-op-et').forEach(x => x.classList.toggle('hidden', varios));
        document.querySelectorAll('input[name="cModalidad"]').forEach(r => { r.checked = r.value === (modalidades[0] || 'completo'); });
        $('sTiempo').innerHTML = varios || modalidades[0] === 'asesoria' ? '' : TF.tiempoHtml(id, 'tiempo-oscuro');
        $('bcCat').textContent = cat.label;
        $('bcServ').textContent = tr.title; $('bcServ').href = TF.servUrl(id);
        $('sVolver').href = TF.servUrl(id);
        $('sTitle').textContent = varios ? t('cart.titulos', { n: lista.length }) : tr.title;
        pintarLista();
        precio();
    }

    // ---------------- Lista de trámites (varios bajo un solo código)
    function pintarLista() {
        const g = grupos(), box = $('sLista'), varios = lista.length > 1;
        $('pTitulo').textContent = tc('servicios', id).title;
        $('pTitulo').classList.toggle('hidden', varios);
        if (!varios) { box.innerHTML = ''; return; }
        box.innerHTML = g.map(({ k, modalidad, n }) => `<div class="cot-item"><div class="cot-item-t"><b>${esc(tc('servicios', k).title)}</b>
            <div class="cot-mod" role="group" aria-label="${esc(t('mod.t'))}"><button type="button" data-mod="${k}|completo" aria-pressed="${modalidad === 'completo'}">${esc(t('mod.completo.t'))}</button><button type="button" data-mod="${k}|asesoria" aria-pressed="${modalidad === 'asesoria'}">${esc(t('mod.asesoria.t'))}</button></div>
            <div class="cot-pers"><span>${esc(t('cart.personas'))}</span>
                <button type="button" data-menos="${k}|${modalidad}" aria-label="${esc(t('cart.menos'))}"${n < 2 ? ' disabled' : ''}>−</button><b>${n}</b>
                <button type="button" data-mas="${k}|${modalidad}" aria-label="${esc(t('cart.mas'))}">+</button></div>
            <div class="cot-acc"><button type="button" class="cot-cambiar" data-cambiar="${k}|${modalidad}">${esc(t('cart.cambiaritem'))}</button>
                <button type="button" class="cot-quitar" data-quitar="${k}|${modalidad}">${esc(t('cart.quitar'))}</button></div></div>
            <span class="cot-item-p">${esc(money(TF.precio(SERV[k], false, false, modalidad).total * n))}</span></div>`).join('');
        box.insertAdjacentHTML('beforeend', `<p class="cot-ayuda">${esc(t('cart.pagoNota'))}</p>`);
    }
    function sincronizarUrl() {
        const u = new URL(location.href);
        if (!lista.length) { u.searchParams.delete('cesta'); u.searchParams.delete('modalidad'); u.searchParams.delete('modalidades'); history.replaceState(null, '', u); return; }   // vacía: al recargar no resucita lo quitado
        if (lista.length === 1 && SERV[lista[0]].slug) { u.pathname = '/cotizar/' + SERV[lista[0]].slug; u.searchParams.delete('cesta'); u.searchParams.delete('modalidades'); if (modalidades[0] === 'asesoria') u.searchParams.set('modalidad', 'asesoria'); else u.searchParams.delete('modalidad'); }
        else { u.searchParams.set('cesta', lista.join(',')); u.searchParams.delete('modalidad'); if (modalidades.some(m => m === 'asesoria')) u.searchParams.set('modalidades', modalidades.join(',')); else u.searchParams.delete('modalidades'); }
        history.replaceState(null, '', u);
    }
    function ordenar() { const pares = lista.map((k, i) => [k, modalidades[i]]); const g = new Map(); pares.forEach(([k, m]) => { const clave = k + '|' + m; if (!g.has(clave)) g.set(clave, []); g.get(clave).push([k, m]); }); const orden = [...g.values()].flat(); lista = orden.map(x => x[0]); modalidades = orden.map(x => x[1]); }
    function agregar(k, modalidad = 'completo') {
        if (!SERV[k]) return;
        if (!lista.includes(k) && new Set(lista).size >= TF.MAX_TIPOS) return aviso(t('cart.max', { n: TF.MAX_TIPOS }));
        if (lista.length >= TF.MAX_CESTA) return aviso(t('cart.maxtotal', { n: TF.MAX_CESTA }));
        if (lista.filter(x => x === k).length >= TF.MAX_PERSONAS) return aviso(t('cart.maxp', { n: TF.MAX_PERSONAS }));
        aviso(''); lista.push(k); modalidades.push(TF.normalizarModalidad(modalidad)); ordenar();
        id = lista[0]; sincronizarUrl(); render();
    }
    function quitar(clave, todos) {
        const [k, modalidad] = String(clave).split('|');
        if (todos) { const pares = lista.map((x, i) => [x, modalidades[i]]).filter(([x, m]) => !(x === k && (!modalidad || m === modalidad))); lista = pares.map(x => x[0]); modalidades = pares.map(x => x[1]); }
        else { const i = lista.map((x, j) => [x, modalidades[j]]).findLastIndex(([x, m]) => x === k && (!modalidad || m === modalidad)); if (i >= 0) { lista.splice(i, 1); modalidades.splice(i, 1); } }
        aviso(''); id = lista[0]; cerrarPicker(); sincronizarUrl(); render();
    }
    function cambiar(clave, nuevo) {
        const [k, modalidad] = String(clave).split('|');
        if (!SERV[nuevo] || nuevo === k) return;
        const prueba = lista.map((x, i) => x === k && (!modalidad || modalidades[i] === modalidad) ? nuevo : x);
        if (prueba.filter(x => x === nuevo).length > TF.MAX_PERSONAS) return aviso(t('cart.maxp', { n: TF.MAX_PERSONAS }));
        aviso(''); lista = prueba; ordenar();
        id = lista[0]; sincronizarUrl(); render();
    }
    // `cambiando`: null = el buscador agrega · un id = el buscador reemplaza ese trámite
    let cambiando = null;
    /** Abre el buscador: para agregar (modo null) o para cambiar el trámite `modo`. `fijo`: se queda abierto (no hay trámites). */
    function abrirPicker(modo, fijo) {
        cambiando = modo;
        const sub = $('sPickerT');
        sub.hidden = !(modo || fijo);
        sub.textContent = modo ? t('cart.cambiarpor', { t: tc('servicios', String(modo).split('|')[0]).title }) : t('cart.eligeNuevo');
        $('sPicker').hidden = false;
        ['sAgregar', 'sCambiar'].forEach(x => $(x).setAttribute('aria-expanded', String(!fijo)));
        opcionesPicker();
        if (!fijo) $('sBuscar').focus();
    }
    function cerrarPicker() {
        if (!lista.length) return;   // sin trámites el buscador no se cierra
        cambiando = null; $('sPicker').hidden = true; $('sPickerT').hidden = true;
        ['sAgregar', 'sCambiar'].forEach(x => $(x).setAttribute('aria-expanded', 'false')); $('sBuscar').value = '';
    }
    function opcionesPicker() {
        const q = TF.normal ? TF.normal($('sBuscar').value) : $('sBuscar').value.toLowerCase();
        const n = x => (TF.normal ? TF.normal(x) : x.toLowerCase());
        const res = TF.cotizables().filter(k => k !== String(cambiando || '').split('|')[0] && (!q || n(tc('servicios', k).title).includes(q)))
            .sort((a, b) => SERV[b].paises.includes(state.pais) - SERV[a].paises.includes(state.pais)).slice(0, 8);
        $('sOpciones').innerHTML = res.map(k => `<li><button type="button" data-add="${k}"><span>${esc(tc('servicios', k).title)}${!cambiando && lista.includes(k) ? ` <small>(${esc(t('cart.mas'))})</small>` : ''}</span><em>${esc(money(TF.precio(SERV[k], false, false).total))}</em></button></li>`).join('')
            || `<li class="cot-sinres">${esc(t('calc.sinres'))}</li>`;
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
            pais: $('cPais').value, servicio: lista[0], modalidad: modalidades[0], ...(lista.length > 1 ? { servicios: lista, modalidades } : {}), mensaje: $('cMensaje').value.trim(), acepta: $('cAcepta').checked, web: $('cWeb').value,
            express: hayCompletoGestionable() && $('pExp').checked, envio: hayCompletoGestionable() && $('pEnv').checked, moneda: state.moneda, idioma: state.lang, pais_detalle: state.detalle || '' };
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
            `${t('wa.cot.servicio')}: *${tituloLista()}*`,
            `${t('wa.cot.modalidad')}: *${[...new Set(modalidades)].map(m => t('mod.' + m + '.t')).join(' + ')}*`,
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
        const completos = lista.filter((k, i) => modalidades[i] === 'completo'); const html = !completos.length ? '' : completos.length > 1 ? TF.incluyeVariosHtml(completos) : TF.incluyeHtml(completos[0]);
        box.hidden = !html; $('sIncluyeBox').classList.toggle('hidden', !html); box.innerHTML = html ? html.replace(/^<div class="serv-incluye">|<\/div>$/g, '') : '';
    }

    function precio() {
        if (!lista.length) return;
        incluye();
        const gestionable = hayCompletoGestionable(), exp = gestionable && $('pExp').checked, env = gestionable && $('pEnv').checked;
        $$('#monedaToggle button').forEach(b => b.classList.toggle('is-active', b.dataset.moneda === state.moneda));
        const c = TF.cesta(lista, exp, env, modalidades), unico = TF.precio(SERV[lista.find((k, i) => !SERV[k].digital && modalidades[i] === 'completo') || lista[0]], true, false);
        $('pExpV').textContent = '+ ' + money(unico.express); $('pEnvV').textContent = '+ ' + money(C.delivery_fee);
        $('pTotal').textContent = money(c.total);
        $('cmpCon').textContent = money(TF.cesta(lista, false, false, lista.map(() => 'completo')).total); $('cmpAsesoria').textContent = money(TF.cesta(lista, false, false, lista.map(() => 'asesoria')).total);
        $('pOtras').innerHTML = TF.otrasDivisas(c.total);
        // pago en dos partes: la mitad (o la tasa oficial, si es más) al iniciar y el resto al entregar, igual que en el panel
        $('pHoy').textContent = money(c.hoy); $('pFin').textContent = money(c.fin);
        restart($('pTotal'), 'bump');
        $('sWa').href = waLink(saludo(t('wa.servicio.modalidad', { s: tituloLista(), modalidad: [...new Set(modalidades)].map(m => t('mod.' + m + '.t')).join(' + '), total: $('pTotal').textContent })));
        pintarLista();
        enlacePdf();
    }

    /** Enlace a la cotización formal en PDF con lo que hay en pantalla (trámites, personas, Express, envío, moneda). */
    function enlacePdf() {
        const q = new URLSearchParams({ servicios: lista.join(','), modalidades: modalidades.join(','), moneda: state.moneda });
        if (hayCompletoGestionable() && $('pExp').checked) q.set('express', '1');
        if (hayCompletoGestionable() && $('pEnv').checked) q.set('envio', '1');
        $('sPdf').href = '/cotizacion.pdf?' + q;
    }

    document.addEventListener('DOMContentLoaded', () => {
        const dePedido = TF.leerEnlace();      // enlace del gestor: opciones ya elegidas
        if (dePedido && dePedido.modalidades.length) modalidades = lista.map((k, i) => dePedido.modalidades[i] || modalidades[i]);
        if (dePedido && lista.length === 1) modalidades = [dePedido.modalidad];
        render();
        initConfirmar();
        if (dePedido) { $('pExp').checked = dePedido.express; $('pEnv').checked = dePedido.envio; $('sCotizacion').classList.remove('hidden'); }
        precio();
        ['pExp', 'pEnv'].forEach(i => $(i).addEventListener('change', precio));
        document.querySelectorAll('input[name="cModalidad"]').forEach(r => r.addEventListener('change', () => { modalidades = lista.map(() => r.value); sincronizarUrl(); render(); }));
        $('monedaToggle').addEventListener('click', e => { const b = e.target.closest('[data-moneda]'); if (b) TF.setMoneda(b.dataset.moneda); });
        $('sShare').addEventListener('click', () => {
            const op = { express: $('pExp').checked, envio: $('pEnv').checked, modalidad: modalidades[0], modalidades };
            const url = (location.protocol.startsWith('http') && (lista.length > 1 ? TF.enlaceCesta(lista, op) : TF.enlaceCliente(id, op))) || location.href;
            TF.compartirTramite(tituloLista(), url);
        });
        $('sAgregar').addEventListener('click', () => { if (!$('sPicker').hidden && cambiando === null) cerrarPicker(); else abrirPicker(null); });
        $('sCambiar').addEventListener('click', () => { if (!$('sPicker').hidden && cambiando === lista[0]) cerrarPicker(); else abrirPicker(lista[0]); });
        $('sBuscar').addEventListener('input', opcionesPicker);
        $('sOpciones').addEventListener('click', e => {
            const b = e.target.closest('[data-add]'); if (!b) return;
            if (cambiando) cambiar(cambiando, b.dataset.add); else agregar(b.dataset.add);
            cerrarPicker();
        });
        // el buscador se esconde al tocar en cualquier otro lugar (o con Escape)
        document.addEventListener('click', e => { if (!$('sPicker').hidden && !e.target.closest('#sPicker, #sAgregar, #sCambiar, [data-cambiar]')) cerrarPicker(); });
        document.addEventListener('keydown', e => { if (e.key === 'Escape') cerrarPicker(); });
        $('sLista').addEventListener('click', e => {
            const b = e.target.closest('button'); if (!b || b.disabled) return;
            if (b.dataset.mod) { const [k, m] = b.dataset.mod.split('|'); modalidades = lista.map((x, i) => x === k ? m : modalidades[i]); ordenar(); sincronizarUrl(); render(); }
            else if (b.dataset.mas) { const [k, m] = b.dataset.mas.split('|'); agregar(k, m); }
            else if (b.dataset.cambiar) { abrirPicker(b.dataset.cambiar); $('sPicker').scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
            else if (b.dataset.menos) quitar(b.dataset.menos, false); else if (b.dataset.quitar) quitar(b.dataset.quitar, true);
        });
        TF.on('lang', () => { render(); renderConfirmar(); opcionesPicker(); }); TF.on('pais', () => { render(); renderConfirmar(); }); TF.on('moneda', precio);
        if (location.hash === '#datos') setTimeout(() => irAConfirmar(false), 50);
    });
})();
