# ADR 0005 — Provedor de embeddings

- **Status:** aceito; **revisto em 2026-11-28** (padrão invertido para BGE-M3 local, ver "Revisão")
- **Data:** 2026-11-28

## Revisão (2026-11-28): padrão passa a ser o BGE-M3 local

**A premissa mudou.** A primeira versão desta decisão partia de uma **demo pública** que precisava de
imagem Docker leve, e por isso escolheu a Voyage via API. Com o projeto **self-hosted** (ADR 0009),
cada pessoa roda localmente com as próprias credenciais. O objetivo agora é que **quem clonar
precise só do token do Claude Code**. Uma segunda chave, de outro fornecedor, é atrito e custo.

| | antes | agora |
|---|---|---|
| padrão | `voyage` (API, `VOYAGE_API_KEY`) | **`bge_m3`** (local, sem chave) |
| opção | BGE-M3 num extra opcional | `voyage`, para quem quiser |
| `EMBEDDING_MODEL` | obrigatório | vazio = padrão do provedor (`BAAI/bge-m3` ou `voyage-4`) |
| identificador gravado | `local/BAAI/bge-m3@1024` | `bge_m3/BAAI/bge-m3@1024` |

Consequências da revisão:
- **O `sentence-transformers` (com torch) vira dependência principal.** No Docker e no CI o torch vem
  do índice **só de CPU**; o do PyPI traz cerca de 2 GB de bibliotecas CUDA inúteis aqui.
- **O modelo (~2,2 GB) é baixado do Hugging Face no 1º uso** e fica em cache (`HF_HOME`; no compose, o
  volume `hfcache`). O carregamento é preguiçoso: API e testes não pagam esse custo ao iniciar.
- **Privacidade melhora por padrão.** As perguntas dos usuários deixam de sair da máquina para
  embedding. O mascaramento de CPF/CNPJ continua, para os dois provedores se comportarem igual.
- **Desempenho:** embutir o corpus em CPU leva minutos, não segundos. Como a ingestão é rara e
  retomável, isso é aceitável.
- **Pendência (do especialista):** rodar o eval com os dois provedores e publicar a comparação no
  README. O `embedding_modelo` gravado por trecho permite manter as duas bases e alternar.

O texto abaixo é a decisão original, mantido como histórico. O que ele diz sobre o padrão foi
substituído pela revisão acima; a interface e as demais regras continuam valendo.

---

## Contexto (original)

O RAG precisa de embeddings multilíngues bons em português jurídico-tributário. Havia duas opções:
rodar o BGE-M3 localmente (sentence-transformers + torch) ou chamar a API da Voyage AI. O corpus é
público (leis, NTs, tabelas oficiais) e a demo precisava de uma imagem Docker leve.

## Decisão (original)

1. ~~**Padrão: Voyage via API, modelo `voyage-4`, 1024 dimensões.**~~ Revisto: agora é a opção. Ela
   continua compatível, porque 1024 é a dimensão padrão da série 4, a mesma da coluna
   `trecho.embedding vector(1024)`.
2. **Uma interface, duas implementações.** A ingestão e a busca dependem só de `EmbeddingProvider`:

   ```python
   class EmbeddingProvider(Protocol):
       identificador: str   # gravado em trecho.embedding_modelo
       dimensao: int
       def embutir_documentos(self, textos: list[str]) -> list[list[float]]: ...
       def embutir_consulta(self, texto: str) -> list[float]: ...
   ```

   - `BgeM3LocalProvider`: **padrão** (`EMBEDDING_PROVIDER=bge_m3`).
   - `VoyageEmbeddingProvider`: opção (`EMBEDDING_PROVIDER=voyage` + `VOYAGE_API_KEY`).
3. **Métodos separados para documento e consulta.** A Voyage distingue `input_type="document"` de
   `input_type="query"`, e usar o tipo certo melhora a recuperação. A interface força quem chama a
   escolher.
4. **`trecho.embedding_modelo` registra o modelo exato de cada vetor.** A busca só compara vetores do
   mesmo modelo que o provedor ativo. Vetores de outro modelo são tratados como ausentes, e o trecho
   ainda aparece pelo full-text.

## Consequências (original, ainda válidas)

- **Trocar de provedor exige reembutir a base inteira.** Voyage e BGE-M3 têm a mesma dimensão (1024),
  mas espaços vetoriais diferentes: os vetores de um não servem ao outro.
- **No modo Voyage, as perguntas dos usuários vão para a API**, porque a consulta precisa ser
  embutida. Mitigações: conteúdo de XML **nunca** é embutido nem enviado, e as consultas passam pelo
  mascaramento de CPF/CNPJ antes da chamada.
- **`VOYAGE_API_KEY` é um segredo**: só no `.env`, nunca no código.
- `voyage-4` é um alias que a Voyage pode atualizar. Como cada vetor guarda o modelo, uma troca futura
  para um snapshot datado é detectável.
