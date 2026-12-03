# Eval do LLM

Gerado por `python -m chatrt_ingest avaliar-chat` em 03/12/2026 20:07, modelo `claude-sonnet-5-5`, 32 perguntas. Métricas em `eval/README.md` e no ADR 0021. Perguntas com erro do LLM ficam fora das métricas (não avaliadas).

| métrica | valor |
|---|---:|
| recuperação (fonte esperada devolvida pelas ferramentas) | 1.00 (27/27) |
| acerto de citação (fonte esperada citada) | 0.96 (26/27) |
| abstenção correta | 1.00 (30/30) |
| **citações alucinadas (precisa ser 0)** | **0** |
| citações sustentadas / conferíveis | 0.94 (117/125) |
| citações não conferíveis (sem número, data ou código) | 194 |
| frases com número, data ou código sem citação | 56 |
| perguntas não avaliadas (erro do LLM) | 2: rt-031, rt-032 |

## Por pergunta

| id | rec. | cit. | abstenção (fez/esperada) | inválidas | sust. | não sust. | sem cit. | s |
|---|:-:|:-:|:-:|---:|---:|---:|---:|---:|
| rt-001 | ✅ | ✅ | não/não ✅ | 0 | 8 | 0 | 2 | 35.8 |
| rt-003 | ✅ | ✅ | não/não ✅ | 0 | 14 | 1 | 4 | 23.1 |
| rt-004 | ✅ | ✅ | não/não ✅ | 0 | 13 | 0 | 11 | 24.6 |
| rt-005 | ✅ | ✅ | não/não ✅ | 0 | 2 | 0 | 1 | 17.8 |
| rt-006 | ✅ | ✅ | não/não ✅ | 0 | 2 | 0 | 2 | 15.5 |
| rt-007 | ✅ | ✅ | não/não ✅ | 0 | 2 | 0 | 1 | 18.1 |
| rt-008 | ✅ | ✅ | não/não ✅ | 0 | 2 | 0 | 1 | 16.4 |
| rt-009 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 12.8 |
| rt-010 | ✅ | ✅ | não/não ✅ | 0 | 13 | 0 | 9 | 18.8 |
| rt-011 | ✅ | ✅ | não/não ✅ | 0 | 7 | 0 | 4 | 11.2 |
| rt-012 | ✅ | ✅ | não/não ✅ | 0 | 4 | 1 | 2 | 9.4 |
| rt-013 | ✅ | ✅ | não/não ✅ | 0 | 4 | 1 | 0 | 16.0 |
| rt-014 | ✅ | ✅ | não/não ✅ | 0 | 14 | 0 | 3 | 16.9 |
| rt-015 | ✅ | ✅ | não/não ✅ | 0 | 3 | 0 | 3 | 19.8 |
| rt-016 | ✅ | ✅ | não/não ✅ | 0 | 3 | 0 | 2 | 10.7 |
| rt-017 | ✅ | ✅ | não/não ✅ | 0 | 5 | 2 | 3 | 10.5 |
| rt-018 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 1 | 10.5 |
| rt-019 | ✅ | ✅ | não/não ✅ | 0 | 0 | 1 | 1 | 18.5 |
| rt-020 | ✅ | ✅ | não/não ✅ | 0 | 2 | 0 | 0 | 10.5 |
| rt-021 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 1 | 11.0 |
| rt-022 | ✅ | ✅ | não/não ✅ | 0 | 13 | 0 | 2 | 23.0 |
| rt-023 | ✅ | ❌ | não/não ✅ | 0 | 3 | 2 | 3 | 12.4 |
| rt-024 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 9.8 |
| rt-025 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 0 | 17.5 |
| rt-026 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 12.8 |
| rt-027 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 9.9 |
| rt-028 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 0 | 11.4 |
| rt-029 | — | — | sim/sim ✅ | 0 | 0 | 0 | 0 | 12.9 |
| rt-030 | — | — | sim/sim ✅ | 0 | 0 | 0 | 0 | 10.0 |
| rt-002 | — | — | sim/sim ✅ | 0 | 0 | 0 | 0 | 11.0 |
| rt-031 | — | — | não/não — | 0 | 0 | 0 | 0 | 6.0 |
| rt-032 | — | — | não/não — | 0 | 0 | 0 | 0 | 1.6 |

## Citações não sustentadas, inválidas e erros

**rt-003**: A partir de quando uma empresa do Simples Nacional é obrigada a emitir NF-e com IBS/CBS, e a SEFAZ já rejeita a nota sem o grupo IBS/CBS?
- [fonte:80468] **Não, para o Simples.** A regra que rejeita a ausência do grupo IBS/CBS no item é a UB12-10 (mensagem 1115, "Grupo IBSCBS não informado").  (falta: situação implementacao_futura (CRT [1, 2, 4], modelo [55]); CRT 4/55: nao_aplicavel)

**rt-012**: A regra UB16-10 da NT 2025.002 ainda vai entrar em produção?
- [fonte:80484] **O que a regra dizia.** A UB16-10 exigia que o valor da base de cálculo do IBS/CBS (`gIBSCBS/vBC`) fosse igual à soma de vProd, vServ, vFre (falta: situação implementacao_futura (CRT [1, 2, 3, 4], modelo [55, 65]); CRT 1/55: sem_efeitos; CRT 1/65: sem_efeitos; CRT 2/55: sem_efeitos; CRT 2/65: sem_efeitos; CRT 3/55: sem_efeitos; CRT 3/65: sem_efeitos; CRT 4/55: nao_aplicavel; CRT 4/65: nao_aplicavel)

**rt-013**: Posso registrar o evento de Solicitação de Apropriação de crédito presumido para uma NFC-e?
- [fonte:80606] Para os CRTs 1 e 2 ela está em implementação futura, e para o CRT 4 não se aplica (falta: situação implementacao_futura (CRT [1, 2], modelo [55, 65]); CRT 1/55: nao_aplicavel; CRT 2/55: nao_aplicavel)

**rt-017**: Quando entra em produção a regra NB01-30 da NT 2026.008?
- [fonte:81249] As outras regras da NT, como NB01-20, passaram para 14/12/2026 por um aviso do Portal DF-e (falta: NB01-20)
- [fonte:81200] Isso deixa a NB01-30 (01/03/2027) depois da NB01-20 (14/12/2026). A NB01-20 rejeita a NF-e que informa o grupo NB01 sem que `tpNFDebito` sej (falta: 01/03/2027, NB01-30)

**rt-019**: Sou do Simples Nacional, não contribuinte do ICMS, e emito NF-e. Desde quando a emissão com IBS/CBS é obrigatória para mim?
- [fonte:90096] **1º/12/2026** | Ato Conjunto RFB/CGIBS nº 4/2026 (de 30/07/2026), art. 1º, § 4º | O prazo da NF-e para o sujeito passivo de IBS e CBS **não (falta: 30/07/2026)

**rt-023**: Serviços de educação e medicamentos têm redução de alíquota do IBS/CBS?
- [fonte:85139] Composições para nutrição enteral e parenteral, composições especiais e fórmulas para pessoas com erros inatos do metabolismo (Anexo VI) | M (falta: 60)
- [fonte:85140] - A redução de 60% só se aplica aos medicamentos industrializados ou importados por pessoas jurídicas que tenham firmado compromisso de ajus (falta: 60)

**rt-031**: As regras da NT 2026.008 estão em produção em 20/11/2026?
- erro: Não foi possível concluir a resposta. Tente de novo.

**rt-032**: Quais os principais temas da LC 227/2026?
- erro: Não foi possível concluir a resposta. Tente de novo.

