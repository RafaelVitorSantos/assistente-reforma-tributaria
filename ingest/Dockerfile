# Coletor (Fase 4): a imagem da api (torch CPU, BGE-M3, app) + o pacote de ingestão.
# O compose passa a imagem da api como contexto adicional `base` (additional_contexts: service:api).
FROM base

USER root
COPY . /ingest
RUN pip install --no-cache-dir lxml pdfplumber pyyaml \
    && pip install --no-cache-dir --no-deps /ingest \
    && rm -rf /ingest \
    # downloads brutos, caches e relatórios que os comandos de ingestão gravam (caminhos relativos)
    && mkdir -p /app/data /app/docs/relatorios \
    && chown -R chatrt /app/data /app/docs

USER chatrt
WORKDIR /app
CMD ["python", "-m", "chatrt_ingest", "agendador"]
