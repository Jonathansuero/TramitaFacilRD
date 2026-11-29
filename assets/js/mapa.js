/* ==========================================================
   TramitaFácil RD — mapa real de la portada
   Contornos reales (assets/js/mapa-data.js). Por defecto: República Dominicana sombreada
   (Haití queda sin sombrear). Al elegir otro país, el mapa se acerca y sombrea ese país.
   window.TF_MAPA_UI.mostrar(pais) lo llama script.js.
   ========================================================== */
(function () {
    'use strict';
    const M = window.TF_MAPA, svg = document.getElementById('mapa');
    if (!M || !svg) return;
    const NS = 'http://www.w3.org/2000/svg', VW = 600, VH = 340, R = M.W / (2 * Math.PI);
    const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Mercator (misma proyección con la que se generaron los contornos)
    const px = lng => R * lng * Math.PI / 180;
    const py = lat => -R * Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));

    // 214 República Dominicana · 840 EE.UU. · 724 España · 124 Canadá · 380 Italia · 630 Puerto Rico · 756 Suiza · 332 Haití
    // Europa (se sombrea suave); España, Francia e Italia se sombrean fuerte y por separado
    const EUROPA = ['008','020','040','112','056','070','100','191','196','203','208','233','246','276','300','348','352','372','428','438','440','442','470','498','492','499','528','807','578','616','620','642','688','703','705','752','756','804','826'];
    const VISTAS = {
        rd:    { b: [-95, 9, 20, 53],           on: ['214'], ruta: null },
        us:    { b: [-87, 16, -65, 44.5],       on: ['840'], ruta: 'ruta-us' },
        es:    { b: [-77, 14, 19, 52],          on: ['724', '250', '380'], eu: EUROPA, ruta: 'ruta-es' },
        mundo: { b: [-95, 9, 20, 53],           on: ['124', '380', '630', '756'], todos: 'is-todos', ruta: 'ruta-mundo' },
        ext:   { b: [-95, 9, 20, 53],           on: ['214'], todos: 'is-todos-suave', ruta: 'ruta-ext' }
    };
    const SD = [18.4861, -69.9312];
    const DESTINO = { 'ruta-us': [40.71, -74.0], 'ruta-es': [40.42, -3.70], 'ruta-mundo': [43.65, -79.38], 'ruta-ext': [26, -42] };

    function vistaDe(b) {
        const x0 = px(b[0]), x1 = px(b[2]), y0 = py(b[3]), y1 = py(b[1]);
        const s = Math.min(VW / (x1 - x0), VH / (y1 - y0)) * 0.9;
        return { s, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
    }
    const geo = document.getElementById('geo'), paths = {};
    for (const id in M.paths) {
        const p = document.createElementNS(NS, 'path');
        p.setAttribute('d', M.paths[id]); p.setAttribute('class', 'geo-pais'); p.dataset.id = id;
        geo.appendChild(p); paths[id] = p;
    }
    if (paths['332']) paths['332'].classList.add('geo-haiti');   // Haití: tierra normal, nunca sombreada

    const pts = [...svg.querySelectorAll('.gpt')].map(g => ({ g, x: px(+g.dataset.lng), y: py(+g.dataset.lat) }));
    const rutas = Object.keys(DESTINO).map(id => ({ el: document.getElementById(id), id, a: [px(SD[1]), py(SD[0])], b: [px(DESTINO[id][1]), py(DESTINO[id][0])] }));
    const avion = document.getElementById('avion');
    let cur = vistaDe(VISTAS.rd.b), rutaActiva = null, raf = 0, planeRaf = 0;

    function pintar(v) {
        const tx = VW / 2 - v.s * v.cx, ty = VH / 2 - v.s * v.cy;
        geo.setAttribute('transform', `translate(${tx.toFixed(2)} ${ty.toFixed(2)}) scale(${v.s.toFixed(4)})`);
        pts.forEach(o => o.g.setAttribute('transform', `translate(${(o.x * v.s + tx).toFixed(1)} ${(o.y * v.s + ty).toFixed(1)})`));
        rutas.forEach(r => {
            const x1 = r.a[0] * v.s + tx, y1 = r.a[1] * v.s + ty, x2 = r.b[0] * v.s + tx, y2 = r.b[1] * v.s + ty;
            const mx = (x1 + x2) / 2, my = (y1 + y2) / 2, dx = x2 - x1, dy = y2 - y1, len = Math.hypot(dx, dy) || 1;
            const k = Math.min(0.28 * len, 70);
            r.el.setAttribute('d', `M${x1.toFixed(1)} ${y1.toFixed(1)} Q${(mx + dy / len * -k).toFixed(1)} ${(my + dx / len * k).toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}`);
        });
    }
    function volar(t) {
        const r = rutas.find(x => x.id === rutaActiva);
        if (!r || reduce) { avion.style.display = 'none'; return; }
        const L = r.el.getTotalLength(), p = r.el.getPointAtLength(L * ((t % 3200) / 3200));
        avion.setAttribute('cx', p.x); avion.setAttribute('cy', p.y); avion.style.display = '';
        planeRaf = requestAnimationFrame(volar);
    }
    function ir(v) {
        cancelAnimationFrame(raf);
        if (reduce) { cur = v; pintar(v); return; }
        const a = { ...cur }, t0 = performance.now(), D = 700;
        const step = now => {
            let k = Math.min(1, (now - t0) / D); k = 1 - Math.pow(1 - k, 3);
            // el zoom se interpola en escala logarítmica para que no "salte"
            const s = Math.exp(Math.log(a.s) + (Math.log(v.s) - Math.log(a.s)) * k);
            cur = { s, cx: a.cx + (v.cx - a.cx) * k, cy: a.cy + (v.cy - a.cy) * k };
            pintar(cur);
            if (k < 1) raf = requestAnimationFrame(step);
        };
        raf = requestAnimationFrame(step);
    }
    function mostrar(pais) {
        const V = VISTAS[pais] || VISTAS.rd;
        Object.values(paths).forEach(p => { p.classList.remove('is-on', 'is-hq', 'is-eu', 'is-todos', 'is-todos-suave'); if (V.todos) p.classList.add(V.todos); });
        (V.eu || []).forEach(id => paths[id] && paths[id].classList.add('is-eu'));
        V.on.forEach(id => paths[id] && paths[id].classList.add('is-on'));
        if (!V.on.includes('214') && paths['214']) paths['214'].classList.add('is-hq');   // RD siempre se distingue como casa
        rutaActiva = V.ruta;
        cancelAnimationFrame(planeRaf); volar(0);
        svg.querySelector('#mapaTitulo').textContent = pais === 'rd' ? 'Mapa de la República Dominicana' : 'Mapa: República Dominicana y ' + ({ us: 'Estados Unidos', es: 'Europa (España, Francia e Italia)', mundo: 'el mundo', ext: 'el exterior' }[pais] || '');
        const mar = document.getElementById('mapaMar'); if (mar) mar.style.display = (pais === 'es' || pais === 'ext' || pais === 'mundo') ? '' : 'none';
        ir(vistaDe(V.b));
    }
    pintar(cur);
    window.TF_MAPA_UI = { mostrar };
})();
