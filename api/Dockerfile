FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Torch só de CPU (embeddings BGE-M3): o do PyPI traz ~2 GB de bibliotecas CUDA inúteis aqui.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

# Dependências primeiro (cache de camada): só invalida quando o pyproject muda.
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py && pip install . && rm -rf app

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN pip install --no-deps .

# Home gravável: o CLI do Claude Code (embutido no claude-agent-sdk) guarda estado em ~/.claude.
RUN useradd --system --uid 10001 --create-home chatrt \
    && mkdir -p /home/chatrt/.cache/huggingface && chown -R chatrt /home/chatrt/.cache
# Cache do modelo BGE-M3 (~2,2 GB, baixado no 1º uso): montado como volume no compose.
ENV HOME=/home/chatrt HF_HOME=/home/chatrt/.cache/huggingface
USER chatrt

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
