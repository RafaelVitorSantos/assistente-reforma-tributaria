# Eval do LLM

Gerado por `python -m chatrt_ingest avaliar-chat` em 04/12/2026 00:03, modelo `claude-sonnet-5-5`, 32 perguntas. Métricas em `eval/README.md` e no ADR 0021. Perguntas com erro do LLM ficam fora das métricas (não avaliadas).

| métrica | valor |
|---|---:|
| recuperação (fonte esperada devolvida pelas ferramentas) | 1.00 (29/29) |
| acerto de citação (fonte esperada citada) | 1.00 (29/29) |
| abstenção correta | 1.00 (32/32) |
| **citações alucinadas (precisa ser 0)** | **0** |
| citações sustentadas / conferíveis | 0.85 (100/118) |
| citações não conferíveis (sem número, data ou código) | 183 |
| frases com número, data ou código sem citação | 57 |
| perguntas não avaliadas (erro do LLM) | 0 |

## Por pergunta

| id | rec. | cit. | abstenção (fez/esperada) | inválidas | sust. | não sust. | sem cit. | s |
|---|:-:|:-:|:-:|---:|---:|---:|---:|---:|
| rt-001 | ✅ | ✅ | não/não ✅ | 0 | 7 | 0 | 1 | 36.3 |
| rt-003 | ✅ | ✅ | não/não ✅ | 0 | 10 | 0 | 9 | 22.7 |
| rt-004 | ✅ | ✅ | não/não ✅ | 0 | 8 | 5 | 4 | 23.0 |
| rt-005 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 0 | 16.3 |
| rt-006 | ✅ | ✅ | não/não ✅ | 0 | 3 | 0 | 1 | 16.1 |
| rt-007 | ✅ | ✅ | não/não ✅ | 0 | 2 | 0 | 2 | 19.8 |
| rt-008 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 1 | 15.3 |
| rt-009 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 1 | 13.1 |
| rt-010 | ✅ | ✅ | não/não ✅ | 0 | 5 | 1 | 9 | 14.9 |
| rt-011 | ✅ | ✅ | não/não ✅ | 0 | 5 | 0 | 1 | 12.8 |
| rt-012 | ✅ | ✅ | não/não ✅ | 0 | 3 | 2 | 0 | 8.7 |
| rt-013 | ✅ | ✅ | não/não ✅ | 0 | 2 | 5 | 0 | 12.6 |
| rt-014 | ✅ | ✅ | não/não ✅ | 0 | 10 | 0 | 4 | 14.9 |
| rt-015 | ✅ | ✅ | não/não ✅ | 0 | 5 | 0 | 1 | 22.1 |
| rt-016 | ✅ | ✅ | não/não ✅ | 0 | 5 | 0 | 6 | 12.8 |
| rt-017 | ✅ | ✅ | não/não ✅ | 0 | 6 | 1 | 4 | 10.3 |
| rt-018 | ✅ | ✅ | não/não ✅ | 0 | 2 | 0 | 1 | 12.2 |
| rt-019 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 2 | 12.9 |
| rt-020 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 1 | 8.3 |
| rt-021 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 6.3 |
| rt-022 | ✅ | ✅ | não/não ✅ | 0 | 8 | 0 | 0 | 18.8 |
| rt-023 | ✅ | ✅ | não/não ✅ | 0 | 4 | 3 | 3 | 12.5 |
| rt-024 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 1 | 9.5 |
| rt-025 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 0 | 13.6 |
| rt-026 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 12.8 |
| rt-027 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 10.9 |
| rt-028 | ✅ | ✅ | não/não ✅ | 0 | 0 | 0 | 0 | 8.6 |
| rt-029 | — | — | sim/sim ✅ | 0 | 0 | 1 | 0 | 11.5 |
| rt-030 | — | — | sim/sim ✅ | 0 | 0 | 0 | 0 | 10.0 |
| rt-002 | — | — | sim/sim ✅ | 0 | 0 | 0 | 1 | 11.0 |
| rt-031 | ✅ | ✅ | não/não ✅ | 0 | 10 | 0 | 3 | 12.8 |
| rt-032 | ✅ | ✅ | não/não ✅ | 0 | 1 | 0 | 1 | 14.1 |

## Citações não sustentadas, inválidas e erros

**rt-004**: A partir de quando uma empresa do Simples Nacional é obrigada a emitir NF-e com IBS/CBS, e a SEFAZ já rejeita a nota sem o grupo IBS/CBS?
- [fonte:90093] - Na redação vigente em 01/11/2026, o Ato Conjunto RFB/CGIBS nº 4/2026 (de 30/07/2026) dizia que, para os optantes pelo Simples Nacional, a  (falta: 30/07/2026)
- [fonte:77126] **Definida**, desde 14/12/2026 (falta: situação definida (CRT [1, 2, 3, 4], modelo [55, 65]); CRT 4/55: implementacao_futura; CRT 4/65: implementacao_futura)
- [fonte:77127] **Definida**, desde 14/12/2026 (falta: situação definida (CRT [1, 2, 3, 4], modelo [55, 65]); CRT 4/55: implementacao_futura; CRT 4/65: implementacao_futura)
- [fonte:77128] **Definida**, desde 14/12/2026 (falta: situação definida (CRT [1, 2, 3, 4], modelo [55, 65]); CRT 4/55: implementacao_futura; CRT 4/65: implementacao_futura)
- [fonte:77129] **Definida**, desde 14/12/2026 (falta: situação definida (CRT [1, 2, 3, 4], modelo [55, 65]); CRT 4/55: implementacao_futura; CRT 4/65: implementacao_futura)

