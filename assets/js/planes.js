/* Planes por situación (/planes), «para tu familia» (/para-tu-familia) y aliados (/aliados).
   Las tarjetas y los precios ya vienen escritos en el HTML (Google y quien no corre JavaScript los ven);
   aquí solo vive el formulario de aliados, que arma el mensaje y abre WhatsApp. No guarda nada. */
(function () {
    'use strict';
    const form = document.getElementById('aliForm');
    if (!form) return;
    const $ = id => document.getElementById(id);
    const limpiar = t => String(t || '').replace(/\s+/g, ' ').trim();
    const numeroWa = () => String(((window.TF_DATA || {}).config || {}).whatsapp || '').replace(/\D/g, '');

    form.addEventListener('submit', e => {
        e.preventDefault();
        const empresa = limpiar($('aliEmpresa').value), tipo = $('aliTipo').value, nombre = limpiar($('aliNombre').value);
        const falta = [['aliEmpresa', empresa], ['aliTipo', tipo], ['aliNombre', nombre]].filter(([, v]) => !v);
        ['aliEmpresa', 'aliTipo', 'aliNombre'].forEach(id => $(id).classList.remove('is-invalid'));
        const err = $('aliError');
        if (falta.length) {
            falta.forEach(([id]) => $(id).classList.add('is-invalid'));
            err.textContent = 'Completa el nombre del despacho, el tipo de negocio y tu nombre.'; err.hidden = false;
            $(falta[0][0]).focus();
            return;
        }
        err.hidden = true;
        const ciudad = limpiar($('aliCiudad').value), volumen = $('aliVolumen').value, asunto = limpiar($('aliAsunto').value), extra = limpiar($('aliMensaje').value);
        const partes = [`Hola, soy ${nombre} de ${empresa} (${tipo.toLowerCase()}${ciudad ? ', ' + ciudad : ''}).`,
            'Mis clientes necesitan documentos de República Dominicana y quiero conocer las condiciones para trabajar con TramitaFácil RD como aliado.'];
        if (volumen) partes.push(`Calculo unos ${volumen.toLowerCase()} documentos al mes.`);
        if (asunto) partes.push(`Los que más piden: ${asunto}.`);
        if (extra) partes.push(extra);
        const url = `https://api.whatsapp.com/send?phone=${numeroWa()}&text=${encodeURIComponent(partes.join(' '))}`;
        try { (window.dataLayer = window.dataLayer || []).push({ event: 'clic_aliado', pagina: location.pathname, tipo: tipo.slice(0, 40) }); } catch (x) { /* sin medición */ }
        window.open(url, '_blank', 'noopener');
    });
})();
