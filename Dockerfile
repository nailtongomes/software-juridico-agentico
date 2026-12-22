FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PAUTA_BANCO=/dados/pauta.db PATH=/app/.venv/bin:$PATH

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

RUN useradd --create-home pauta && mkdir -p /dados /copias && chown pauta /dados /copias
USER pauta
VOLUME ["/dados"]
EXPOSE 8000

HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude')"
CMD ["/app/.venv/bin/uvicorn", "pauta.main:app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
