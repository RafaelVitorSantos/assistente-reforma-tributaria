# ADR 0004 — Mascaramento de CPF/CNPJ em logs

- **Status:** aceito
- **Data:** 2026-11-28

## Contexto

Restrição do projeto: nunca enviar XMLs de clientes para logs ou telemetria e mascarar CPF/CNPJ.

## Decisões

1. O mascaramento roda num `logging.Formatter` (`app/logging_config.py`) e é aplicado à **string final**
   (mensagem + args + traceback). Todos os caminhos de log passam por ele, inclusive o access log do
   uvicorn e exceções com o valor na mensagem.
2. Padrões mascarados, nesta ordem:
   - chave de acesso (44 posições alfanuméricas), porque contém o CNPJ do emitente → `[CHAVE]`
   - CNPJ numérico **e alfanumérico** (formato da IN RFB 2.229/2024: 12 posições alfanuméricas + 2 DVs),
     com ou sem máscara → `[CNPJ]`
   - CPF, com ou sem máscara → `[CPF]`
3. Testes garantem que referências normativas ("NT 2025.002", "art. 138", "CST 410", "cClassTrib
   000001") **não** são mascaradas.
4. O conteúdo de XML enviado nunca é logado, nem mascarado. O mascaramento é a última linha de defesa,
   não a primeira. A Fase 3 vai tratar o XML só em memória e no storage de arquivos, nunca em mensagens
   de log.

## Consequências

- Uma sequência de 11 ou 14 dígitos qualquer (ex.: um número de protocolo) também é mascarada. É um falso
  positivo aceitável.
