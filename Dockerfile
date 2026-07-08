FROM python:3.11-alpine

# System deps. openssh intentionally excluded — nothing in this stack
# starts sshd, so it was just an unused open port/attack surface.
RUN apk add --no-cache \
    nginx \
    supervisor \
    openssl \
    bash \
    python3-dev \
    gcc \
    musl-dev

RUN mkdir -p /etc/supervisor/conf.d /var/log/supervisor /run/nginx /app/logs

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY supervisord.conf /etc/supervisor/conf.d/supervisord.conf
COPY nginx.conf /app/nginx.conf

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# App code + assets. Certs and .env are NOT copied here — certs come from
# a volume mount and .env is injected via --env-file, so neither ends up
# baked into the image layers.
COPY app/ /app/app/
COPY static/ /app/static/
COPY templates/ /app/templates/

EXPOSE 80 443

CMD ["/entrypoint.sh"]
