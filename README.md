# TramitaFácil RD — Sitio web v3

Gestoría digital dominicana para **quienes viven en RD**, **dominicanos en EE.UU.**, **dominicanos en España y Europa** y **extranjeros**.

## App instalable (Android, iPhone y computadora)

El sitio se instala como una app desde el navegador, sin Play Store ni App Store:

| Qué | Cómo funciona |
|---|---|
| **Instalar** | Android / Chrome / Edge: botón **"Instalar app"** (encabezado y menú) y un aviso en el teléfono. iPhone: el aviso muestra los pasos (Compartir → *Agregar a inicio*). |
| **Modo app** | Al abrirla desde el ícono se ve a pantalla completa con una **barra inferior**: Inicio, Servicios, Cotizar, Rastrear y WhatsApp. Al mantener presionado el ícono aparecen accesos directos a Calculadoras, Rastrear e Iniciar trámite. |
| **Sin internet** | Las páginas, el catálogo y las calculadoras funcionan sin conexión (`sw.js`). Si se pide algo no guardado, aparece `offline.html`. Solicitudes y rastreo (`/api/`) siempre van en vivo. |
| **Actualizaciones** | `python manage.py build` pone una versión nueva en `sw.js`; los teléfonos muestran **"Hay una versión nueva · Actualizar"**. |

Archivos: `site.webmanifest`, `sw.js`, `offline.html`, `assets/img/app/` (íconos 192/512, adaptables y de iPhone).
**Requisito:** el sitio debe estar publicado con **HTTPS** (o en `localhost` para pruebas); sin HTTPS los navegadores no permiten instalarlo.

## Novedades v3

| Área | Qué hace |
|---|---|
| **Idiomas ES · EN · FR** | Selector siempre visible arriba (barra azul) y en el pie. Traduce toda la interfaz, los 39 servicios, requisitos, instituciones, países y preguntas frecuentes. El sitio abre en español; si el navegador del visitante está en inglés o francés, se le sugiere cambiar con un aviso discreto. Los mensajes de WhatsApp salen en el idioma elegido. |
| **4 páginas conectadas** | `index.html` (portada), `/servicio?id=…` (una página por cada trámite: cómo funciona, requisitos, institución, precio con Express/envío, compartir, relacionados), `/instituciones` (directorio con filtro y panel de detalle) y `/diaspora` (guía por país). Todo enlaza entre sí: tarjeta → página del servicio → institución → otros trámites → solicitud con el trámite ya elegido. |
| **Instituciones** | Muro de 23 entidades (14 públicas, 5 privadas, 4 internacionales) con sellos de diseño propio por siglas y enlace a sus trámites. Cada servicio muestra ante qué entidad se gestiona. |
| **Dominicanos en cualquier país** | Mensaje en la barra superior, sección con banderas en movimiento y buscador de país, nuevo perfil "🌐 Mundo" en el selector, y página de diáspora con: hora local vs RD, barra de 24 h con el horario de atención en la hora del visitante, moneda, trámites más pedidos y guía de 4 pasos. 31 países listados (agregar más en `paises_mundo`). |

### Sobre los logos oficiales
Los sellos de las instituciones son de diseño propio (siglas + nombre) y **no reproducen logos oficiales**. Usar emblemas del Estado sin autorización puede interpretarse como afiliación oficial, que el aviso legal descarta. Si alguna entidad o empresa privada te autoriza por escrito a usar su logo, agrégalo en `data/catalogo.json` → `instituciones.<id>.logo` (ruta a la imagen) y el sitio lo mostrará automáticamente.

### Traducciones
- Textos en `data/i18n.json` (`ui`: `[español, inglés, francés]`; `contenido`: servicios, países, etc.).
- `python manage.py i18n` avisa si falta alguna traducción o si una página usa un texto que no existe.
- Un trámite con `"por_whatsapp": true` (y `tax`/`fee` en 0) no publica precio: muestra «A determinar por WhatsApp», lleva al cliente a WhatsApp y no entra en la calculadora, el formulario ni la cotización en PDF. El aviso de «abogado aliado» (ficha, chat, mensajes y imagen) solo sale si además su categoría es `legal_abogado`; los demás (antecedentes penales, actas, retorno definitivo…) son trámites de gestoría que solo cambian el precio por «A determinar por WhatsApp». Así están los de la categoría «Legal con abogado».
- Si agregas un servicio en `catalogo.json`, agrega su traducción en `i18n.json` → `contenido.en.servicios` y `contenido.fr.servicios`; mientras tanto se muestra en español.

## Novedades v2

