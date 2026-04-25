#!/bin/bash
# Generate self-signed TLS certificate for local HTTPS
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout /etc/nginx/certs/selfsigned.key \
  -out    /etc/nginx/certs/selfsigned.crt \
  -subj "/C=EG/ST=Cairo/L=Cairo/O=SecureDist/CN=localhost"
echo "Certificate generated."
