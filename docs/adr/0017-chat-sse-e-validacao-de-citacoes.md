# ADR 0017 — Chat com SSE, validação de citações e persistência

- **Status:** aceito
- **Data:** 2026-11-29
- **Relacionados:** ADR 0009 (LLMProvider), ADR 0015 (ferramentas), PROMPT.md (RF1, RF2,
  regras de segurança)

## Decisões

1. **`POST /chat`** recebe `{mensagem, data_referencia?, conversa_id?}` e responde em SSE
   (`text/event-stream`):
   - `data_referencia` vazia vale hoje em Brasília (UTC−3 fixo, sem horário de verão desde 2019);
     a faixa aceita é de 2020 a 2040;
   - `conversa_id` vazio cria uma conversa nova;
   - conversa inexistente responde 404 e LLM sem credencial responde 503, ambos **antes** de abrir
     o stream.

   Eventos, na ordem em que acontecem:

   | evento | dados |
   |---|---|
   | `inicio` | conversa_id, mensagem_usuario_id, data_referencia |
   | `ferramenta` | nome, estado (`chamada`/`resultado`), erro; na chamada, a entrada que o modelo enviou |
   | `citacao` | metadados do trecho: norma, versão, caminho, dispositivo, vigência, link, texto (até 1.500 caracteres) |
   | `texto` | pedaço da resposta, já sem citações inválidas |
   | `citacao_removida` | marcador inválido retirado do texto |
   | `recusa` | categoria |
   | `erro` | mensagem genérica; o detalhe vai só para o log, mascarado |
   | `fim` | mensagem_id, citacoes_validas, citacoes_invalidas, uso |

   O evento `citacao` chega antes do `texto` que contém o marcador, para a UI já ter o que mostrar
   no chip. Um comentário `: ping` a cada 15 s mantém a conexão aberta enquanto o modelo pensa ou
   busca. `GET /conversas/{id}` devolve o histórico com as citações válidas, para recarregar a
   conversa.
2. **A citação é validada no instante em que o marcador fecha.** O filtro de streaming
   (`app/chat/citacoes.py`) segura só o sufixo que ainda pode virar `[[fonte:…]]` e decide na hora:
   - o marcador vale se o ID estiver em `ContextoFerramentas.recuperados` **naquele momento**; um
     ID citado antes de ser recuperado é inválido, mesmo que apareça depois;
   - um marcador inválido (ID não recuperado, inexistente ou não numérico) **sai do texto**, gera
     `citacao_removida` e é registrado em `citacao` com `valida = false`;
   - o filtro tolera espaços e vários IDs num marcador (`[[fonte: 12, 13]]`), e normaliza para
     `[[fonte:12]][[fonte:13]]`;
   - colchetes comuns (links Markdown, `lista[0]`) passam intactos;
   - um marcador aberto e nunca fechado não vira texto;
   - se o mesmo marcador aparecer válido e inválido, a falha prevalece no registro.
3. **"Nesta interação" significa este turno.** IDs de respostas anteriores da mesma conversa não
   valem sem nova recuperação: a data de referência pode ter mudado e o trecho pode não estar mais
   vigente. O prompt de sistema diz isso ao modelo e manda recuperar de novo (`obter_dispositivo`).
4. **Persistência para auditoria e eval:**
   - `mensagem` do usuário, gravada antes de chamar o LLM;
   - `mensagem` do assistente, com o texto exatamente como o usuário viu, o modelo e `uso`
     (tokens, custo quando o modo informa, latência, número de ferramentas, citações inválidas,
     `erro`, `recusa` ou `interrompida`);
   - `recuperacao`: todo trecho devolvido por ferramenta, na ordem de chegada;
   - `citacao`: todo marcador, válido ou não; um ID inválido que existe na base guarda o
     `trecho_id`.

   A resposta parcial também é gravada quando o LLM falha ou o cliente desconecta: a gravação roda
   protegida do cancelamento (`asyncio.shield`). A desconexão cancela o turno, então não se paga
   resposta que ninguém vai ler.
5. **O histórico enviado ao LLM** são as últimas 20 mensagens (`CHAT_MAX_HISTORICO`), começando
   sempre pelo usuário. No modo `agent_sdk`, elas vão como transcrição (ADR 0009).
6. **Prompt de sistema:** `prompts/system_assistente.md`, com `{{data_referencia}}` substituída por
   "dd/mm/aaaa (aaaa-mm-dd)". No compose, `prompts/` é montado só leitura em `/app/prompts`, porque
   fica fora do contexto de build da api. Sem o arquivo, a API sobe, mas `/chat` responde 503.
7. **O log não guarda conteúdo:** só conversa, mensagem, modelo, latência e contagens.
8. **Conferência de sustentação** (`app/chat/conferencia.py`), determinística, para o eval do item
   5. Para cada marcador:
   - a afirmação é o texto desde o marcador anterior ou o início da linha. Numa linha de tabela,
     é a linha inteira;
   - os fatos verificáveis são números decimais e percentuais, datas e códigos de regra. Eles têm
     de estar no **texto próprio** do trecho citado, nunca no contexto. Datas valem também por
     extenso ("31/12/2026" = "31 de dezembro de 2026");
   - **situação de vigência de regra de NT** (decisão do especialista, 29/11/2026): o modelo cita o
     ID da própria regra em cada frase ou linha da tabela CRT × modelo, porque o painel mostra a
     situação. A afirmação fica sustentada quando a situação ("definida", "implementação futura",
     "não aplicável", "incerta", "sem efeitos") e as datas afirmadas batem com `regra_vigencia`
     para os CRTs e modelos da afirmação, na data de referência. Se a afirmação não disser CRT ou
     modelo, ela vale para todas as combinações. Uma linha encerrada antes da data não sustenta
     mais a situação. Nesses trechos, as datas são conferidas contra a vigência, não contra o
     texto.

   O veredito é `sustenta`, `nao_sustenta` ou `nao_verificavel`. `sem_citacao()` lista as frases
   com número, data ou código que nenhum marcador cobre, e o eval as conta (decisão do
   especialista, 29/11/2026). Na conferência do critério de aceite (pergunta da CBS), a execução
   anterior à correção dos superiores teve 2 citações `nao_sustenta`; a posterior, 6 de 6
   `sustenta`.

## Consequências

- O eval do LLM (item 5) lê `citacao.valida` e `mensagem.uso.citacoes_invalidas`: qualquer valor
  acima de zero é alucinação de citação.
- Sem autenticação: o uso é pessoal e self-hosted, com CORS restrito. Exposição pública exige
  autenticação antes (backlog).
