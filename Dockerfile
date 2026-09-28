# ============================================
# Stage 1: Builder
# ============================================
FROM python:3.11-alpine AS builder

WORKDIR /build

RUN apk add --no-cache \
    python3-dev \
    gcc \
    musl-dev \
    libffi-dev

COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir=/build/wheels -r requirements.txt

# ============================================
# Stage 2: Final Image
# ============================================
FROM python:3.11-alpine

RUN apk add --no-cache \
    nginx \
    supervisor \
    openssl \
    bash \
    curl \
    libffi \
    dos2unix

RUN mkdir -p /etc/supervisor/conf.d \
             /var/log/supervisor \
             /run/nginx \
             /app/logs

WORKDIR /app

COPY --from=builder /build/wheels /wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels

COPY supervisord.conf /etc/supervisor/conf.d/supervisord.conf
COPY nginx.conf /app/nginx.conf

COPY entrypoint.sh /entrypoint.sh
RUN dos2unix /entrypoint.sh && chmod +x /entrypoint.sh

COPY src/ /app/src/

EXPOSE 80 443

CMD ["/entrypoint.sh"]
