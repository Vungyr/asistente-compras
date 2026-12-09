# Imagen de la aplicación: FastAPI con los modelos locales en ONNX Runtime (sin PyTorch).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/modelos

WORKDIR /app

# Primero las dependencias, para que un cambio de código no las reinstale.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY asistente asistente
COPY busqueda busqueda
COPY tienda tienda
COPY generacion generacion
COPY datos datos

EXPOSE 8000
CMD ["uvicorn", "asistente.app:app", "--host", "0.0.0.0", "--port", "8000"]
