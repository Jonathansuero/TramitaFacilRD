/* ==========================================================
   TramitaFácil RD — núcleo compartido por todas las páginas
   - Idioma (ES / EN / FR), país, moneda y tasas
   - Encabezado, pie de página, botones flotantes (se dibujan aquí una sola vez)
   - Utilidades: t(), money(), waLink(), toast(), api()...
   Las páginas usan window.TF y escuchan los eventos 'tf:pais', 'tf:lang', 'tf:moneda'.
   ========================================================== */
(function () {
    'use strict';
    const D = window.TF_DATA;
    if (!D) { console.error('Falta assets/js/data.js — ejecuta: python manage.py build'); return; }
    const C = D.config, PAISES = D.paises, SERV = D.servicios, I18N = D.i18n;
    const LANGS = C.idiomas || ['es', 'en', 'fr'];
    const RD_TZ = 'America/Santo_Domingo';
    const SYM = { DOP: 'RD$', USD: 'US$', EUR: '€' };
    const PAGE = document.body.dataset.page || 'home';
    const IS_HOME = PAGE === 'home';
    const SIN_APP = document.body.hasAttribute('data-sin-app');   // páginas que no son la app (p. ej. el site de abogados): ni aviso de instalar ni service worker
    /** Dirección del site de abogados: la página /abogados, o su propia dirección cuando ya está funcionando (config.abogados_activo). */
    /** ¿Se está viendo el site aparte de abogados (abogados.tramitafacilrd.com)? */
    const EN_SITIO_ABOGADOS = !!C.abogados_host && location.hostname === C.abogados_host;
    const ABOGADOS_URL = EN_SITIO_ABOGADOS ? '/' : C.abogados_activo && C.abogados_host ? `https://${C.abogados_host}/` : '/abogados';

    // ---------------- utilidades
    const $ = id => document.getElementById(id);
    const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const store = {
        get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
        set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* modo privado */ } }
    };
    const restart = (el, cls) => { if (!el) return; el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls); };
    const normal = s => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
    const goTo = id => $(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    /** Enlace a una sección de la portada desde cualquier página. */
    const homeLink = hash => (IS_HOME ? '' : '/') + '#' + hash;
    const flagOf = code => code.toUpperCase().replace(/./g, ch => String.fromCodePoint(127397 + ch.charCodeAt(0)));

    // ---------------- estado
    const state = {
        lang: store.get('tf_lang', null) || detectarIdioma(),
        pais: store.get('tf_pais', null) || detectarPais(),
        detalle: store.get('tf_pais_detalle', null),   // código ISO del país exacto (IT, CA, PR...)
        moneda: null,
        rates: { DOP: 1, ...C.tasas_respaldo },
        ratesInfo: { fuente: 'respaldo', fecha: C.tasas_fecha },
        api: false
    };
    if (!PAISES[state.pais]) state.pais = 'rd';
    state.moneda = store.get('tf_moneda', null) || PAISES[state.pais].moneda;

    /** El sitio arranca en español; si el navegador está en inglés o francés, se sugiere (ver sugerirIdioma). */
    function detectarIdioma() { return 'es'; }
    const idiomaNavegador = () => { const l = (navigator.language || 'es').slice(0, 2).toLowerCase(); return LANGS.includes(l) ? l : 'es'; };
    function detectarPais() {
        try {
            const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
            const hit = D.paises_mundo.find(([, z]) => z === tz);
            if (hit) { store.set('tf_pais_detalle', hit[0]); return hit[3]; }
            if (/^America\/(New_York|Chicago|Los_Angeles|Denver|Phoenix|Detroit|Indiana|Kentucky|Boise|Anchorage)/.test(tz)) return 'us';
            if (tz.startsWith('Europe/')) return 'es';
            if (tz && tz !== RD_TZ) return 'mundo';
        } catch (e) { /* sin Intl */ }
        return 'rd';
    }

    // ---------------- traducción
    /** Texto de interfaz: t('nav.servicios'), t('cat.count', {n: 3}) */
    function t(key, vars) {
        const row = I18N.ui[key];
        const idx = LANGS.indexOf(state.lang);
        let s = row ? (row[idx] || row[0]) : key;
        if (vars) s = s.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? '');
        return s;
    }
    /** Contenido traducido (servicios, países, etc.) con respaldo al español del catálogo. */
    function tc(tipo, key) {
        const tr = state.lang === 'es' ? null : I18N.contenido[state.lang]?.[tipo]?.[key];
        switch (tipo) {
            // Un trámite oculto desde el panel sale de SERV: devolvemos vacío en vez de romper la página.
            case 'servicios': { const s = SERV[key]; if (!s) return { title: '', desc: '' }; return { title: tr?.[0] || s.title, desc: tr?.[1] || s.desc }; }
            case 'categorias': { const c = D.categorias[key]; return { label: tr?.[0] || c.label, resumen: tr?.[1] || c.resumen }; }
            case 'checklists': { const c = D.checklists[key]; return { label: tr?.[0] || c.label, items: tr?.[1] || c.items }; }
            case 'instituciones': { const i = D.instituciones[key]; return { nombre: tr?.[0] || i.nombre, desc: tr?.[1] || i.desc }; }
            case 'paises': return { ...PAISES[key], ...(tr || {}) };
            case 'faq': { const f = D.faq[key]; return { q: tr?.[0] || f.q, a: tr?.[1] || f.a }; }
        }
        return {};
    }
    const countryName = code => {
        try { return new Intl.DisplayNames([state.lang], { type: 'region' }).of(code); } catch (e) { return code; }
    };

    /** Aplica data-i18n, data-i18n-html, data-i18n-ph, data-i18n-aria, data-i18n-title al DOM. */
    function applyI18n(root = document) {
        // Si una clave falta en data.js (bundle sin regenerar), se deja el texto en español
        // que ya trae el HTML: nunca se muestra la clave cruda (p. ej. «ab.antes.h2»).
        const txt = (key, actual) => I18N.ui[key] ? t(key) : actual;
        $$('[data-i18n]', root).forEach(el => el.textContent = txt(el.dataset.i18n, el.textContent));
        $$('[data-i18n-html]', root).forEach(el => el.innerHTML = txt(el.dataset.i18nHtml, el.innerHTML));
        $$('[data-i18n-ph]', root).forEach(el => el.placeholder = txt(el.dataset.i18nPh, el.placeholder));
        $$('[data-i18n-aria]', root).forEach(el => el.setAttribute('aria-label', txt(el.dataset.i18nAria, el.getAttribute('aria-label') || '')));
        $$('[data-i18n-title]', root).forEach(el => el.title = txt(el.dataset.i18nTitle, el.title));
        $$('[data-i18n-alt]', root).forEach(el => el.alt = txt(el.dataset.i18nAlt, el.alt));
        document.documentElement.lang = state.lang;
        const mt = I18N.ui['meta.' + PAGE + '.title'];
        if (mt) document.title = t('meta.' + PAGE + '.title');
        const md = document.querySelector('meta[name="description"]');
        if (md && I18N.ui['meta.' + PAGE + '.desc']) md.content = t('meta.' + PAGE + '.desc');
    }

    // ---------------- dinero y WhatsApp
    /** Equivalente en las otras monedas (no la elegida), en tono suave: «≈ US$ 42.10 · € 38.90». Referencial, con la tasa del día. */
    function otrasDivisas(dop) {
        const otras = ['DOP', 'USD', 'EUR'].filter(m => m !== state.moneda);
        return `<span>≈</span> ` + otras.map(m => `<b>${esc(money(dop, m))}</b>`).join('<i>·</i>');
    }
    function money(dop, cur = state.moneda) {
        const v = dop * (state.rates[cur] || 1), dec = cur === 'DOP' ? 0 : 2;
        return `${SYM[cur]} ${v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec })}`;
    }
    // api.whatsapp.com conserva los emojis; la redirección de wa.me los daña en algunos navegadores y en WhatsApp Web.
    /** Número oficial con formato: +1 (849) 243-1206 */
    const waTexto = () => { const p = C.whatsapp; return `+${p[0]} (${p.slice(1, 4)}) ${p.slice(4, 7)}-${p.slice(7)}`; };
    /** Aviso: único número oficial (se usa en el pie y al confirmar una solicitud). */
    const avisoOficial = (extra = '') => `<p class="aviso-oficial ${extra}" data-nosnippet><i class="fa-solid fa-shield-halved"></i><span>${esc(t('oficial.msg'))} <strong>${esc(waTexto())}</strong>. ${esc(t('oficial.correo'))} <strong>${esc(C.email)}</strong>.</span></p>`;
    /** Tiempo estimado oficial de la institución (solo los servicios que lo tienen claro). */
    const tiempo = id => { const x = (D.tiempos || {})[id]; return x ? { txt: x[state.lang] || x.es, fuente: x.fuente } : null; };
    const tiempoHtml = (id, variante = '') => {
        const x = tiempo(id);
        // Un trámite que hacemos nosotros solos (sin institución) no tiene «fecha que determina la institución».
        if (!x && SERV[id] && !(SERV[id].inst || []).length) return '';
        if (!x) return `<div class="tiempo-est ${variante}"><i class="fa-regular fa-clock" aria-hidden="true"></i><div><div class="tiempo-t">${esc(t('tiempo.entrega'))}</div><div class="tiempo-v">${esc(t('tiempo.inst'))}</div></div></div>`;
        return `<div class="tiempo-est ${variante}"><i class="fa-regular fa-clock" aria-hidden="true"></i><div><div class="tiempo-t">${esc(t('tiempo.t'))}</div><div class="tiempo-v">${esc(x.txt)}</div><div class="tiempo-f">${esc(t('tiempo.fuente', { fuente: x.fuente }))}</div></div></div>`;
    };
    // <incluye-fusion>
    /** Une «lo que incluye» de varios trámites en una sola lista: cada cosa una sola vez, y lo que es de todos los trámites, aparte.
     *  La misma lógica está en cotizacion_pdf.py (fusionar_incluye); tests/test_incluye_fusion.py comprueba que dan lo mismo.
     *  porTramite: [{ id, lineas: [texto, …] }] → { tasas: ['de la JCE', …], grupos: [{ ids, lineas }], todos: [texto, …] } */
    function fusionarIncluye(porTramite) {
        const ASESOR = 'Un asesor dedicado a tu caso, de principio a fin';
        const AVISOS = 'Te avisamos por WhatsApp en cada paso, sin que tengas que estar preguntando';
        const ACOMPANA = 'Un asesor de TramitaFácil RD te acompaña y te avisa por WhatsApp en cada paso';
        const norm = x => String(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
        const rePago = /^Pago de las? tasas? (?:oficial(?:es)? )?(de la|del|de) ([A-ZÁÉÍÓÚÑ]{2,})$/;
        // las dos promesas sueltas (asesor, avisos) y la que las junta son una sola: se muestra la que las junta, una vez
        const equivale = { [norm(ASESOR)]: [ACOMPANA], [norm(AVISOS)]: [ACOMPANA] };
        const ids = porTramite.map(p => p.id), tasas = [], vistas = new Map(), orden = [];
        porTramite.forEach((p, idx) => {
            const propias = new Set();
            (p.lineas || []).forEach(x => {
                const m = rePago.exec(String(x).trim());
                if (m) { const tail = `${m[1]} ${m[2]}`; if (!tasas.includes(tail)) tasas.push(tail); return; }
                (equivale[norm(x)] || [x]).forEach(l => {
                    const k = norm(l); if (!k || propias.has(k)) return;
                    propias.add(k);
                    if (!vistas.has(k)) { vistas.set(k, { texto: l, idx: new Set() }); orden.push(k); }
                    vistas.get(k).idx.add(idx);
                });
            });
        });
        const todos = [], porGrupo = new Map();
        orden.forEach(k => {
            const v = vistas.get(k);
            if (v.idx.size === ids.length) { todos.push(v.texto); return; }
            const clave = [...v.idx].sort((a, b) => a - b).join(',');
            if (!porGrupo.has(clave)) porGrupo.set(clave, { ids: [...v.idx].sort((a, b) => a - b).map(i => ids[i]), lineas: [], pos: [...v.idx].sort((a, b) => a - b) });
            porGrupo.get(clave).lineas.push(v.texto);
        });
        const grupos = [...porGrupo.values()]
            .sort((a, b) => a.pos[0] - b.pos[0] || a.pos.length - b.pos.length || a.pos.reduce((d, v, i) => d || v - b.pos[i], 0))
            .map(g => ({ ids: g.ids, lineas: g.lineas }));
        return { tasas, grupos, todos };
    }
    /** «Pago de la tasa de la JCE» / «Pago de las tasas de la JCE y del MIREX» a partir de las instituciones. */
    function lineaTasas(tasas) {
        if (!tasas.length) return '';
        if (tasas.length === 1) return `Pago de la tasa ${tasas[0]}`;
        return `Pago de las tasas ${tasas.slice(0, -1).join(', ')} y ${tasas[tasas.length - 1]}`;
    }
    // </incluye-fusion>
    /** El extra gratis de cada trámite (campo `destacado`): un regalo que solo recibe quien hace el trámite con nosotros.
     *  Un solo extra: una etiqueta dorada. Varios distintos: una etiqueta con cada extra y el trámite al que pertenece. */
    const extrasHtml = ids => {
        const por = new Map();   // texto del extra -> trámites que lo tienen (los trámites con el mismo extra lo comparten)
        ids.forEach(k => { const d = SERV[k] && SERV[k].destacado; if (d) por.set(d, [...(por.get(d) || []), k]); });
        if (!por.size) return '';
        const caja = (titulo, dentro) => `<div class="regalo"><span class="regalo-i" aria-hidden="true"></span><div class="regalo-c"><span class="regalo-t">${esc(titulo)}</span>${dentro}</div></div>`;
        if (por.size === 1) return caja(t('inc.extra'), `<b>${esc([...por.keys()][0])}</b>`);
        const corto = k => tc('servicios', k).title.replace(/\s*\([^)]*\)/g, '').trim();
        return caja(t('inc.extras'), `<div class="regalo-lista">${[...por].map(([d, ks]) =>
            `<div><em>${esc(ks.slice(0, 2).map(corto).join(' + '))}:</em> <b>${esc(d)}</b></div>`).join('')}</div>`);
    };
    /** «Este precio incluye» de varios trámites a la vez, sin repetir lo que se repite entre ellos (tarjetas oscuras). */
    const incluyeVariosHtml = ids => {
        const unicos = [...new Set(ids)].filter(k => SERV[k]);
        if (unicos.length < 2) return unicos.length ? incluyeHtml(unicos[0]) : '';
        const f = fusionarIncluye(unicos.map(k => ({ id: k, lineas: SERV[k].incluye || [] })));
        const conTasa = unicos.some(k => precio(SERV[k], false, false).tax > 0);
        const primera = f.tasas.length ? `${esc(lineaTasas(f.tasas))}${esc(t(f.tasas.length > 1 ? 'inc.y_hon_varios' : 'inc.y_hon'))}`
            : esc(t(conTasa ? 'inc.tasa_hon' : 'inc.honorarios'));
        const lista = ls => `<ul>${ls.map(x => `<li>${x}</li>`).join('')}</ul>`;
        const grupo = (titulo, ls) => ls.length ? `<div class="serv-incluye-g"><div class="serv-incluye-gt">${esc(titulo)}</div>${lista(ls.map(esc))}</div>` : '';
        return `<div class="serv-incluye"><div class="serv-incluye-t">${esc(t('inc.t'))}</div>${lista([primera])}`
            + f.grupos.map(g => grupo(g.ids.map(k => tc('servicios', k).title).join(' + '), g.lineas)).join('')
            + grupo(t('inc.todos'), f.todos)
            + extrasHtml(unicos) + '</div>';
    };
    /** «Este precio incluye» + destacado de un trámite (catálogo o panel), para tarjetas oscuras. */
    const incluyeHtml = id => {
        const s = SERV[id] || {}, resto = s.incluye || [];
        // Una sola línea (sin montos) para tasa oficial + honorarios: si el trámite ya trae su línea de "Pago de la tasa…", se une a esa para no repetir
        const pr = s.title ? precio(s, false, false) : null;
        const reTasa = /^(pago|payment|paiement)\b.*\b(tasas?|impuestos?|gastos|taxe|fees?|tax|costs)\b/i;
        const iPago = pr && pr.tax ? resto.findIndex(x => reTasa.test(x)) : -1;
        const primera = !pr ? null
            : iPago >= 0 ? `${esc(resto[iPago])}${esc(t('inc.y_hon'))}`
            : `${esc(t(pr.tax ? 'inc.tasa_hon' : 'inc.honorarios'))}`;
        const lista = [...(primera ? [primera] : []), ...resto.filter((x, i) => i !== iPago).map(x => esc(x))];
        if (!lista.length && !s.destacado) return '';
        return `<div class="serv-incluye">${lista.length ? `<div class="serv-incluye-t">${esc(t('inc.t'))}</div><ul>${lista.map(x => `<li>${x}</li>`).join('')}</ul>` : ''}`
            + `${extrasHtml([id])}</div>`;
    };
    const igUrl = () => `https://www.instagram.com/${C.instagram}/`;
    const waLink = text => `https://api.whatsapp.com/send?phone=${C.whatsapp}&text=${encodeURIComponent(String(text).normalize('NFC'))}`;
    /** Nombre del lugar desde donde escribe el visitante (país exacto si lo eligió). */
    function lugar() {
        if (state.detalle && state.detalle !== 'DO') return `${countryName(state.detalle)} ${flagOf(state.detalle)}`;
        const P = tc('paises', state.pais);
        return `${P.nombre} ${P.bandera}`;
    }
    function saludo(extra = '') {
        if (state.pais === 'ext' && !extra) return t('wa.saludo.ext');
        return t('wa.saludo', { lugar: lugar(), extra: extra || t('wa.info') });
    }

    // ---------------- eventos
    const emit = (name, detail) => document.dispatchEvent(new CustomEvent('tf:' + name, { detail }));
    const on = (name, fn) => document.addEventListener('tf:' + name, e => fn(e.detail));

    function setLang(lang) {
        if (!LANGS.includes(lang)) return;
        state.lang = lang; store.set('tf_lang', lang);
        applyI18n();
        renderHeaderDinamico();
        emit('lang', lang);
    }
    function setPais(p, opts = {}) {
        if (!PAISES[p]) return;
        state.pais = p; store.set('tf_pais', p);
        if (opts.detalle !== undefined) { state.detalle = opts.detalle; store.set('tf_pais_detalle', opts.detalle); }
        else if (!opts.keepDetalle) {
            const d = state.detalle && D.paises_mundo.find(r => r[0] === state.detalle);
            if (!d || d[3] !== p) { state.detalle = null; store.set('tf_pais_detalle', null); }
        }
        if (!opts.keepMoneda) {
            const d = state.detalle && D.paises_mundo.find(r => r[0] === state.detalle);
            state.moneda = d ? d[2] : PAISES[p].moneda; store.set('tf_moneda', state.moneda);
        }
        renderHeaderDinamico();
        emit('pais', { pais: p, ...opts });
        if (opts.toast) toast(t('toast.pais', { lugar: lugar(), sym: SYM[state.moneda] }));
    }
    /** Elegir un país concreto (IT, CA...) → perfil + país exacto. */
    function setCountry(code, opts = {}) {
        const row = D.paises_mundo.find(r => r[0] === code);
        if (!row) return;
        setPais(row[3], { ...opts, detalle: code });
    }
    function setMoneda(cur) { state.moneda = cur; store.set('tf_moneda', cur); emit('moneda', cur); }

    // ---------------- Contacto: WhatsApp con código de país + correo (formularios de solicitud)
    // Códigos telefónicos de todos los países (ISO → código). Los más usados por nuestros clientes van primero.
    const CODIGOS = Object.fromEntries('AF93,AL355,DZ213,AS1,AD376,AO244,AI1,AG1,AR54,AM374,AW297,AU61,AT43,AZ994,BS1,BH973,BD880,BB1,BY375,BE32,BZ501,BJ229,BM1,BT975,BO591,BA387,BW267,BR55,IO246,VG1,BN673,BG359,BF226,BI257,KH855,CM237,CA1,CV238,BQ599,KY1,CF236,TD235,CL56,CN86,CO57,KM269,CG242,CD243,CK682,CR506,CI225,HR385,CU53,CW599,CY357,CZ420,DK45,DJ253,DM1,DO1,EC593,EG20,SV503,GQ240,ER291,EE372,SZ268,ET251,FK500,FO298,FJ679,FI358,FR33,GF594,PF689,GA241,GM220,GE995,DE49,GH233,GI350,GR30,GL299,GD1,GP590,GU1,GT502,GG44,GN224,GW245,GY592,HT509,HN504,HK852,HU36,IS354,IN91,ID62,IR98,IQ964,IE353,IM44,IL972,IT39,JM1,JP81,JE44,JO962,KZ7,KE254,KI686,XK383,KW965,KG996,LA856,LV371,LB961,LS266,LR231,LY218,LI423,LT370,LU352,MO853,MG261,MW265,MY60,MV960,ML223,MT356,MH692,MQ596,MR222,MU230,YT262,MX52,FM691,MD373,MC377,MN976,ME382,MS1,MA212,MZ258,MM95,NA264,NR674,NP977,NL31,NC687,NZ64,NI505,NE227,NG234,NU683,KP850,MK389,MP1,NO47,OM968,PK92,PW680,PS970,PA507,PG675,PY595,PE51,PH63,PL48,PT351,PR1,QA974,RE262,RO40,RU7,RW250,BL590,SH290,KN1,LC1,MF590,PM508,VC1,WS685,SM378,ST239,SA966,SN221,RS381,SC248,SL232,SG65,SX1,SK421,SI386,SB677,SO252,ZA27,KR82,SS211,ES34,LK94,SD249,SR597,SE46,CH41,SY963,TW886,TJ992,TZ255,TH66,TL670,TG228,TK690,TO676,TT1,TN216,TR90,TM993,TC1,TV688,VI1,UG256,UA380,AE971,GB44,US1,UY598,UZ998,VU678,VA39,VE58,VN84,WF681,EH212,YE967,ZM260,ZW263'
        .split(',').map(x => [x.slice(0, 2), x.slice(2)]));
    const FAVORITOS = ['DO', 'US', 'PR', 'ES', 'IT', 'CA', 'FR', 'DE', 'CH', 'NL', 'BE', 'PT', 'GB', 'MX', 'PA', 'CO', 'VE', 'HT', 'CU'];
    const EUROPA = new Set('AD AL AT BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GB GG GI GR HR HU IE IM IS IT JE LI LT LU LV MC MD ME MK MT NL NO PL PT RO RS RU SE SI SK SM UA VA XK'.split(' '));
    const contacto = {
        /** Código de país que corresponde a dónde dice el visitante que reside (sincronizado). */
        prefijoInicial() {
            if (state.detalle && CODIGOS[state.detalle]) return state.detalle;
            return { rd: 'DO', us: 'US', es: 'ES', ext: 'US', mundo: 'US' }[state.pais] || 'DO';
        },
        /** Llena el selector con todos los países (los más usados primero) y ajusta el ejemplo del número. */
        llenar(sel, tel, iso) {
            const op = i => `<option value="${i}">${flagOf(i)} +${CODIGOS[i]} · ${esc(countryName(i))}</option>`;
            const resto = Object.keys(CODIGOS).filter(i => !FAVORITOS.includes(i))
                .sort((a, b) => countryName(a).localeCompare(countryName(b), state.lang));
            sel.innerHTML = FAVORITOS.map(op).join('') + '<option disabled>──────────</option>' + resto.map(op).join('');
            sel.value = CODIGOS[iso] ? iso : 'DO';
            if (tel) tel.placeholder = { DO: '809 555 1234', US: '305 555 1234', PR: '787 555 1234', ES: '612 345 678', IT: '312 345 6789' }[sel.value] || '600 000 000';
        },
        /** Al cambiar el código de país, también cambia "¿Dónde resides?" (y el selector de arriba). */
        elegirPrefijo(iso) {
            if (!CODIGOS[iso]) return;
            if (iso === 'DO') setPais('rd', { detalle: null, animate: false });
            else if (D.paises_mundo.some(r => r[0] === iso)) setCountry(iso, { animate: false });
            else setPais(EUROPA.has(iso) ? 'es' : 'mundo', { detalle: iso, animate: false });
        },
        /** "+1 8095551234": si escribe el número con + o 00, se respeta tal cual. */
        whatsapp(iso, crudo) {
            crudo = String(crudo || '').trim();
            const dig = crudo.replace(/\D/g, '');
            if (!dig) return '';
            if (crudo.startsWith('+') || crudo.startsWith('00')) return '+' + dig.replace(/^00/, '');
            return `+${CODIGOS[iso] || '1'} ${dig}`;
        },
        waValido: wa => { const n = wa.replace(/\D/g, '').length; return n >= 8 && n <= 15; },
        correoValido: e => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e)
    };

    // ---------------- de dónde llegó la visita (Instagram, Google, WhatsApp…): se guarda con la solicitud
    const ORIGEN = (function () {
        try { const g = sessionStorage.getItem('tf_origen'); if (g) return g; } catch (e) { /* sin almacenamiento */ }
        const q = new URLSearchParams(location.search);
        let o = q.get('utm_source') || q.get('src') || q.get('ref') || '';
        if (!o && q.get('fbclid')) o = 'facebook';
        if (!o && q.get('gclid')) o = 'google';
        if (!o && document.referrer) {
            try { const h = new URL(document.referrer).hostname.replace(/^www\./, ''); if (h && h !== location.hostname.replace(/^www\./, '')) o = h; } catch (e) { /* referencia rara */ }
        }
        if (!o && window.matchMedia && matchMedia('(display-mode: standalone)').matches) o = 'app';
        o = (o || 'directo').toLowerCase().slice(0, 60);
        try { sessionStorage.setItem('tf_origen', o); } catch (e) { /* sin almacenamiento */ }
        return o;
    })();

    // ---------------- API (opcional, solo con app.py)
    async function api(path, opts = {}) {
        if (!state.api) throw new Error('offline');
        if (path === '/solicitud' && opts.body) {
            try { opts = { ...opts, body: JSON.stringify({ ...JSON.parse(opts.body), origen: ORIGEN, pagina: location.pathname }) }; } catch (e) { /* se envía tal cual */ }
        }
        const r = await fetch('/api' + path, { headers: { 'Content-Type': 'application/json' }, ...opts });
        const j = await r.json().catch(() => ({}));
        if (!r.ok) { const e = new Error(j.error || 'Error'); e.status = r.status; throw e; }
        if (path === '/solicitud') { const sv = servicioDe(opts.body); evento('solicitud_enviada', { servicio: sv }); evento('generate_lead', { servicio: sv, metodo: 'formulario' }); }
        return j;
    }
    // ---------------- medición: eventos para Google Tag Manager (nunca llevan nombre, teléfono ni correo)
    function servicioDe(body) { try { const d = JSON.parse(body); return String((Array.isArray(d.servicios) && d.servicios.length > 1 ? d.servicios.join(',') : d.servicio) || '').slice(0, 80); } catch (e) { return ''; } }
    function evento(nombre, datos) {
        try { (window.dataLayer = window.dataLayer || []).push({ event: nombre, pagina: location.pathname, origen: ORIGEN, ...datos }); } catch (e) { /* sin medición */ }
    }
    document.addEventListener('click', e => {
        const a = e.target.closest && e.target.closest('a[href]'); if (!a) return;
        const h = a.getAttribute('href') || '';
        if (a.dataset && a.dataset.plan) evento('clic_plan', { plan: a.dataset.plan.slice(0, 60), destino: (a.dataset.destino || '').slice(0, 20) });   // /planes y /para-tu-familia
        if (a.dataset && a.dataset.ofertaGuia) evento('clic_oferta_guia', { guia: a.dataset.ofertaGuia.slice(0, 80), servicio: (a.dataset.servicio || '').slice(0, 60) });   // la oferta del 10 % al final de cada guía
        if (/api\.whatsapp\.com|wa\.me/.test(h)) {
            const serv = (a.dataset && a.dataset.servicio) || ((location.pathname.match(/^\/servicios\/([^/]+)/) || [])[1] || '');
            const datos = { destino: a.id || (a.closest('[id]') || {}).id || 'enlace', servicio: String(serv).slice(0, 80) };
            evento('clic_whatsapp', datos);
            evento('whatsapp_click', datos);          // nombre que GA4 marca como evento clave
            evento('generate_lead', { ...datos, metodo: 'whatsapp' });
        }
        else if (/#cotizar=|#datos$/.test(h)) { const m = h.match(/#cotizar=([^&]+)/); evento('clic_cotizar', { servicio: m ? decodeURIComponent(m[1]).slice(0, 60) : (new URLSearchParams(location.search).get('id') || '') }); }
    });
    // Promesa que se cumple cuando ya se sabe si hay servidor (las páginas que consultan al cargar la esperan)
    let apiDetectada;
    const apiLista = new Promise(r => { apiDetectada = r; });
    async function detectarApi() {
        if (!location.protocol.startsWith('http')) { apiDetectada(false); return; }
        try { state.api = (await fetch('/api/salud', { cache: 'no-store' })).ok; } catch (e) { state.api = false; }
        apiDetectada(state.api);
        if (!state.api) return;
        emit('api', true);
        // precios cambiados desde el panel: se aplican encima del catálogo y se vuelven a dibujar
        // servicios ocultos desde el panel: se eliminan del catálogo del navegador
        api('/precios').then(r => {
            let cambio = false;
            Object.entries((r && r.precios) || {}).forEach(([k, v]) => {
                if (SERV[k] && (SERV[k].tax !== v.tax || SERV[k].fee !== v.fee)) { SERV[k].tax = v.tax; SERV[k].fee = v.fee; cambio = true; }
            });
            Object.entries((r && r.incluye) || {}).forEach(([k, v]) => {
                if (SERV[k] && JSON.stringify([SERV[k].incluye, SERV[k].destacado || '']) !== JSON.stringify([v.incluye, v.destacado || ''])) {
                    SERV[k].incluye = v.incluye; SERV[k].destacado = v.destacado; cambio = true;
                }
            });
            ((r && r.ocultos) || []).forEach(k => { if (SERV[k]) { delete SERV[k]; cambio = true; } });
            if (cambio) emit('moneda', state.moneda);
        }).catch(() => { /* precios del catálogo */ });
        try {
            const r = await api('/tasas');
            state.rates = { DOP: 1, USD: r.USD, EUR: r.EUR };
            state.ratesInfo = { fuente: r.fuente, fecha: r.fecha };
            emit('moneda', state.moneda);
        } catch (e) { /* tasas de respaldo */ }
    }

    // ---------------- toast
    let toastTimer;
    function toast(msg) {
        const el = $('toast'); if (!el) return;
        el.textContent = msg; el.classList.add('show');
        clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('show'), 2800);
    }

    // ---------------- horario
    const fmtHora = (tz, lang = state.lang) => new Intl.DateTimeFormat(lang === 'en' ? 'en-US' : lang === 'fr' ? 'fr-FR' : 'es-DO', { timeZone: tz, hour: '2-digit', minute: '2-digit' }).format(new Date());
    function offsetMin(tz) {
        const d = new Date(), at = z => new Date(d.toLocaleString('en-US', { timeZone: z }));
        return Math.round((at(tz) - at(RD_TZ)) / 60000);
    }
    function abierto() {
        if (!C.horario || C.horario.siempre) return true;   // atencion por WhatsApp las 24 horas, todos los dias
        const parts = new Intl.DateTimeFormat('en-US', { timeZone: RD_TZ, weekday: 'short', hour: 'numeric', hour12: false }).formatToParts(new Date());
        const dia = parts.find(x => x.type === 'weekday').value, hora = parseInt(parts.find(x => x.type === 'hour').value, 10) % 24;
        if (dia === 'Sun') return false;
        const [a, b] = dia === 'Sat' ? C.horario.sabado : C.horario.lun_vie;
        return hora >= a && hora < b;
    }
    function tickTopbar() {
        const open = abierto();
        $('rdClock').textContent = fmtHora(RD_TZ);
        $('openText').textContent = open ? t('top.abierto') : t('top.cerrado');
        $('openDot').className = `w-2 h-2 rounded-full ${open ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`;
    }

    // ============================================================
    // ENCABEZADO Y PIE (iguales en todas las páginas)
    // ============================================================
    const NAV = [
        { href: '/servicios', key: 'nav.servicios', page: 'servicios' },
        { href: '/casos', key: 'nav.casos', page: 'casos' },
        { href: '/calculadora', key: 'nav.calculadoras', page: 'calculadora' },
        { href: '/rastreo', key: 'nav.rastrear', page: 'rastreo' },
        { href: '/preguntas', key: 'nav.faq', page: 'preguntas' },
        { href: ABOGADOS_URL, key: 'nav.abogados', page: 'abogados' },
        { href: '/nosotros', key: 'nav.nosotros', page: 'nosotros' }
    ];
    /** Ciudades con guía propia: salen en la columna «Ciudades» del pie. */
    const CIUDADES = [['/diaspora/nueva-york', '🇺🇸 Nueva York'], ['/diaspora/madrid', '🇪🇸 Madrid'],
        ['/diaspora/miami', '🇺🇸 Miami'], ['/diaspora/boston', '🇺🇸 Boston'], ['/diaspora/barcelona', '🇪🇸 Barcelona']];
    const MOBILE = [
        ['presencia', 'fa-earth-americas', 'm.presencia'], ['cotizador', 'fa-calculator', 'm.cotizador'],
        ['asistente', 'fa-wand-magic-sparkles', 'm.asistente'], ['requisitos', 'fa-list-check', 'm.requisitos'],
        ['solicitud', 'fa-file-pen', 'm.solicitud']
    ];
    /** Enlace del menú móvil: ícono sobrio + texto + flecha que aparece al pasar o tocar. */
    const mobileLink = (href, icono, key, extra = '') =>
        `<a href="${href}" class="mobile-link${extra}"><span class="ml-ico" aria-hidden="true"><i class="fa-solid ${icono}"></i></span><span class="ml-txt" data-i18n="${key}"></span><i class="fa-solid fa-chevron-right ml-go" aria-hidden="true"></i></a>`;

    function renderHeader() {
        const host = $('tf-header'); if (!host) return;
        host.innerHTML = `
<a href="#main" class="skip-link" data-i18n="a11y.skip"></a>
<div id="scrollProgress" class="fixed top-0 left-0 h-[3px] w-0 bg-gradient-to-r from-domRed via-domGold to-domBlue z-[60]"></div>
<div class="bg-domBlue text-white text-[11px] sm:text-xs py-1.5 px-4">
  <div class="max-w-7xl mx-auto flex items-center justify-between gap-3">
    <div class="flex items-center gap-2 min-w-0">
      <span class="bg-domRed text-[10px] uppercase font-extrabold px-2 py-0.5 rounded-full tracking-wider shrink-0" data-i18n="top.diaspora"></span>
      <a href="/diaspora" class="truncate hover:text-domGold"><span class="hidden md:inline" data-i18n="top.mundo"></span><span class="md:hidden" data-i18n="top.mundo.corto"></span> <span class="topbar-flags" aria-hidden="true">🇺🇸🇪🇸🇮🇹🇵🇷🇨🇦🇨🇭🌎</span></a>
    </div>
    <div class="flex items-center gap-3 shrink-0">
      <span class="hidden lg:flex items-center gap-2 text-slate-200"><span id="openDot" class="w-2 h-2 rounded-full bg-slate-400"></span><span><span id="openText"></span> · <strong id="rdClock" class="font-semibold text-white tabular-nums">--:--</strong></span></span>
      <div class="lang-switch" role="group" data-i18n-aria="top.idioma" id="langSwitch">
        ${LANGS.map(l => `<button data-lang="${l}" lang="${l}" title="${{ es: 'Español', en: 'English', fr: 'Français' }[l]}">${l.toUpperCase()}</button>`).join('')}
      </div>
    </div>
  </div>
</div>
<nav class="site-nav sticky top-0 z-40 bg-white/95 backdrop-blur-md border-b border-slate-200 shadow-sm">
  <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
    <a href="${IS_HOME ? '#inicio' : '/'}" class="flex items-center gap-2 group shrink-0">
      <div class="w-10 h-10 rounded-xl bg-domBlue flex items-center justify-center text-white text-xl font-black shadow-md group-hover:bg-domRed transition-colors">TF</div>
      <div><span class="text-xl font-extrabold text-domBlue tracking-tight">TramitaFácil<span class="text-domRed">RD</span></span>
        <span class="block text-[10px] text-slate-500 font-medium tracking-widest uppercase -mt-1" data-i18n="brand.sub"></span></div>
    </a>
    <div class="hidden xl:flex items-center gap-5 text-sm font-semibold text-slate-600">
      ${NAV.map(n => `<a href="${n.href}" class="nav-link ${n.page === PAGE ? 'nav-active' : ''}" data-i18n="${n.key}"></a>`).join('')}
    </div>
    <div class="flex items-center gap-2">
      <div class="relative">
        <button id="paisBtn" aria-haspopup="listbox" aria-expanded="false" class="flex items-center gap-2 border border-slate-200 hover:border-domBlue rounded-xl px-3 py-2 text-xs font-bold text-slate-700 transition-colors">
          <span id="paisBtnFlag" class="text-base leading-none"></span>
          <span class="hidden sm:inline"><span data-i18n="nav.estoy"></span> <span id="paisBtnName"></span></span>
          <i class="fa-solid fa-chevron-down text-[10px] text-slate-400"></i>
        </button>
        <div id="paisMenu" role="listbox" class="hidden absolute right-0 mt-2 w-72 bg-white border border-slate-200 rounded-2xl shadow-xl p-2 z-50"></div>
      </div>
      <button id="instalarBtn" type="button" hidden class="install-btn hidden md:inline-flex"><i class="fa-solid fa-mobile-screen-button"></i><span data-i18n="app.instalar"></span></button>
      <a id="navWa" href="#" target="_blank" rel="noopener" class="hidden md:inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-sm px-4 py-2.5 rounded-xl shadow-sm transition-all"><i class="fa-brands fa-whatsapp text-lg"></i><span>WhatsApp</span></a>
      <button id="mobileMenuBtn" class="xl:hidden text-slate-700 p-2 text-xl" data-i18n-aria="nav.menu" aria-expanded="false" aria-controls="mobileMenu"><i class="fa-solid fa-bars"></i></button>
    </div>
  </div>
  <div id="mobileMenu" class="hidden xl:hidden bg-white border-t border-slate-200 px-4 pt-3 pb-4 text-sm max-h-[75vh] overflow-y-auto">
    <button type="button" id="instalarMenu" hidden class="mobile-link ml-install w-full text-left"><span class="ml-ico" aria-hidden="true"><i class="fa-solid fa-mobile-screen-button"></i></span><span class="ml-txt"><span class="block" data-i18n="app.instalar"></span><span class="block text-[11px] font-medium text-slate-500" data-i18n="app.menu.d"></span></span><i class="fa-solid fa-chevron-right ml-go" aria-hidden="true"></i></button>
    ${mobileLink('/servicios', 'fa-layer-group', 'm.servicios', ` ml-page${PAGE === 'servicios' ? ' nav-active' : ''}`)}
    ${mobileLink('/casos', 'fa-comments', 'nav.casos', ` ml-page${PAGE === 'casos' ? ' nav-active' : ''}`)}
    ${mobileLink('/calculadora', 'fa-calculator', 'nav.calculadoras', ` ml-page${PAGE === 'calculadora' ? ' nav-active' : ''}`)}
    ${mobileLink('/rastreo', 'fa-location-crosshairs', 'm.rastreo', ` ml-page${PAGE === 'rastreo' ? ' nav-active' : ''}`)}
    ${mobileLink('/preguntas', 'fa-circle-question', 'm.faq', ` ml-page${PAGE === 'preguntas' ? ' nav-active' : ''}`)}
    ${mobileLink(ABOGADOS_URL, 'fa-scale-balanced', 'nav.abogados', ` ml-page${PAGE === 'abogados' ? ' nav-active' : ''}`)}
    ${mobileLink('/nosotros', 'fa-handshake', 'nav.nosotros', ` ml-page${PAGE === 'nosotros' ? ' nav-active' : ''}`)}
    <div class="ml-sep" role="presentation"></div>
    ${MOBILE.map(([id, ico, key]) => mobileLink(id === 'asistente' ? '#chat' : homeLink(id), ico, key)).join('')}
  </div>
</nav>`;
    }

    function renderFooter() {
        const host = $('tf-footer'); if (!host) return;
        host.innerHTML = `
<footer data-nosnippet class="bg-slate-900 text-white pt-12 pb-8 mt-auto">
  <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
    <div class="grid grid-cols-1 md:grid-cols-5 gap-8 pb-12 border-b border-slate-800">
      <div class="space-y-3 md:col-span-2">
        <div class="flex items-center gap-2"><div class="w-8 h-8 rounded-lg bg-domRed flex items-center justify-center font-black text-sm">TF</div><span class="text-lg font-bold">TramitaFácil<span class="text-domRed">RD</span></span></div>
        <p class="text-xs text-slate-400 leading-relaxed" data-i18n="foot.desc"></p>
        <a class="ig-pill" href="${igUrl()}" target="_blank" rel="noopener"><i class="fa-brands fa-instagram" aria-hidden="true"></i><span><span data-i18n="ig.siguenos"></span> <strong>@${esc(C.instagram)}</strong></span></a>
        <div class="flex gap-2 text-lg" id="footFlags"></div>
        <div class="lang-switch lang-switch-dark" role="group" data-i18n-aria="top.idioma">${LANGS.map(l => `<button data-lang="${l}" lang="${l}">${l.toUpperCase()}</button>`).join('')}</div>
      </div>
      <div><h4 class="foot-h" data-i18n="foot.paginas"></h4><ul class="foot-ul">
        <li><a href="/" data-i18n="foot.inicio"></a></li>
        <li><a href="/instituciones" data-i18n="nav.instituciones"></a></li>
        <li><a href="/directorio" data-i18n="nav.directorio"></a></li>
        <li><a href="/calculadora" data-i18n="nav.calculadoras"></a></li>
        <li><a href="/diaspora" data-i18n="nav.diaspora"></a></li>
        <li><a href="/guias" data-i18n="nav.guias"></a></li>
        <li><a href="/planes" data-i18n="nav.planes"></a></li>
        <li><a href="/para-tu-familia" data-i18n="foot.familia"></a></li>
        <li><a href="${ABOGADOS_URL}" data-i18n="nav.abogados"></a></li>
        <li><a href="/rastreo" data-i18n="m.rastreo"></a></li>
        <li><a href="/preguntas" data-i18n="m.faq"></a></li>
        <li><a href="${homeLink('app')}" data-i18n="tuto.pie"></a></li>
        <li><a href="/nosotros" data-i18n="foot.nosotros"></a></li>
        <li><a href="/datos-legales" data-i18n="foot.datoslegales"></a></li>
        <li><a href="/aliados" data-i18n="foot.aliados"></a></li>
        <li><a href="${servUrl('apostilla_documentos')}" data-i18n="foot.ejemplo"></a></li></ul></div>
      <div><h4 class="foot-h" data-i18n="foot.navega"></h4><ul class="foot-ul">
        <li><a href="/servicios" data-i18n="m.servicios"></a></li>
        <li><a href="/casos" data-i18n="nav.casos"></a></li>
        <li><a href="${homeLink('cotizador')}" data-i18n="m.cotizador"></a></li>
        <li><a href="${homeLink('solicitud')}" data-i18n="m.solicitud"></a></li>
        <li><a href="/calculadora#herramientas-dgii" data-i18n="m.dgii"></a></li></ul></div>
      <div><h4 class="foot-h" data-i18n="foot.ciudades"></h4><ul class="foot-ul">
        ${CIUDADES.map(([u, n]) => `<li><a href="${u}">${n}</a></li>`).join('')}
        <li><a href="/diaspora" data-i18n="foot.otrospaises"></a></li></ul></div>
      <div><h4 class="foot-h" data-i18n="foot.contacto"></h4><ul class="foot-ul">
        <li><i class="fa-brands fa-whatsapp text-emerald-400 mr-2"></i><a id="footWa" href="#" target="_blank" rel="noopener" data-wa-display></a></li>
        <li><i class="fa-brands fa-instagram ig-ico mr-2"></i><a href="${igUrl()}" target="_blank" rel="noopener">@${esc(C.instagram)}</a></li>
        <li><i class="fa-solid fa-envelope text-amber-400 mr-2"></i><a id="footMail" href="mailto:${esc(C.email)}">${esc(C.email)}</a></li>
        <li><i class="fa-solid fa-location-dot mr-2"></i>Santo Domingo, R.D.</li></ul></div>
    </div>
    <div class="mt-8 max-w-3xl mx-auto">${avisoOficial('aviso-oficial-oscuro')}</div>
    <p class="mt-8 text-[11px] text-slate-400 leading-relaxed max-w-4xl mx-auto text-center" data-i18n="foot.legal"></p>
    <div class="mt-4 text-center text-xs text-slate-500">© ${new Date().getFullYear()} TramitaFácil RD${C.rnc ? ` · <a href="/datos-legales" class="underline hover:text-white">RNC ${esc(C.rnc)}</a>` : ''}. <span data-i18n="foot.derechos"></span>
      · <a href="/privacidad" class="underline hover:text-white" data-i18n="foot.privacidad"></a>
      · <a href="/terminos" class="underline hover:text-white" data-i18n="foot.terminos"></a></div>
    <div class="mt-3 text-center text-xs"><a href="/admin" class="foot-equipo inline-flex items-center gap-2 whitespace-nowrap text-slate-400 border border-slate-800 rounded-full px-3 py-2"><i class="fa-solid fa-lock" aria-hidden="true"></i><span data-i18n="foot.equipo"></span></a></div>
  </div>
</footer>
<a id="floatWa" href="#" target="_blank" rel="noopener" data-i18n-aria="a11y.wa" class="wa-pulse fixed bottom-5 right-5 z-50 w-14 h-14 rounded-full bg-emerald-500 hover:bg-emerald-600 text-white flex items-center justify-center text-3xl shadow-xl transition-transform hover:scale-110"><i class="fa-brands fa-whatsapp"></i></a>
<button id="toTop" data-i18n-aria="a11y.top" class="fixed bottom-24 right-6 z-50 w-10 h-10 rounded-full bg-domBlue text-white shadow-lg opacity-0 pointer-events-none transition-opacity hover:bg-domRed"><i class="fa-solid fa-arrow-up"></i></button>
<div id="toast" data-nosnippet role="status" aria-live="polite" class="toast"></div>
${ES_APP ? renderTabbar() : ''}`;
        const p = C.whatsapp;
        $$('[data-wa-display]').forEach(el => el.textContent = waTexto());
    }

    /** Partes del encabezado que dependen del idioma o del país. */
    function renderHeaderDinamico() {
        const P = tc('paises', state.pais);
        const flag = state.detalle && state.detalle !== 'DO' ? flagOf(state.detalle) : P.bandera;
        const name = state.detalle && state.detalle !== 'DO' && !['US', 'ES'].includes(state.detalle) ? countryName(state.detalle) : P.corto;
        if ($('paisBtnFlag')) { $('paisBtnFlag').textContent = flag; $('paisBtnName').textContent = name; }
        if ($('paisMenu')) {
            $('paisMenu').innerHTML = `<p class="px-3 pt-1 pb-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">${esc(t('nav.desde'))}</p>` +
                Object.keys(PAISES).map(k => { const Q = tc('paises', k); return `<button class="pais-opt" role="option" data-pais="${k}" aria-selected="${k === state.pais}"><span class="flag">${Q.bandera}</span><span><span class="block">${esc(Q.nombre)}</span><span class="block text-[10px] text-slate-400 font-medium">${esc(t('nav.precios', { sym: SYM[PAISES[k].moneda] }))}</span></span></button>`; }).join('') +
                `<a href="/diaspora" class="pais-opt text-domBlue"><span class="flag">🔎</span><span>${esc(t('nav.buscarpais'))}</span></a>`;
        }
        $$('[data-lang]').forEach(b => { const on = b.dataset.lang === state.lang; b.classList.toggle('is-active', on); b.setAttribute('aria-pressed', on); });
        if ($('footFlags')) $('footFlags').innerHTML = Object.keys(PAISES).map(k => `<button class="foot-flag ${k === state.pais ? 'is-active' : ''}" data-set-pais="${k}" title="${esc(tc('paises', k).nombre)}">${PAISES[k].bandera}</button>`).join('');
        const general = waLink(saludo());
        ['navWa', 'floatWa', 'footWa', 'tabWa'].forEach(id => { if ($(id)) $(id).href = general; });
        if ($('rdClock')) tickTopbar();
    }

    function initHeaderEventos() {
        // Las páginas con encabezado propio (p. ej. /abogados) no traen el menú de países ni el menú móvil: cada bloque es opcional.
        const btn = $('paisBtn'), menu = $('paisMenu');
        if (btn && menu) {
            const close = () => { menu.classList.add('hidden'); btn.setAttribute('aria-expanded', 'false'); };
            btn.addEventListener('click', e => { e.stopPropagation(); const open = menu.classList.toggle('hidden') === false; btn.setAttribute('aria-expanded', open); });
            document.addEventListener('click', e => { if (!menu.contains(e.target)) close(); });
            document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
            menu.addEventListener('click', e => { const b = e.target.closest('[data-pais]'); if (b) { setPais(b.dataset.pais, { toast: true }); close(); } });
        }

        document.addEventListener('click', e => {
            const l = e.target.closest('[data-lang]'); if (l) { setLang(l.dataset.lang); toast(t('toast.idioma')); return; }
            const p = e.target.closest('[data-set-pais]');
            if (p) { setPais(p.dataset.setPais, { toast: true }); if (IS_HOME) goTo('presencia'); }
        });

        const m = $('mobileMenu'), mb = $('mobileMenuBtn');
        if (m && mb) {
            const set = open => { m.classList.toggle('hidden', !open); mb.setAttribute('aria-expanded', open); mb.innerHTML = `<i class="fa-solid ${open ? 'fa-xmark' : 'fa-bars'}"></i>`; };
            mb.addEventListener('click', () => set(m.classList.contains('hidden')));
            m.addEventListener('click', e => { if (e.target.closest('a')) set(false); });
        }

        const bar = $('scrollProgress'), top = $('toTop'), h = document.documentElement;
        if (bar && top) {
            const onScroll = () => { const max = h.scrollHeight - h.clientHeight; bar.style.width = (max > 0 ? h.scrollTop / max * 100 : 0) + '%'; top.classList.toggle('show', h.scrollTop > 600); };
            window.addEventListener('scroll', onScroll, { passive: true }); onScroll();
            top.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
        }
    }

    // ---------------- animaciones comunes
    function observe(els, cb, opts) {
        if (!('IntersectionObserver' in window)) { els.forEach(e => cb(e)); return; }
        const io = new IntersectionObserver(es => es.forEach(en => { if (en.isIntersecting) { cb(en.target); io.unobserve(en.target); } }), opts);
        els.forEach(e => io.observe(e));
    }
    function reveal(root = document) {
        // excluye capas decorativas (p. ej. la cuadrícula del encabezado), que tienen su propia opacidad
        const secs = $$('main section > div', root).filter(el => !el.classList.contains('reveal') && !el.classList.contains('hero-grid') && !el.classList.contains('pointer-events-none'));
        secs.forEach(el => el.classList.add('reveal'));
        observe(secs, el => el.classList.add('is-visible'), { threshold: 0.06 });
    }

    /** Aviso discreto (una sola vez) para ver el sitio en el idioma del navegador. */
    function sugerirIdioma() {
        const nav = idiomaNavegador();
        if (nav === 'es' || store.get('tf_lang', null) || store.get('tf_lang_sugerido', false)) return;
        store.set('tf_lang_sugerido', true);
        const txt = { en: ['View this site in English?', 'Yes', 'No, thanks'], fr: ['Voir ce site en français ?', 'Oui', 'Non, merci'] }[nav];
        const el = document.createElement('div');
        el.className = 'lang-hint'; el.setAttribute('role', 'dialog'); el.lang = nav;
        el.setAttribute('data-nosnippet', '');   // que Google no lo tome como descripción del resultado
        el.innerHTML = `<span>🌐 ${txt[0]}</span><button data-lang="${nav}" class="lang-hint-yes">${txt[1]}</button><button class="lang-hint-no">${txt[2]}</button>`;
        el.addEventListener('click', e => { if (e.target.closest('button')) el.remove(); });
        document.body.appendChild(el);
        // Que no estorbe al llenar la solicitud: se esconde mientras el formulario está en pantalla y se va solo.
        const form = $('confirmar');
        if (form && 'IntersectionObserver' in window) {
            new IntersectionObserver(([e]) => el.classList.toggle('is-oculto', e.isIntersecting)).observe(form);
        }
        setTimeout(() => el.remove(), 15000);
    }

    /** Sello visual propio de una institución (no reproduce logos oficiales). */
    function instBadge(id, size = 'md') {
        const i = D.instituciones[id]; if (!i) return '';
        if (i.logo) return `<img src="${esc(i.logo)}" alt="${esc(i.nombre)}" class="inst-logo inst-${size}">`;
        return `<span class="inst-seal inst-${size} inst-${i.tipo}${i.sigla.length > 7 ? ' inst-long' : ''}" aria-hidden="true"><span>${esc(i.sigla)}</span></span>`;
    }

    // ============================================================
    // APP INSTALABLE (se instala desde el navegador en Android, iPhone y computadora)
    // ============================================================
    const ES_APP = matchMedia('(display-mode: standalone)').matches || matchMedia('(display-mode: minimal-ui)').matches || navigator.standalone === true;
    const ES_IOS = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    const ES_MOVIL = matchMedia('(pointer: coarse)').matches;
    let avisoInstalar = null;   // evento beforeinstallprompt (Android / Chrome / Edge)
    if (ES_APP) document.documentElement.classList.add('is-app');

    /** Barra de navegación inferior, como en una app (solo cuando se abre instalada). */
    function renderTabbar() {
        const tabs = [
            ['/', 'fa-house', 'tab.inicio', PAGE === 'home'],
            ['/servicios', 'fa-layer-group', 'tab.servicios', PAGE === 'servicios' || PAGE === 'servicio' || PAGE === 'cotizar'],
            ['/calculadora', 'fa-calculator', 'tab.calc', PAGE === 'calculadora'],
            ['/rastreo', 'fa-location-crosshairs', 'tab.rastrear', PAGE === 'rastreo']
        ];
        return `<nav id="tabbar" class="tabbar" data-i18n-aria="nav.menu">
            ${tabs.map(([href, ico, key, on]) => `<a href="${href}" class="tab ${on ? 'is-active' : ''}" ${on ? 'aria-current="page"' : ''}><i class="fa-solid ${ico}" aria-hidden="true"></i><span data-i18n="${key}"></span></a>`).join('')}
            <a id="tabWa" href="#" target="_blank" rel="noopener" class="tab tab-wa"><i class="fa-brands fa-whatsapp" aria-hidden="true"></i><span>WhatsApp</span></a>
        </nav>`;
    }

    const puedeInstalar = () => !ES_APP && (avisoInstalar || ES_IOS || ES_MOVIL);
    function mostrarBotonesInstalar() {
        if ($('instalarBtn')) $('instalarBtn').hidden = !(avisoInstalar && !ES_APP);
        if ($('instalarMenu')) $('instalarMenu').hidden = !puedeInstalar();
    }

    async function instalar() {
        if (avisoInstalar) {
            avisoInstalar.prompt();
            const r = await avisoInstalar.userChoice.catch(() => null);
            avisoInstalar = null; mostrarBotonesInstalar(); cerrarAvisoApp();
            if (r && r.outcome === 'accepted') toast(t('app.instalada'));
            return;
        }
        mostrarInstrucciones();
    }

    /** Hoja con los pasos para instalar cuando el navegador no tiene botón propio (iPhone, Firefox…). */
    function mostrarInstrucciones() {
        cerrarAvisoApp();
        $('appSheet')?.remove();
        const pasos = ES_IOS
            ? [['fa-arrow-up-from-bracket', 'app.ios.p1'], ['fa-square-plus', 'app.ios.p2'], ['fa-circle-check', 'app.ios.p3']]
            : [['fa-ellipsis-vertical', 'app.otro.p1'], ['fa-mobile-screen-button', 'app.otro.p2'], ['fa-circle-check', 'app.ios.p3']];
        const el = document.createElement('div');
        el.id = 'appSheet'; el.className = 'app-sheet';
        el.innerHTML = `<div class="app-sheet-fondo" data-cerrar></div>
            <div class="app-sheet-panel" role="dialog" aria-modal="true" aria-labelledby="appSheetT">
                <div class="flex items-center gap-3">
                    <img src="/assets/img/app/icon-192.png" alt="" class="app-sheet-ico">
                    <div><h2 id="appSheetT" class="font-extrabold text-slate-900" data-i18n="app.ios.t"></h2><p class="text-xs text-slate-500" data-i18n="app.hint.d"></p></div>
                </div>
                <ol class="app-pasos">${pasos.map(([ico, key], i) => `<li><span class="app-paso-n">${i + 1}</span><i class="fa-solid ${ico}" aria-hidden="true"></i><span data-i18n="${key}"></span></li>`).join('')}</ol>
                <button type="button" class="app-sheet-ok" data-cerrar data-i18n="app.entendido"></button>
            </div>`;
        applyI18n(el);
        el.addEventListener('click', e => { if (e.target.closest('[data-cerrar]')) el.remove(); });
        document.addEventListener('keydown', function esc(e) { if (e.key === 'Escape') { el.remove(); document.removeEventListener('keydown', esc); } });
        document.body.appendChild(el);
        el.querySelector('.app-sheet-ok').focus();
    }

    /** Aviso discreto en el teléfono (como mucho una vez cada 14 días). */
    function sugerirApp() {
        if (SIN_APP || ES_APP || !ES_MOVIL || !(avisoInstalar || ES_IOS) || $('appHint') || document.querySelector('.lang-hint')) return;
        if (Date.now() - store.get('tf_app_aviso', 0) < 14 * 864e5) return;
        store.set('tf_app_aviso', Date.now());
        const el = document.createElement('div');
        el.id = 'appHint'; el.className = 'app-hint'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-labelledby', 'appHintT');
        el.setAttribute('data-nosnippet', '');
        el.innerHTML = `<img src="/assets/img/app/icon-192.png" alt="" class="app-hint-ico">
            <div class="min-w-0 flex-1"><strong id="appHintT" class="block text-sm" data-i18n="app.hint.t"></strong><span class="block text-xs text-slate-300" data-i18n="app.hint.d"></span></div>
            <div class="flex flex-col gap-1.5"><button type="button" class="app-hint-si" data-instalar data-i18n="app.hint.si"></button><button type="button" class="app-hint-no" data-cerrar data-i18n="app.hint.no"></button></div>`;
        applyI18n(el);
        el.addEventListener('click', e => { if (e.target.closest('[data-instalar]')) instalar(); else if (e.target.closest('[data-cerrar]')) cerrarAvisoApp(); });
        document.body.appendChild(el);
    }
    const cerrarAvisoApp = () => $('appHint')?.remove();

    /** Registra el service worker y avisa cuando hay una versión nueva. */
    function iniciarApp() {
        window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); avisoInstalar = e; mostrarBotonesInstalar(); setTimeout(sugerirApp, 4000); });
        window.addEventListener('appinstalled', () => { avisoInstalar = null; mostrarBotonesInstalar(); cerrarAvisoApp(); toast(t('app.instalada')); });
        $('instalarBtn')?.addEventListener('click', instalar);
        $('instalarMenu')?.addEventListener('click', instalar);
        mostrarBotonesInstalar();
        if (ES_IOS) setTimeout(sugerirApp, 4000);
        if (ES_APP) {
            window.addEventListener('offline', () => toast(t('app.offline')));
            window.addEventListener('online', () => toast(t('app.online')));
        }

        document.addEventListener('click', e => { if (e.target.closest('[data-instalar-app]')) instalar(); });
        if (SIN_APP || !('serviceWorker' in navigator) || !location.protocol.startsWith('http')) return;
        // La versión nueva se instala sola y en silencio: se ve en la próxima página que se abra (sin avisos).
        // Se registra con calma (unos segundos después de abrir) para que la descarga en segundo plano
        // no le quite velocidad a la primera visita.
        const registrar = () => navigator.serviceWorker.register('sw.js').catch(() => { /* sin service worker: el sitio funciona igual */ });
        window.addEventListener('load', () => setTimeout(() => ('requestIdleCallback' in window ? requestIdleCallback(registrar, { timeout: 6000 }) : registrar()), 3500));
    }

    // ---------------- API pública
    /** Dirección oficial de un trámite: /servicios/<palabras>. La vieja (servicio?id=…) sigue redirigiendo. */
    const servUrl = k => (SERV[k] && SERV[k].slug) ? `/servicios/${SERV[k].slug}` : (k && SERV[k] ? `/servicio?id=${encodeURIComponent(k)}` : '/servicios');

    /** Enlace listo para el cliente: trámite + opciones + país/moneda; al abrirlo solo faltan sus datos. */
    const enlaceCliente = (k, { express = false, envio = false, modalidad = 'completo' } = {}) => {
        if (!k || !SERV[k]) return null;   // sin trámite elegido no hay enlace que mandar
        const q = new URLSearchParams();
        if (express) q.set('express', '1');
        if (envio) q.set('envio', '1');
        if (modalidad === 'asesoria') q.set('modalidad', 'asesoria');
        q.set('moneda', state.moneda); q.set('pais', state.pais);
        if (state.detalle) q.set('det', state.detalle);
        q.set('src', 'cotizacion');
        return `${location.origin}/cotizar/${SERV[k].slug}?${q}#datos`;   // abre en la cotización: solo faltan los datos personales
    };
    /** Aplica ?express=&envio=&moneda=&pais= de un enlace; devuelve lo leído (o null si no trae nada). */
    const leerEnlace = () => {
        const q = new URLSearchParams(location.search);
        if (!q.has('moneda') && !q.has('pais') && !q.has('express') && !q.has('envio') && !q.has('modalidad') && !q.has('modalidades')) return null;
        const pais = q.get('pais'), mon = q.get('moneda');
        if (pais && PAISES[pais]) setPais(pais, { keepMoneda: true, animate: false, detalle: q.get('det') || null });
        if (mon && ['DOP', 'USD', 'EUR'].includes(mon)) setMoneda(mon);
        return { express: q.get('express') === '1', envio: q.get('envio') === '1', modalidad: q.get('modalidad') === 'asesoria' ? 'asesoria' : 'completo', modalidades: (q.get('modalidades') || '').split(',').map(x => x === 'asesoria' ? 'asesoria' : 'completo') };
    };

    /** Precio de un trámite en DOP (igual que calculos.precio en el servidor):
     *  tasa + honorarios + ITBIS sobre los dos; Express y courier son cargos fijos aparte. */
    const normalizarModalidad = m => m === 'asesoria' ? 'asesoria' : 'completo';
    function precio(s, express, envio, modalidad = 'completo') {
        modalidad = normalizarModalidad(modalidad);
        const tax = modalidad === 'asesoria' ? 0 : (s.tax || 0);
        const base = tax + (s.fee || 0), itbis = Math.round(base * (C.itbis || 0)), final = base + itbis;
        const ex = express && modalidad === 'completo' && !s.digital ? (C.express_fee || 0) : 0;
        const en = envio && modalidad === 'completo' && !s.digital ? (C.delivery_fee || 0) : 0;
        const total = final + ex + en;
        // pago inicial (igual que calculos.anticipo): si la tasa es menor que los honorarios, se paga todo menos los honorarios
        // (tasa + ITBIS + extras) y los honorarios al terminar; si no, la mitad o la tasa, lo que sea más; y nunca menos que tasa + ITBIS
        const conHon = !s.digital && tax < (s.fee || 0);   // los servicios digitales (web, CV, Turnitin) quedan fuera
        let ini = conHon ? total - (s.fee || 0) : Math.max(total / 2, tax);
        ini = Math.min(Math.max(ini, total * 0.4), Math.max(total * 0.6, tax));   // entre 40 % y 60 %, salvo una tasa mayor
        if (!s.digital) ini = Math.max(ini, total - (s.fee || 0));   // siempre alcanza para la tasa oficial y el ITBIS completos (igual que calculos.anticipo)
        const hoy = Math.round(Math.min(total, ini));
        return { tax, fee: s.fee || 0, itbis, final, express: ex, envio: en, total, hoy, fin: total - hoy, modalidad };
    }
    /** Trámite sin precio publicado: el costo se determina por WhatsApp (data/catalogo.json → "por_whatsapp"). */
    const porWa = k => { const s = typeof k === 'string' ? SERV[k] : k; return !!(s && s.por_whatsapp); };
    /** «A determinar por WhatsApp» que lleva un abogado aliado (categoría «Legal con abogado»): solo esos muestran el aviso legal. */
    const conAbogado = k => { const s = typeof k === 'string' ? SERV[k] : k; return !!(s && s.por_whatsapp && s.category === 'legal_abogado'); };
    /** Los que se pueden cotizar y pedir en la página (todos menos los de «a determinar por WhatsApp»). */
    const cotizables = () => Object.keys(SERV).filter(k => !porWa(k));
    /** Precio corto para listas: «Desde RD$ …», o «A determinar por WhatsApp». */
    const precioTxt = k => porWa(k) ? t('precio.wa') : `${t('precio.desde')} ${money(precio(SERV[k], false, false).final)}`;
    /** Enlace de WhatsApp para consultar el costo de un trámite que se determina por WhatsApp. */
    const waConsulta = (id, modalidad = 'completo') => waLink(saludo(t('wa.legal.modalidad', { s: tc('servicios', id).title, modalidad: t('mod.' + normalizarModalidad(modalidad) + '.t') })));
    /** Varios trámites bajo un solo código. Express y courier se cobran UNA sola vez (en el primer trámite que no sea digital),
     *  igual que en el servidor. Cada pago inicial es el de su trámite; el ITBIS se muestra como un solo total. */
    const MAX_CESTA = 12, MAX_TIPOS = 6, MAX_PERSONAS = 6;   // trámites en total · distintos · personas por trámite (igual que el servidor)
    function cesta(ids, express, envio, modalidades = []) {
        const items = ids.filter(k => SERV[k]);
        const mods = items.map((k, i) => normalizarModalidad(modalidades[i]));
        const cargo = Math.max(0, items.findIndex((k, i) => !SERV[k].digital && mods[i] === 'completo'));
        const filas = items.map((k, i) => ({ k, s: SERV[k], modalidad: mods[i], pr: precio(SERV[k], !!express && i === cargo && mods[i] === 'completo', !!envio && i === cargo && mods[i] === 'completo', mods[i]) }));
        const suma = f => filas.reduce((a, x) => a + f(x.pr), 0);
        return { filas, tax: suma(p => p.tax), fee: suma(p => p.fee), itbis: suma(p => p.itbis), extras: suma(p => p.express + p.envio),
            total: suma(p => p.total), hoy: suma(p => p.hoy), fin: suma(p => p.fin) };
    }
    /** Enlace para el cliente con varios trámites: abre la portada con la calculadora cargada y el formulario a la vista. */
    const enlaceCesta = (ids, { express = false, envio = false, modalidades = [] } = {}) => {
        const validos = ids.filter(k => SERV[k]); if (!validos.length) return null;
        const q = new URLSearchParams({ cesta: validos.join(',') });
        if (express) q.set('express', '1');
        if (envio) q.set('envio', '1');
        if (modalidades.some(m => m === 'asesoria')) q.set('modalidades', modalidades.map(normalizarModalidad).join(','));
        q.set('moneda', state.moneda); q.set('pais', state.pais);
        if (state.detalle) q.set('det', state.detalle);
        q.set('src', 'cotizacion');
        return `${location.origin}/?${q}#solicitar`;
    };
    /** Compartir un trámite cotizado: en el teléfono abre el menú de compartir; en la computadora, WhatsApp con el enlace. */
    async function compartirTramite(titulo, url) {
        const texto = `${titulo}\n${url}`;
        try { if (navigator.share) { await navigator.share({ title: titulo, text: titulo, url }); return; } } catch (e) { if (e && e.name === 'AbortError') return; }
        window.open('https://wa.me/?text=' + encodeURIComponent(texto), '_blank', 'noopener');
    }
    window.TF = {
        precio, normalizarModalidad, compartirTramite, porWa, conAbogado, cotizables, precioTxt, waConsulta,
        otrasDivisas, evento, enlaceCliente, enlaceCesta, leerEnlace, cesta, MAX_CESTA, MAX_TIPOS, MAX_PERSONAS,
        D, C, PAISES, SERV, SYM, LANGS, RD_TZ, PAGE, IS_HOME, state, servUrl,
        $, $$, esc, store, restart, normal, goTo, homeLink, flagOf, countryName,
        t, tc, applyI18n, money, waLink, waTexto, avisoOficial, igUrl, tiempo, tiempoHtml, incluyeHtml, incluyeVariosHtml, saludo, lugar, toast, api, apiLista, contacto,
        setLang, setPais, setCountry, setMoneda, on, emit,
        fmtHora, offsetMin, abierto, observe, reveal, instBadge, ES_APP, instalar
    };

    /** Asistente de chat (Tramy): en escritorio se descarga cuando el navegador está libre; en el celular
        solo cuando el cliente lo pide (menu «Asistente virtual» o enlace #chat), para no frenar la carga. */
    if (!/^\/(admin|promo)/.test(location.pathname)) {
        let chatPedido = false;
        const cargarChat = () => {
            if (chatPedido) return; chatPedido = true;
            const s = document.createElement('script'); s.src = '/assets/js/chat.js?v=1f5b5bd7'; s.defer = true; document.head.appendChild(s);
        };
        const abrirAsistente = () => {
            cargarChat();
            let intentos = 0;
            const esperar = () => {
                if (window.TF_CHAT) window.TF_CHAT.abrir();
                else if (++intentos < 50) setTimeout(esperar, 100);
            };
            esperar();
        };
        document.addEventListener('click', e => {
            const a = e.target.closest && e.target.closest('a[href$="#chat"], a[href$="#asistente"]');
            if (!a) return;
            e.preventDefault();
            const menu = $('mobileMenu'); if (menu) menu.classList.add('hidden');
            abrirAsistente();
        });
        if (location.hash === '#chat' || location.hash === '#asistente') abrirAsistente();
        else {
            let hayChat = false; try { hayChat = !!sessionStorage.getItem('tf_chat_v1'); } catch (e) { /* sin almacenamiento */ }
            if (hayChat) cargarChat();   // conversación en curso: vuelve enseguida al cambiar de página
            else if (!matchMedia('(max-width: 767px)').matches) window.addEventListener('load', () => ('requestIdleCallback' in window ? requestIdleCallback(cargarChat, { timeout: 2500 }) : setTimeout(cargarChat, 1200)));
            else {   // celular: botón redondo liviano, sin descargar el chat; al tocarlo se baja chat.js (que quita este botón y pone el suyo)
                const lite = document.createElement('button');
                lite.type = 'button'; lite.id = 'tfChatLite'; lite.className = 'tfc-btn';
                lite.setAttribute('data-i18n-aria', 'm.asistente'); lite.setAttribute('aria-label', t('m.asistente'));
                lite.innerHTML = `<span class="tfc-av" aria-hidden="true">TF</span><span class="tfc-btn-txt" data-i18n="m.asistente">${esc(t('m.asistente'))}</span>`;
                lite.addEventListener('click', abrirAsistente);
                const poner = () => document.body.appendChild(lite);
                if (document.body) poner(); else document.addEventListener('DOMContentLoaded', poner);
            }
        }
    }

    /** Cambio de página rápido: al pasar el dedo o el mouse sobre un enlace, la página siguiente se prepara antes del clic
        (Chrome/Edge la dejan lista con Speculation Rules; los demás la descargan con prefetch). Sin animación de transición. */
    function precargarPaginas() {
        const internas = a => {
            if (!a || a.target === '_blank' || a.hasAttribute('download')) return null;
            const url = new URL(a.href, location.href);
            if (url.origin !== location.origin || !/^\/(servicios|servicio|instituciones|diaspora|rastreo|preguntas|calculadora)?$/.test(url.pathname) || /admin/.test(url.pathname)) return null;
            if (url.pathname === location.pathname && url.hash) return null;
            return url;
        };
        if (window.HTMLScriptElement && HTMLScriptElement.supports && HTMLScriptElement.supports('speculationrules')) {
            const reglas = document.createElement('script');
            reglas.type = 'speculationrules';
            reglas.textContent = JSON.stringify({
                prerender: [{ where: { and: [{ href_matches: '/*' }, { not: { href_matches: '/admin*' } }, { not: { href_matches: '/api/*' } }] }, eagerness: 'moderate' }],
                prefetch: [{ where: { and: [{ href_matches: '/*' }, { not: { href_matches: '/admin*' } }, { not: { href_matches: '/api/*' } }, { not: { href_matches: '/assets/*' } }] }, eagerness: 'conservative' }]
            });
            document.head.appendChild(reglas);
        } else {
            const hechas = new Set();
            const precargar = e => {
                const url = internas(e.target.closest && e.target.closest('a[href]'));
                if (!url || hechas.has(url.pathname + url.search)) return;
                hechas.add(url.pathname + url.search);
                const l = document.createElement('link'); l.rel = 'prefetch'; l.href = url.href; document.head.appendChild(l);
            };
            ['pointerover', 'touchstart', 'focusin'].forEach(ev => document.addEventListener(ev, precargar, { passive: true }));
        }
    }

    /** En el site aparte de abogados, el encabezado y el pie son los mismos del sitio principal: sus enlaces
        (/servicios, /nosotros…) van al dominio principal, no a páginas que aquí no existen. «Abogados» vuelve a la portada de este site. */
    function enlacesAlPrincipal() {
        const base = String(C.sitio || '').replace(/\/$/, '');
        if (!base) return;
        ['tf-header', 'tf-footer'].forEach(id => {
            const host = $(id); if (!host) return;
            host.querySelectorAll('a[href]').forEach(a => {
                const h = a.getAttribute('href');
                if (!h || !h.startsWith('/') || h.startsWith('//') || a.dataset.i18n === 'nav.abogados') return;
                a.setAttribute('href', base + h);
            });
        });
    }

    // Se dibuja de inmediato (el script va al final del body) para que la página pueda usar los elementos.
    renderHeader();
    renderFooter();
    if (EN_SITIO_ABOGADOS) {
        enlacesAlPrincipal();
        // El encabezado vuelve a dibujarse parcialmente al cambiar el país o el idioma: se corrigen también esos enlaces nuevos.
        ['tf-header', 'tf-footer'].forEach(id => { const h = $(id); if (h) new MutationObserver(enlacesAlPrincipal).observe(h, { childList: true, subtree: true }); });
    }
    // ---------------- guías: el precio en la moneda del cliente (la misma del resto del sitio, se recuerda)
    // Las guías llevan escrito en el HTML el precio en pesos (para Google y para quien no tiene JavaScript);
    // aquí se pasa a la moneda elegida y se muestran las otras dos al lado, igual que en la página de cada trámite.
    if (PAGE.startsWith('guia-') || ['planes', 'para-tu-familia'].includes(PAGE)) {   // guías, planes y «para tu familia»
        const pintarGuia = () => {
            document.querySelectorAll('[data-dop][data-sel]').forEach(el => {
                const dop = parseFloat(el.dataset.dop);
                if (dop > 0 && state.rates[state.moneda]) el.textContent = money(dop, state.moneda);
            });
            document.querySelectorAll('[data-dop-otras]').forEach(el => {
                const dop = parseFloat(el.dataset.dopOtras);
                if (dop > 0 && state.rates[state.moneda]) el.innerHTML = otrasDivisas(dop);
            });
            document.querySelectorAll('.serv-mon').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.cur === state.moneda)));
        };
        document.addEventListener('click', e => {
            const b = e.target.closest && e.target.closest('.serv-mon');
            if (b && b.dataset.cur) setMoneda(b.dataset.cur);
        });
        on('moneda', pintarGuia);
        on('pais', pintarGuia);   // al cambiar de país (encabezado «Estoy en») también cambia la moneda
        document.addEventListener('DOMContentLoaded', pintarGuia);
    }
    applyI18n();
    renderHeaderDinamico();
    initHeaderEventos();
    iniciarApp();
    setInterval(tickTopbar, 15000);
    document.addEventListener('DOMContentLoaded', () => { reveal(); detectarApi(); setTimeout(sugerirIdioma, 1200); });
    precargarPaginas();
})();
