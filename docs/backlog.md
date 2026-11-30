# Backlog

## Expansão do corpus (depois da Fase 1)

| Prioridade | Item | Por quê |
|---|---|---|
| 1 | **Regulamento do IBS: Resolução CGIBS nº 6/2026** | Detalha a LC 214 para o IBS. Os Atos Conjuntos citam "o art. 112 dos regulamentos do IBS e da CBS". |
| 1 | **Regulamento da CBS: Decreto nº 12.955/2026** | Idem para a CBS. O próprio compilado da LC 214 traz "(Vide Decreto nº 12.955, de 2026)". |
| 2 | CF com a redação da EC 132 (art. 156-A, 156-B, 195, V, ADCT) | As regras constitucionais vivem no texto da CF. Por decisão de 2026-11-28, por ora entra só o texto da EC 132. |
| 3 | NTs de outros modelos (NFCom, NF3e, CT-e, BP-e…) | A chave de NT já é número + modelo, então o schema está pronto. |
| 3 | Fiscal geral: Ajustes SINIEF, convênios CONFAZ, SPED, RICMS | Fase posterior, conforme PROMPT.md. |

## Fase 5 — Distribuição self-hosted (ADR 0009)

| Item | Detalhe |
|---|---|
| GIF/vídeo de demonstração no README | Um fluxo curto: pergunta → resposta com chips de citação → painel lateral com o dispositivo e o histórico de versões → troca da data de referência mudando a resposta. |
| Capturas de tela no README | Chat, painel lateral, explorador de fontes (com os revogados fora da busca padrão), diagnóstico de XML. |
| Guia de primeira execução | `docker compose up` + `claude setup-token` + ingestão do corpus, em ordem e com tempo estimado. |
| Comparação de embeddings BGE-M3 × Voyage | Aprovada em 29/11/2026 e adiada para esta fase. Vetores da Voyage em coluna ou tabela separada, medidos no eval de recuperação. Exige `VOYAGE_API_KEY` no `.env` (conferir a presença sem exibir o valor) e tem custo de API. |

**Fora do escopo** (decisão de 28/11/2026, ADR 0009): demo pública, modo BYOK e limite de uso por IP.
Sem demo pública, não há credencial de terceiros para proteger.

## Busca híbrida (Fase 2) — registrado em 28/11/2026

Ponto de partida medido: na pergunta "alíquota de teste da CBS em 2026", o art. 346 da LC 214 fica fora do
top-50 na busca só vetorial (BGE-M3), em 1º no full-text e em 9º na fusão RRF (k=60).

| Item | Detalhe |
|---|---|
| (a) Reranker local | `bge-reranker-v2-m3` sobre os ~30 melhores da fusão, rodando localmente como o BGE-M3, sem chave. |
| (b) Eval de recuperação | Incluir a pergunta da alíquota de teste da CBS com **meta de top-3** para o art. 346. |
| (c) Pesos da fusão | Ajustar os pesos (RRF, k, por lista) **só com o eval completo**, nunca a partir de casos isolados. |

## Técnico
- **Diff de NT mais preciso:** anexar as notas que o detector separa em tabela de uma coluna à regra
  cuja linha as contém geometricamente, e não à última regra lida. Isso reduz o ruído nas "alteradas"
  (ex.: v1.30→v1.31, 48 alteradas para cerca de 10 citadas no cronograma). Ver
  `docs/relatorios/nt-2025.002-nfe-diferencas.md`.
- Agendamento diário do coletor e tela admin (Fase 4). O coletor inclui os **avisos do Portal
  DF-e** (https://dfe-portal.svrs.rs.gov.br/Nfe/Avisos; decisão de 30/11/2026, ADR 0019): baixar a
  página, ingerir os avisos novos (hash do texto), aplicar os efeitos curados e mostrar na tela
  admin a lista de "curadoria pendente" (aviso recente sobre produção ou adiamento de NT sem efeito
  em `efeitos.yaml`).
- Reranking opcional na busca híbrida (Fase 2).

## Pendências da ingestão de NTs (28/11/2026)

- ~~Mesmo código de regra em mais de uma NT~~: resolvido (ADR 0012, 29/11/2026).
- **Adiamento das validações (notícia do CGIBS de 06/08/2026)**: o texto do ATC 1/2026 não lista
  regras nem datas. Se sair ato com a lista, criar a camada (1) "ato que suspende ou adia" (ADR 0012,
  item 2).
- ~~W16-40/50/60 modelo 55 e modelo retirado sem extensão~~: decididos em 29/11/2026 (ADR 0012).
- **C18-10, modelo 65 (NT 2026.002)**: entrou na v1.10 sem linha de cronograma própria e ficou
  `incerta` pelo princípio da data por alteração.
- ~~Modelo das regras de evento~~: pela descrição do evento (ADR 0012, item 3).
- **Regras da NT 2026.002 não citadas no cronograma**: ficam `incerta` ("sem data na NT"). Muitas
  são regras antigas reescritas, com data de produção nas observações ("01/10/2025 em produção").
- ~~Regras criadas depois da linha de entrada~~: decidido em 29/11/2026 (ADR 0012).
