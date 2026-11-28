# ADR 0002 — Modelo de dados e vigência

- **Status:** aceito (com uma questão em aberto, ver "Pendente")
- **Data:** 2026-11-28

## Contexto

O princípio do projeto é que o conhecimento fica numa base versionada, com fonte e vigência. As respostas
precisam variar com a data de referência, e as citações precisam ser auditáveis.

## Decisões

1. **Vigência como intervalo semiaberto `[inicio, fim)`.** `vigencia_fim` é o primeiro dia em que o texto
   **deixa** de valer. Assim não existe dia com dois textos vigentes na virada de uma alteração. Uma coluna
   gerada `vigencia daterange` com índice GiST permite filtrar com `vigencia @> :data_referencia`.
2. **Sem sobreposição por dispositivo:** `EXCLUDE USING gist (documento_id =, chave_dispositivo =,
   vigencia &&)`. Dentro de uma versão de documento, um dispositivo tem no máximo um texto em cada dia.
3. **`chave_dispositivo`** é uma chave estável entre versões (ex.: `art138.par2.inc1`, `regra:UB12-10`).
   Ela sustenta o "histórico de versões do dispositivo" no painel lateral, junto com
   `versao_anterior_id`. `caminho_hierarquico` é a forma legível para humanos.
4. **`contexto`** guarda o caput do artigo (ou o título da seção da NT), como pede a regra de chunking.
   Fica numa coluna própria, separada de `texto`, para não duplicar o caput em cada citação exibida.
5. **Status do documento é editorial** (`ativo | substituido | revogado`). "Vigente / futura" **não é
   armazenado**: é calculado a partir da data de referência, porque um valor gravado ficaria desatualizado
   sozinho quando a data chegasse.
6. **IDs `bigint` para trechos.** São curtos no marcador `[[fonte:ID]]` (menos tokens e menos chance de o
   modelo "deformar" um UUID). Uma ID inventada é barrada pela validação de citações de qualquer forma.
   As conversas usam UUID porque o ID aparece em URLs.
7. **Auditoria de RAG:** `recuperacao` (o que foi recuperado para cada mensagem, com posição, score e
   origem) e `citacao` (o que o LLM citou, com `valida = false` para ID fora da recuperação). O check
   `NOT valida OR trecho_id IS NOT NULL` impede marcar como válida uma citação sem trecho.
8. **`regra_validacao`** ganhou `trecho_id` (uma regra é um trecho citável) e `efeito` (`rejeicao` ou
   `alerta`), porque as NTs distinguem rejeição de alerta e isso define a severidade 🔴/🟡.
9. **`documento_fonte` é único por `(identificador, versao)` e por `(identificador, hash_conteudo)`.**
   Republicar o mesmo conteúdo não cria uma versão nova.

## Pendente (decisão do especialista)

**O que `vigencia_inicio/fim` representa: vigência formal ou produção de efeitos?** Na Reforma, as duas
coisas diferem muito. A LC 214/2025 foi publicada e entrou em vigor em jan/2025, mas a CBS só é cobrada
em alíquota de teste em 2026 e plenamente a partir de 2027. Para responder "o que vale em 2026", o filtro
precisa refletir a **produção de efeitos**. A proposta é que a coluna represente a produção de efeitos e
que a vigência formal vá para `metadados`, mas isso só será implementado depois de confirmado.
