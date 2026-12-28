FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY scripts ./scripts
COPY alembic.ini .
COPY migrations ./migrations
RUN useradd --no-create-home tappay
USER tappay
EXPOSE 3000
# One worker: the background sweeper and webhook sender run inside the process.
# Rate limits need the caller's real address. Only a proxy on a private network (Dokploy's Traefik) is believed about
# it: trusting every address would let a caller invent one in X-Forwarded-For and dodge the limits.
ENV FORWARDED_ALLOW_IPS=127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-3000} --proxy-headers"]
