# ingest — coleta e ingestão do corpus

Vazio na Fase 0. A Fase 1 implementa aqui:

```
ingest/
  chatrt_ingest/
    fontes/        # coletores por fonte oficial (Planalto, Portal NF-e), sem versão fixa no código
    parsers/       # lei (HTML → art > § > inciso > alínea) e NT (PDF → seção / campo / regra)
    embeddings/    # EmbeddingProvider + implementação multilíngue
    pipeline.py    # baixar → hash → (novo?) → parsear → versionar → embutir → gravar → ingestao_log
  tests/
    fixtures/      # recortes reais de HTML/PDF para testes de parser
```

Regras: nunca sobrescrever uma versão. Uma versão nova encerra a vigência da anterior. Toda execução,
incluindo `sem_novidade`, gera uma linha em `ingestao_log`.
