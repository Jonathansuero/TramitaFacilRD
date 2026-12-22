#!/usr/bin/env bash
# Activa en el servidor el site aparte abogados.<tu-dominio> (por ejemplo abogados.tramitafacilrd.com).
# Solo para servidores con Nginx propio (instalar_vps.sh). Con Docker (instalar_docker.sh) basta con: tramita actualizar
#
# Antes de correrlo:
#   1) En el DNS del dominio, crea un registro  A  llamado  abogados  que apunte a la IP del servidor
#      (la misma IP que usa tramitafacilrd.com).
#   2) Trae el código nuevo:  tramita actualizar
# Después corre (como root):
#   bash /ruta/de/la/app/tools/activar_abogados.sh
# Se puede repetir sin problema: si ya está activo, solo lo comprueba.
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Corre este script como root (o con sudo)."; exit 1; }
# Servidor con Docker + nginx-proxy (instalar_docker.sh): no hay Nginx propio que configurar.
# El comando «tramita» ya añade abogados.<dominio> a la página y nginx-proxy saca el HTTPS solo.
if [ -f /etc/tramitafacil-docker.conf ]; then
  echo "Este servidor usa Docker (nginx-proxy): no hace falta este script."
  echo "Corre:  tramita actualizar"
  echo "Después espera 1-3 minutos a que aparezca el candado https en abogados.$(. /etc/tramitafacil-docker.conf; echo "$DOMINIO")"
  exit 0
fi
. /etc/tramitafacil.conf          # trae $DOMINIO, $CORREO y $APP, igual que el comando "tramita"
SUB="abogados.$DOMINIO"
CONF=/etc/nginx/sites-available/tramitafacil-abogados

echo "→ Site aparte: https://$SUB"

# 1) ¿El DNS ya apunta aquí? (sin esto el certificado HTTPS no se puede emitir)
if [ -z "$(getent ahostsv4 "$SUB" 2>/dev/null)" ]; then
  echo "✗ $SUB todavía no existe en el DNS."
  echo "  Crea el registro A «abogados» hacia la IP del servidor, espera unos minutos y vuelve a correr este script."
  exit 1
fi

# 2) Nginx: la misma aplicación, con su propia dirección
if [ ! -f "$CONF" ]; then
  cat > "$CONF" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $SUB;
    client_max_body_size 64k;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF
  ln -sf "$CONF" /etc/nginx/sites-enabled/tramitafacil-abogados
fi
nginx -t
systemctl reload nginx

# 3) HTTPS (certificado propio para el subdominio; el del dominio principal no se toca)
certbot --nginx -d "$SUB" --non-interactive --agree-tos -m "$CORREO" --redirect
systemctl reload nginx

# 4) Comprobación
sleep 2
code=$(curl -s -o /dev/null -w '%{http_code}' "https://$SUB/" || true)
if [ "$code" = "200" ]; then
  echo "✓ Listo: https://$SUB responde (200)."
  echo "  Avísame para activar los enlaces del sitio principal hacia esta dirección."
else
  echo "✗ https://$SUB respondió $code. Mira: tramita logs   y   nginx -t"
  exit 1
fi
