FROM python:3.13-slim AS montagem
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir "uv>=0.11,<0.12"
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.13-slim
LABEL org.opencontainers.image.source=https://github.com/nailtongomes/software-juridico-agentico \
    org.opencontainers.image.licenses=AGPL-3.0-only
# FORWARDED_ALLOW_IPS: o HTTPS termina no Caddy ou no provedor, em outro endereço
ENV PRUMO_BANCO=/dados/prumo.db PYTHONUNBUFFERED=1 MALLOC_ARENA_MAX=2 FORWARDED_ALLOW_IPS=* PRUMO_REINICIAR=1
RUN useradd --create-home prumo && mkdir -p /dados /copias && chown prumo: /dados /copias
COPY --from=montagem /app/.venv /app/.venv
COPY --chmod=755 instalar/prumo-no-conteiner.sh /usr/local/bin/prumo
WORKDIR /dados
VOLUME ["/dados"]
EXPOSE 8000

HEALTHCHECK --start-period=30s CMD ["/app/.venv/bin/python", "-c", "import os, urllib.request as u; u.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT') or 8000}/saude\")"]
CMD ["prumo", "servir", "--host", "0.0.0.0"]