**rt-010**: A SEFAZ já valida o total do grupo gTribSN (regra W59h-10) da NF-e do Simples Nacional? E desde quando o Simples é obrigado a emitir NF-e com IBS/CBS?
- [fonte:77126] - **Adiamento:** a data original era 16/11/2026. Um aviso do Portal DF-e, de 12/11/2026, adiou a implantação em produção da NT 2026.005 v1.0 (falta: 12/11/2026)

**rt-012**: A regra UB16-10 da NT 2025.002 ainda vai entrar em produção?
- [fonte:80484] **Não.** Na data de referência (28/11/2026), a regra UB16-10 da NT 2025.002 (v1.53) está **sem efeitos**. Ela foi removida pela NT 2026.008, (falta: situação sem_efeitos (CRT [1, 2, 3, 4], modelo [55, 65]); CRT 4/55: nao_aplicavel; CRT 4/65: nao_aplicavel)
- [fonte:80484] O texto da regra previa a mensagem 1104: "Rejeição: Valor da Base de cálculo do IBS e CBS difere do somatório dos valores que a compõem". A  (falta: situação implementacao_futura (CRT [1, 2, 3, 4], modelo [55, 65]); CRT 1/55: sem_efeitos; CRT 1/65: sem_efeitos; CRT 2/55: sem_efeitos; CRT 2/65: sem_efeitos; CRT 3/55: sem_efeitos; CRT 3/65: sem_efeitos; CRT 4/55: nao_aplicavel; CRT 4/65: nao_aplicavel)

**rt-013**: Posso registrar o evento de Solicitação de Apropriação de crédito presumido para uma NFC-e?
- [fonte:80677] - A regra está catalogada como do modelo 55, que é o modelo em que o evento existe. Por isso a ferramenta mostra "não aplicável" para o mode (falta: situação nao_aplicavel (CRT [1, 2, 3, 4], modelo [55]); CRT 1/55: implementacao_futura; CRT 2/55: implementacao_futura; CRT 3/55: definida; CRT 4/55: implementacao_futura)
- [fonte:80677] 3 (regime normal) | **Definida**, desde 10/11/2025. A data foi derivada da linha de entrada das regras de validação, porque a regra não cons (falta: situação definida (CRT [3], modelo [55, 65]); CRT 3/65: nao_aplicavel)
- [fonte:80677] 1, 2 e 4 (Simples Nacional) | **Implementação futura**. Não há definição específica para esses CRTs (falta: situação implementacao_futura (CRT [2, 4], modelo [55, 65]); CRT 2/65: nao_aplicavel; CRT 4/65: nao_aplicavel)
- [fonte:80606] As duas estão **definidas** para o modelo 65 e o CRT 3 desde 02/02/2026. Para os CRTs 1 e 2 estão em **implementação futura** (falta: situação implementacao_futura (CRT [3], modelo [65]); CRT 3/65: definida)
- [fonte:80617] As duas estão **definidas** para o modelo 65 e o CRT 3 desde 02/02/2026. Para os CRTs 1 e 2 estão em **implementação futura** (falta: situação implementacao_futura (CRT [3], modelo [65]); CRT 3/65: definida)

**rt-017**: Quando entra em produção a regra NB01-30 da NT 2026.008?
- [fonte:81200] Esse aviso não alcança a NB01-30, que continua em 01/03/2027. Isso vale, por exemplo, para a NB01-20, a regra inversa, que veda o grupo NB01 (falta: 01/03/2027, NB01-30)

**rt-023**: Serviços de educação e medicamentos têm redução de alíquota do IBS/CBS?
- [fonte:85139] Composições para nutrição enteral e parenteral, composições especiais e fórmulas nutricionais para pessoas com erros inatos do metabolismo ( (falta: 60)
- [fonte:85140] - A redução de 60% só vale para medicamentos industrializados ou importados por pessoas jurídicas que tenham firmado compromisso de ajustame (falta: 60)
- [fonte:88789] - Os dispositivos médicos têm regime próprio. Os do Anexo IV têm redução de 60% (falta: 60)

**rt-029**: Qual o prazo de entrega da EFD-Contribuições em 2027?
- [fonte:87483] - Nas operações até 31/12/2026 em que PIS/Pasep e Cofins são exigidos pelo regime de caixa, as contribuições serão exigidas quando a receita (falta: 31/12/2026)

