FROM nginx:1.27-alpine

RUN apk add --no-cache openssl \
 && mkdir -p /etc/nginx/certs \
 && openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
      -keyout /etc/nginx/certs/tls.key \
      -out /etc/nginx/certs/tls.crt \
      -subj "/CN=localhost"

COPY gateway/nginx.conf /etc/nginx/nginx.conf
COPY gateway/locations.conf /etc/nginx/locations.conf
COPY gateway/proxy_params.conf /etc/nginx/proxy_params.conf

EXPOSE 80 443
