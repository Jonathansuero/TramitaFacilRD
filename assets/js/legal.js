/* Páginas legales (términos y privacidad): las secciones aparecen una tras otra al bajar,
   y el índice marca en cuál vas. Sin este script la página se lee completa igual. */
(function () {
    'use strict';
    var cards = Array.prototype.slice.call(document.querySelectorAll('.legal-card'));
    var links = Array.prototype.slice.call(document.querySelectorAll('.legal-nav a[data-sec]'));
    if (!cards.length) return;
    var quiet = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // 1) aparición en secuencia
    function showAll() { cards.forEach(function (c) { c.classList.add('is-in'); }); }
    if (!('IntersectionObserver' in window) || quiet) {
        showAll();
    } else {
        var pend = [], timer = null;
        var flush = function () {
            var c = pend.shift();
            if (c) c.classList.add('is-in');
            timer = pend.length ? setTimeout(flush, 110) : null;   // si entran varias a la vez, una detrás de otra
        };
        var io = new IntersectionObserver(function (es) {
            es.filter(function (e) { return e.isIntersecting; })
              .sort(function (a, b) { return a.boundingClientRect.top - b.boundingClientRect.top; })
              .forEach(function (e) { pend.push(e.target); io.unobserve(e.target); });
            if (pend.length && !timer) flush();
        }, { rootMargin: '0px 0px -10% 0px', threshold: 0.08 });
        cards.forEach(function (c) { io.observe(c); });
    }

    // 2) índice que sigue la lectura
    var current = null;
    function setActive(id) {
        if (id === current) return;
        current = id;
        links.forEach(function (a) {
            var on = a.getAttribute('data-sec') === id;
            a.classList.toggle('is-active', on);
            if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
            if (on) {
                var nav = a.closest('.legal-nav');
                if (nav && nav.scrollWidth > nav.clientWidth) {            // tira horizontal en teléfono
                    nav.scrollTo({ left: a.offsetLeft - nav.clientWidth / 2 + a.clientWidth / 2, behavior: quiet ? 'auto' : 'smooth' });
                }
            }
        });
        cards.forEach(function (c) { c.classList.toggle('is-current', c.id === id); });
    }
    var ticking = false;
    function onScroll() {
        if (ticking) return; ticking = true;
        requestAnimationFrame(function () {
            ticking = false;
            var line = window.innerHeight * 0.32, pick = null;
            cards.forEach(function (c) { if (c.getBoundingClientRect().top <= line) pick = c.id; });
            var h = document.documentElement;
            if (h.scrollTop + window.innerHeight >= h.scrollHeight - 4) pick = cards[cards.length - 1].id;   // llegaste al final
            setActive(pick);
        });
    }
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    onScroll();
})();