| Área | Mejora |
|---|---|
| **Selector de país** | “Estoy en: 🇩🇴 / 🇺🇸 / 🇪🇸 / 🌍” en la barra de navegación, en el hero, en el mapa y en el pie. Al elegir, toda la página se adapta: moneda (RD$/US$/€), mensaje del hero, trámites recomendados, orden de preguntas frecuentes y saludo de WhatsApp. Se recuerda en el dispositivo y se detecta automáticamente por zona horaria. |
| **“Atendemos donde estés”** | Mapa interactivo (rutas animadas RD ↔ EE.UU. ↔ España), panel con beneficios por país, relojes en vivo de Santo Domingo, Nueva York/Miami y Madrid con la diferencia horaria, e indicador de oficina abierta/cerrada. |
| **Extranjeros** | Perfil propio con texto en inglés y botón “Message us in English”. |
| **Catálogo** | Los 39 servicios en tarjetas filtrables por área, por país y por texto; cada tarjeta lleva a Cotizar o a Requisitos. |
| **Navegación interna** | Todo redirige dentro de la página: tarjetas → cotizador, asistente → requisitos, checklist completo → solicitud, solicitud → rastreo. Enlaces directos para compartir: `#cotizar=apostilla_documentos`, `#requisitos=poderes_especiales`, `#pais=us`. |
| **Solicitud en línea** | Formulario que guarda la solicitud (con Python) y entrega un **código de seguimiento real** (p. ej. `RD-7KQ4MX`); sin servidor, envía todo por WhatsApp. |
| **Rastreo** | Lee la base de datos real; muestra solo nombre + inicial del cliente. |
| **Rendimiento** | Tailwind compilado (sin el CDN de desarrollo), SEO (Open Graph, datos estructurados, sitemap, robots), accesibilidad (teclado, `aria`, contraste, reducción de movimiento). |
| **Correcciones** | Pestañas de requisitos rotas (comillas escapadas), dos números de WhatsApp distintos, funciones duplicadas en `script.js`, recargo de envío que salía en 400 en vez de 600, página que saltaba al cargar. |

## Estructura

```
index.html                 Página
assets/css/styles.css      Estilos propios
assets/css/tailwind.css    Tailwind compilado (generado)
assets/css/tailwind.src.css  Fuente de Tailwind (colores de marca)
assets/js/core.js          Base común: idioma, país, encabezado, pie, WhatsApp
assets/js/script.js        Portada
assets/js/servicio.js      Página de cada servicio
assets/js/instituciones.js Directorio de instituciones
assets/js/diaspora.js      Guía para la diáspora
/servicio · /instituciones · /diaspora
/calculadora           Calculadora desglosada + IPI + traspaso vehicular (/calculadora?s=<servicio>)
/rastreo               Rastreo de expedientes (/rastreo?c=RD-XXXX)
/preguntas             Preguntas frecuentes
site.webmanifest           Datos de la app instalable (nombre, íconos, accesos directos)
sw.js                      Service worker: modo sin conexión y actualizaciones de la app
offline.html               Página que se muestra sin internet
assets/js/cotizador.js     Calculadora desglosada (la usan la portada y /calculadora)
assets/js/calculadora.js   Pestaña de calculadoras (IPI y traspaso)
assets/js/rastreo.js       Lógica del rastreo
assets/js/preguntas.js     Lógica de las preguntas frecuentes
assets/js/data.js          Datos para el navegador (generado desde data/catalogo.json)
assets/img/favicon.svg
data/catalogo.json         ★ ÚNICA fuente de precios, servicios, requisitos, FAQ, países e instituciones
data/i18n.json             Traducciones (español, inglés, francés)
traducciones.py            Verificación de traducciones
app.py                     Servidor web + API (Flask)
calculos.py                Cotizaciones, IPI, traspaso, códigos de seguimiento
manage.py                  Herramientas de administración (consola)
tests/test_app.py          Pruebas automáticas
tools/build-css.mjs        Compila Tailwind
```

## Dos formas de usarlo

**1. Sitio estático (Netlify, GitHub Pages, Hostinger…)** — sube los 4 `.html`, `assets/`, `site.webmanifest`, `robots.txt` y `sitemap.xml`. Todo funciona; las solicitudes se envían por WhatsApp y el rastreo usa los códigos de demostración.

**2. Con Python (Render, Railway, PythonAnywhere, un VPS)** — activa solicitudes con código, rastreo real, tasas de cambio en vivo y aviso por correo:

```bash
pip install -r requirements.txt
python app.py                      # http://localhost:5000
# producción:
gunicorn app:app --bind 0.0.0.0:$PORT
```

**En tu propia computadora (uso interno)** — doble clic en `INICIAR-WINDOWS.bat` o `INICIAR-MAC.command` (o `python3 iniciar_local.py`). Instala Flask la primera vez, pide la contraseña del panel y abre `http://127.0.0.1:8000`. Detalles en `LEEME-PRIMERO.txt`.

