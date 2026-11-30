# ADR 0018 — Interface web: chat, chips, painel da fonte e explorador

- **Status:** aceito
- **Data:** 2026-11-29
- **Relacionados:** ADR 0017 (chat e SSE), ADR 0015 (ferramentas), PROMPT.md (RF1, RF2, RF4)

## Decisões

1. **O navegador só fala com o Next.** A rota `web/src/app/api/[...caminho]/route.ts` repassa
   para a API, que continua só na rede interna do compose, sem CORS público. Ela aceita uma lista
   fechada de rotas:
   - `POST chat`;
   - `GET conversas/{uuid}`, `trechos/{id}`, `fontes` e `fontes/diff`.

   Qualquer outra rota responde 404. O SSE do chat passa em streaming, e o cancelamento do
   navegador ("Parar", fechar a aba) cancela a chamada à API, que encerra o turno do LLM.
2. **Chat** (`/`, componente cliente):
   - **Data de referência** no topo ("Responder conforme a legislação vigente em:"), com padrão
     hoje em Brasília. Cada mensagem guarda a sua data, e o painel da fonte usa a data da
     resposta que fez a citação.
   - **Ferramentas em andamento:** "Buscando na legislação: “…”", com a entrada que o modelo
     enviou (ADR 0017).
   - **Markdown** com `react-markdown` + `remark-gfm` (tabelas, listas, blocos XML). HTML cru do
     modelo não é renderizado, e links externos abrem com `noopener noreferrer`.
   - **Chips:** cada `[[fonte:ID]]` vira um botão com número (ordem da primeira aparição) e
     rótulo curto ("art. 346 · LC 214/2025"), tirado dos metadados do evento `citacao`.
   - **Aviso** quando o backend removeu citação inválida, e mensagens de erro e de recusa.
   - **A conversa fica na URL** (`?c=uuid`) e é recarregada por `GET /conversas/{id}`.
3. **Painel da fonte** (lateral no desktop, sobreposto no celular, fecha com Esc). Ele vem de
   `GET /trechos/{id}?data=` e mostra:
   - norma, versão, data de publicação, dispositivo e órgão;
   - vigência, com o selo "vigente em" ou "fora da vigência em" para a data da resposta;
   - "redação dada por" e o link oficial;
   - o texto e o contexto (dispositivos acima, recolhido);
   - em regra de NT, a situação por CRT × modelo, com alertas;
   - o histórico de redações, que marca as versões com texto igual ao da anterior.
4. **Explorador** (`/fontes`, componente de servidor): cada norma, NT e tabela com as versões e a
   situação na data escolhida (`GET /fontes?data=`). A situação sai dos trechos em vigor:
   - **vigente:** a versão tem trechos em vigor na data;
   - **futura:** o início da vigência é depois da data;
   - **encerrada:** NT cuja janela já passou;
   - **coleta anterior:** lei substituída por uma coleta mais nova do Planalto;
   - **revogada**;
   - **só metadados:** a base só tem os dados da norma, sem o texto.

   Para NT com mais de uma versão, há um formulário de comparação que leva a `/fontes/diff`.
5. **Diff entre versões de NT** (`/fontes/diff?de=&para=`): duas versões quaisquer da mesma NT,
   comparadas na hora dispositivo a dispositivo (criado, alterado, removido). Nos alterados, o
   destaque é por palavra (LCS; acima de 2 milhões de células, mostra os dois textos lado a lado).
   O cronograma fica de fora, porque muda em toda versão.
6. **Aviso legal fixo** no rodapé de todas as telas (já existia desde a Fase 0).

## Limitação conhecida: streaming no modo `agent_sdk`

Medido em 29/11/2026, com `claude-agent-sdk` 0.2.189 (a versão mais recente):
- antes de qualquer ferramenta, o texto chega progressivamente (31 pedaços ao longo de 1 s);
- **depois de uma chamada de ferramenta, todos os pedaços chegam juntos no fim do turno**
  (34 pedaços em 10 ms, depois de ~2,2 s de geração).

Como toda resposta do chat busca antes de responder, no modo `agent_sdk` a resposta aparece
inteira após ~15 a 20 s. Enquanto isso, a interface mostra as ferramentas e "Pesquisando e
redigindo…". O modo `api` (SDK da Anthropic) faz o streaming de cada pedaço pelo nosso próprio
loop.

**Decisão do especialista (29/11/2026):** manter `agent_sdk` como padrão, com a resposta inteira e
o indicador de progresso. O README explica que o modo `api` dá streaming real, com cobrança por uso.

**Reavaliar a cada versão nova do `claude-agent-sdk`.** Teste: uma ferramenta falsa e um pedido de
texto longo depois dela. Se os pedaços de texto chegarem espalhados ao longo da geração, e não em
poucos milissegundos no fim, a limitação acabou. Nesse caso, remova esta seção e o aviso do README.

## Consequências

- O SSE e o proxy estão prontos para streaming real. A limitação está no modo `agent_sdk`.
- O explorador e o painel leem a base em tempo real, sem cache.
