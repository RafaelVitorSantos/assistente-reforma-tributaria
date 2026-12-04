# ADR 0023 — Coletor agendado e tela admin da ingestão (Fase 4)

- **Status:** aceito
- **Data:** 2026-12-04
- **Relacionados:** ADR 0008 (pipeline de leis), ADR 0010 (NTs), ADR 0016 (cache de embeddings),
  ADR 0019 (avisos do Portal DF-e), PROMPT.md (RF5)

## Decisões

1. **Um ciclo de coleta** (`python -m chatrt_ingest coletar`), com cinco passos independentes: leis
   (Planalto), NTs (Portal NF-e), tabelas (IT 2025.002), avisos (Portal DF-e) e embeddings
   pendentes. Uma falha num passo não derruba os seguintes. Cada passo grava uma linha em
   `ingestao_log` (`fonte = coletor:<passo>`) com o status, a saída do comando e a curadoria
   pendente.
2. **Novidade por hash, versionamento sem sobrescrita:** quem detecta é cada pipeline (hash do
   conteúdo normalizado; conteúdo novo cria versão nova e a anterior vira `substituido`). O coletor só
   mede o efeito: criou documentos novos, é `sucesso`; senão, `sem_novidade`.
3. **Nenhuma versão fixa no código:** as NTs e os informes vêm da lista atual do Portal NF-e. Uma NT
   que o portal lista e que não está em `FONTES_NT` não entra sozinha (ela precisa de CRTs e de
   decisão sobre histórico): vira **curadoria pendente**, junto com os avisos do Portal DF-e que falam
   de produção de NT e não têm efeito curado (ADR 0019).
4. **Contêiner `coletor`** no compose: a imagem da api mais o pacote de ingestão (contexto
   adicional `service:api`), com o mesmo cache do BGE-M3 e um volume para os downloads. O laço
   (`agendador`) faz duas coisas, a cada minuto:
   - **pedido manual:** pega um pedido pendente de `coleta_pedido` e roda o ciclo com origem `manual`;
   - **coleta diária:** depois das 04:00 de Brasília (`COLETOR_HORA`), se ainda não houve ciclo
     agendado hoje, roda com origem `agendada`. Se o contêiner estava desligado na hora, a coleta
     roda assim que ele sobe.

   Pedidos que ficaram em andamento num desligamento voltam para a fila.
5. **Tela admin** (`/admin/ingestao`): próxima coleta agendada, botão "Atualizar agora", curadoria
   pendente e o log (início, origem, fonte, resultado, documentos novos, saída do passo), atualizado
   a cada 10 s. A API só grava o pedido (`POST /admin/coleta`, 202; 409 se já há um aberto, garantido
   por índice único parcial); quem executa é o coletor. `GET /admin/ingestao` é leitura. Com
   `ADMIN_TOKEN` definido, o POST exige o token, que o servidor do Next acrescenta (nunca vai ao
   navegador). Sem token, vale o uso pessoal local.
6. **TLS do Portal NF-e:** o portal passou a usar a hierarquia nova da Let's Encrypt (YR2, raiz
   ISRG Root YR), que o bundle de certificados da imagem ainda não traz. A raiz oficial foi baixada de
   letsencrypt.org, conferida contra a cadeia do portal e fixada no pacote
   (`fontes/certs/isrg-root-yr.pem`, com teste do SHA-256). A verificação do certificado continua
   ligada; o arquivo pode sair quando o bundle do sistema a incluir.

## Verificação

- Testes: status por efeito, falha isolada, coleta diária (hora e unicidade), pedido único, rotas e
  token, tela. Coleta real em 04/12/2026 pelo botão da tela (ver o resultado no log da tela).
- A primeira coleta agendada rodou sozinha ao subir o contêiner e acusou o problema de TLS
  (`tabelas` e `nts` em falha), corrigido no item 6.

## NTs fora do escopo

As 17 NTs que o Portal NF-e lista desde 2025 e que a base não configura foram lidas em 04/12/2026
(início de cada PDF): nenhuma trata de IBS/CBS/IS. Elas ficam em `NTS_FORA_DO_ESCOPO`
(`coletor.py`), com o motivo, e saem da curadoria; só NT realmente nova aparece lá.

## Primeira execução (base vazia)

O comando `corpus` roda os mesmos passos na ordem de dependência: leis, atos, tabelas, NTs, avisos e
embeddings (os atos antes das NTs, porque a NT 2026.005 liga a camada legal do Simples; as tabelas
depois das leis). Antes desta fase ele só ingeria as leis. Testado em 04/12/2026 num banco novo,
dentro do contêiner, com `--sem-embeddings`: **13,5 min** (NTs: 13 min), 32 NTs, 32 avisos e **32.496
linhas de `regra_vigencia`, idêntico à base principal**. Os embeddings à parte levam horas em CPU
(~36 textos/min; ~13 mil textos), e a busca por texto e por dispositivo já funciona sem eles.

## Fora do escopo desta fase

- **`make eval` no CI:** o eval de recuperação e o do LLM precisam do corpus ingerido e, o do LLM, de
  uma chamada paga por pergunta. O CI não tem o corpus (baixar e embutir leva horas em CPU). O que o CI
  verifica hoje são os testes do eval (conferência, abstenção, relatório). Para rodar o eval no CI, é
  preciso um snapshot do banco (dump com vetores) como artefato, e uma chave de API como segredo. Fica
  como decisão.
- Atos Conjuntos RFB/CGIBS: URLs e PDFs fixos (ADR 0011); o coletor não os atualiza. Um ato novo
  entra por ingestão manual.
