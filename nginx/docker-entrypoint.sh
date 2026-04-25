#!/bin/sh
set -e

CERT_DIR=/etc/nginx/certs
mkdir -p "$CERT_DIR"

if [ ! -f "$CERT_DIR/selfsigned.crt" ]; then
    echo "[nginx-entrypoint] Generating self-signed TLS certificate..."
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout "$CERT_DIR/selfsigned.key" \
        -out    "$CERT_DIR/selfsigned.crt" \
        -subj "/C=EG/ST=Cairo/L=Cairo/O=SecureDist/CN=localhost"
    echo "[nginx-entrypoint] Certificate ready."
fi

exec nginx -g "daemon off;"
