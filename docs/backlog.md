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

**Fora do escopo** (decisão de 28/11/2026, ADR 0009): demo pública, modo BYOK e limite de uso por IP.
Sem demo pública, não há credencial de terceiros para proteger.

## Técnico
- Agendamento diário do coletor e tela admin (Fase 4).
- Reranking opcional na busca híbrida (Fase 2).