**VPS con Ubuntu (Hostinger u otro) en un solo paso** — instala la página, Nginx, HTTPS, firewall, respaldos diarios y el comando `tramita`:

```bash
git clone https://github.com/Jonathansuero/TramitaFacilRD.git /opt/tramitafacil
cd /opt/tramitafacil && bash tools/instalar_vps.sh tudominio.com tucorreo@ejemplo.com
tramita ayuda
```

**Panel de administración** (`/admin`, solo con el servidor): ver solicitudes, mover el seguimiento paso a paso, crear expedientes para clientes de WhatsApp, avisarles por WhatsApp y descargar Excel. El instalador muestra la contraseña inicial; se cambia con `tramita clave`.

## Tareas del día a día

```bash
python manage.py solicitudes                         # ver últimas solicitudes
python manage.py estado RD-7KQ4MX 3 "Depositado en la DGM"   # el cliente lo ve al rastrear
python manage.py exportar solicitudes.csv           # abrir en Excel
python manage.py precio residencia_dominicana --tasa 15500 --honorario 10000
python manage.py build                              # tras editar catalogo.json o i18n.json (regenera data.js y sitemap.xml)
python manage.py i18n                               # verifica las traducciones
python -m pytest -q                                 # pruebas
```

Pasos del rastreo: 1 Recibido · 2 Verificado · 3 En Entidad · 4 Listo.

## Visibilidad en asistentes de IA (GEO)

ChatGPT, Claude, Perplexity y Gemini leen la página **sin ejecutar JavaScript**: lo que debe poder citarse tiene que venir
escrito en el HTML que sale del servidor.

- **`robots.txt`**: nombra a los buscadores de IA para dejarlos pasar. Cada grupo repite `Disallow: /api/` y `/admin`,
  porque un bot con su propio grupo ignora el grupo `*`. Si agregas un bot, repite esas dos líneas.
- **`/llms.txt`** (app.py → `llms_txt`): se arma solo con el catálogo y las guías (el título sale del `<h1>` de cada guía).
  No lleva precios. Los textos fijos (quiénes somos, límites, cómo funciona) están en esa función: si cambia el horario
  o algún compromiso del sitio, se cambia ahí.
- **«En resumen» de cada trámite** (app.py → `_resumen_servicio`): precio con su desglose, qué incluye, dónde se gestiona.
  Sale de `tax`, `fee`, `incluye` e `inst` del catálogo (con los cambios del panel), así que no hay que escribirlo aparte.
- **Datos estructurados**: la empresa tiene un solo `@id` (`/#organizacion`, app.py → `_org_ref` y `_org_completa`) y todas
  las páginas apuntan a él. **No agregues JSON-LD desde JavaScript**: duplicaría la ficha de la empresa o el `FAQPage`
  (hay una prueba que lo vigila).
- Una guía nueva: el archivo, su línea en `GUIAS` (con la fecha) y la misma fecha escrita en «Última actualización»
  (otra prueba comprueba que coincidan).

## Si agregas clases de Tailwind nuevas

```bash
npm i -D tailwindcss@4 && node tools/build-css.mjs
# o con el CLI oficial:
npx @tailwindcss/cli -i assets/css/tailwind.src.css -o assets/css/tailwind.css --minify
```

## Pendiente de confirmar antes de publicar

- `config.horario` en `data/catalogo.json` (puse L–V 8:00–18:00 y sábado 9:00–13:00 como ejemplo).
- Que atienden en inglés y francés (el sitio ya lo ofrece).
- Revisión de las traducciones al inglés y francés por un hablante nativo antes de publicar.
- Requisitos nuevos: *Poder desde el exterior* y *Soltería JCE*.
- Dominio configurado: `tramitafacilrd.com` (`config.sitio`). Direcciones limpias sin `.html`; los enlaces viejos `.html` redirigen solos.
- Etiqueta de Google (GTM-PTD3KJ4Q, una sola por página) va justo después de `<head>` en todas las páginas públicas (no en el panel).
- Tasas de respaldo USD/EUR (`config.tasas_respaldo`).

## Instalar en un VPS que ya usa Docker (nginx-proxy + acme-companion)
Si el servidor ya tiene otras aplicaciones con nginx-proxy, no uses `instalar_vps.sh` (chocaría con los puertos 80/443).
Usa la versión Docker, que agrega TramitaFácil como un contenedor más y nginx-proxy le pone el dominio y el HTTPS:
```
curl -fsSL https://raw.githubusercontent.com/Jonathansuero/TramitaFacilRD/main/tools/instalar_docker.sh | bash
```
Después: `tramita actualizar`, `tramita clave`, `tramita respaldo`, `tramita logs`.
