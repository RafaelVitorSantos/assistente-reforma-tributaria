# ADR 0005 — Provedor de embeddings

- **Status:** aceito
- **Data:** 2026-11-28

## Contexto

O RAG precisa de embeddings multilíngues bons em português jurídico-tributário. Havia duas opções:
rodar o BGE-M3 localmente (sentence-transformers + torch) ou chamar a API da Voyage AI. O corpus é
público (leis, NTs, tabelas oficiais) e a demo precisa de uma imagem Docker leve.

## Decisão

1. **Padrão: Voyage via API, modelo `voyage-4`, 1024 dimensões.** É multilíngue e 1024 é a dimensão
   padrão da série 4, a mesma da coluna `trecho.embedding vector(1024)`.
2. **Uma interface, duas implementações.** A ingestão e a busca dependem só de `EmbeddingProvider`
   (Fase 1):

   ```python
   class EmbeddingProvider(Protocol):
       modelo: str          # gravado em trecho.embedding_modelo
       dimensao: int
       def embutir_documentos(self, textos: list[str]) -> list[list[float]]: ...
       def embutir_consulta(self, texto: str) -> list[float]: ...
   ```

   - `VoyageEmbeddingProvider`: implementação padrão (`EMBEDDING_PROVIDER=voyage`).
   - `BgeM3LocalProvider`: alternativa (`EMBEDDING_PROVIDER=local`, `EMBEDDING_MODEL=BAAI/bge-m3`).
     Fica num extra opcional do pacote, para que o torch não entre na imagem padrão.
3. **Métodos separados para documento e consulta.** A Voyage distingue `input_type="document"` de
   `input_type="query"`, e usar o tipo certo melhora a recuperação. A interface força quem chama a
   escolher.
4. **`trecho.embedding_modelo` registra o modelo exato de cada vetor.** A busca só compara vetores do
   mesmo modelo que o provedor ativo. Vetores de outro modelo são tratados como ausentes, e o trecho
   ainda aparece pelo full-text.

## Consequências

- **Trocar de provedor exige reembutir a base inteira.** Voyage e BGE-M3 têm a mesma dimensão (1024),
  mas espaços vetoriais diferentes: os vetores de um não servem ao outro. O corpus inicial é pequeno,
  então reembutir custa minutos, não horas.
- **As perguntas dos usuários também vão para a Voyage**, porque a consulta precisa ser embutida. O
  corpus é público, mas uma pergunta pode trazer dados do cliente. Mitigações: o conteúdo de XML
  **nunca** é embutido nem enviado (a análise da Fase 3 é determinística), e as consultas passam pelo
  mesmo mascaramento de CPF/CNPJ dos logs antes da chamada. Quem não aceitar o envio usa
  `EMBEDDING_PROVIDER=local`.
- **`VOYAGE_API_KEY` é um segredo**: só no `.env`, nunca no código.
- `voyage-4` é um alias que a Voyage pode atualizar. Como cada vetor guarda o modelo, uma troca futura
  para um snapshot datado é detectável.
