FROM nginx:alpine

# Install openssl to generate self-signed cert at startup
RUN apk add --no-cache openssl

COPY nginx.conf /etc/nginx/conf.d/default.conf

# Entrypoint: generate cert then start nginx
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

EXPOSE 80 443
ENTRYPOINT ["/docker-entrypoint.sh"]
