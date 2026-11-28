# ADR 0009 — Distribuição self-hosted e LLMProvider (assinatura do Claude Code ou chave de API)

- **Status:** aceito
- **Data:** 2026-11-28
- **Substitui em parte:** a linha "LLM: Claude via API Anthropic" de `<stack>` no PROMPT.md

## Contexto

O projeto passou a ser **self-hosted, sem demo pública**: cada pessoa roda localmente, com as próprias
credenciais. Muita gente que vai usar já tem assinatura do Claude Code e não quer abrir uma conta de
API cobrada por uso só para isto. O CI, por outro lado, precisa de um modo não interativo e
reproduzível.

## Decisões

1. **`LLMProvider` com duas implementações e o mesmo contrato** (`api/app/llm/`):
   `responder(system, historico, ferramentas) -> eventos em streaming` (texto, chamada de ferramenta,
   resultado de ferramenta, recusa, fim). O chat da Fase 2 só conhece essa interface.

   | `LLM_PROVIDER` | Implementação | Credencial | Quem usa |
   |---|---|---|---|
   | `agent_sdk` (**padrão**) | Claude Agent SDK (CLI do Claude Code embutido no pacote) | `CLAUDE_CODE_OAUTH_TOKEN` | uso pessoal com assinatura |
   | `api` | SDK oficial da Anthropic, loop de ferramentas manual | `ANTHROPIC_API_KEY` | CI, ou quem prefere pagar por uso |

2. **Autenticação no container por token.** O container não enxerga o login do Claude Code feito no
   host, então a pessoa gera um token de longa duração com `claude setup-token` e o coloca no `.env`
   (`CLAUDE_CODE_OAUTH_TOKEN`). O README traz o passo a passo.
3. **Mínimo privilégio no modo `agent_sdk`:**
   - `tools=[]` desliga todas as ferramentas nativas do Claude Code (Bash, Read, Edit, WebFetch…).
   - O assistente só enxerga as ferramentas do projeto (`buscar_legislacao`, `obter_dispositivo`…),
     expostas por um servidor MCP em processo (`mcp__chatrt__<nome>`) e liberadas em `allowed_tools`.
   - `setting_sources=[]`: nenhuma configuração de usuário ou projeto do Claude Code é carregada.
   - O modelo vem de `LLM_MODEL` (padrão `claude-sonnet-5-5`), e o esforço de `LLM_EFFORT` (padrão
     `medium`).
4. **Modo `api`:**
   - Streaming com `eager_input_streaming` nas ferramentas, e a entrada é validada por nós contra o
     JSON Schema antes de executar.
   - **Sem fallback de recusa** (revisto em 28/11/2026). Uma recusa de política encerra a resposta e é
     registrada no log (modelo + categoria), sem tentar outro modelo. Assim o eval segue comparável:
     toda resposta vem do mesmo modelo. Parâmetro desligado (`fallbacks`):
     <https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback>.
   - Sem `temperature` e sem `tool_choice` forçado (os modelos atuais rejeitam).
   - `cache_control` automático, porque system prompt e ferramentas são estáveis.
5. **Validação comum das ferramentas** (`executar_ferramenta`): a entrada vem do modelo e é dado não
   confiável. Schema inválido ou exceção viram resultado de erro, com CPF/CNPJ mascarados, e nunca
   derrubam a conversa.
6. **Histórico no modo `agent_sdk`:** o SDK não aceita turnos anteriores do assistente como entrada,
   então o histórico vai como transcrição no prompt. Retomar a sessão do SDK (`resume`) fica como
   otimização futura.
7. **CI:** testes dos dois modos com clientes falsos. O smoke test real do modo `api` existe
   (`-m llm_real`), mas fica **pulado no CI por enquanto** (decisão de 28/11/2026): o workflow não
   injeta a chave.
8. **Fase 5 revista:** saem a demo pública, o modo BYOK e o limite por IP. Entram um GIF ou vídeo de
   demonstração e capturas de tela no README (`docs/backlog.md`).

## Consequências e cuidados

- **Termos de uso.** O modo assinatura é **para uso pessoal**, com a própria conta, e está sujeito aos
  termos da Anthropic. O README avisa para não expor a instância a terceiros; quem fizer isso deve usar
  o modo `api`.
- **Precedência de credenciais.** Se `ANTHROPIC_API_KEY` estiver definida no ambiente do container junto
  com o token, o CLI pode preferir a chave e cobrar por uso. O provider registra um aviso, e o
  `.env.example` orienta a deixá-la vazia no modo `agent_sdk`.
- **Imagem maior.** O `claude-agent-sdk` traz o binário do CLI embutido, por plataforma. É aceitável
  agora que não há demo pública para hospedar. O usuário do container ganhou um home gravável
  (`~/.claude`).
- **O token é um segredo:** só no `.env`, que está no `.gitignore`. O README orienta a revogar se vazar.
