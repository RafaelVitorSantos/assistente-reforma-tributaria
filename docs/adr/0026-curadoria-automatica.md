# ADR 0026 — Curadoria automática: duas leituras do Claude e conferência literal

- **Status:** aceito
- **Data:** 2026-12-23
- **Complementa:** ADR 0023 (coletor e tela admin)

## Contexto

Antes desta decisão, o coletor achava NT nova (ou nova versão) e avisos do Portal sobre prazos, mas parava
em "curadoria pendente". Alguém precisava ler o PDF ou o aviso e:

- para uma **NT**, registrar em `FONTES_NT` se ela trata da reforma, para quais CRTs ela vale e quais
  datas aparecem no histórico de alterações;
- para um **aviso**, registrar em `avisos/efeitos.yaml` qual NT e versão ele adia (ou suspende) e para
  quando.

Sem essa leitura, a NT e o aviso nunca chegavam ao validador de XML nem ao chat. A fonte é oficial,
então o único risco está na **leitura**, e não na fonte.

## Decisões

1. **Duas leituras independentes.** O Claude lê o texto duas vezes, em conversas separadas, e devolve
   dados estruturados pela ferramenta `registrar_leitura`, que tem schema JSON (`prompts/curadoria_nt.md`
   e `prompts/curadoria_aviso.md`). Cada campo vem com a citação literal de onde saiu.
2. **Conferência literal (determinística).** Toda citação precisa estar no texto oficial (depois de
   normalizar espaços, com no mínimo 15 caracteres). Número da NT, versão e datas também precisam estar
   presentes no texto. Para datas, usamos a mesma regra de `app.chat.conferencia`.
3. **Veredito:**
   - as duas leituras **batem** e a conferência passa → `aceita`. A NT é ingerida normalmente, e o efeito
     do aviso (adiamento) é aplicado;
   - **não batem** ou a conferência falha → `incerta`. A NT ou o efeito é aplicado assim mesmo, mas as
     regras ficam com situação `incerta` (🟡 atenção no validador, nunca rejeição) e trazem uma nota.
     Uma suspensão sempre fica `incerta`;
   - a NT não trata da reforma → `fora_do_escopo`. Nada é ingerido.
4. **Rastreio e Desfazer.** Cada decisão vai para `curadoria_automatica` (as duas leituras, o veredito,
   o motivo e o que foi aplicado). Antes de alterar uma linha de `regra_vigencia`, guardamos uma cópia
   dela em `antes_do_aviso`. Na tela admin, a seção "Resolvido automaticamente" mostra cada decisão com
   um botão **Desfazer**, que chama `POST /admin/curadoria/{id}/desfazer`:
   - para um aviso, restaura as linhas e apaga os efeitos automáticos;
   - para uma NT, marca o documento como `revogado`.

   Uma decisão desfeita não volta sozinha. O item fica pendente para curadoria manual.
5. **O YAML continua mandando.** `aviso_efeito.origem` separa `yaml` de `automatica`. Para a mesma NT e
   versão, o efeito do YAML vence, e a sincronização do YAML só apaga ou regrava as linhas de origem
   `yaml`. `FONTES_NT` também vem antes das configurações automáticas (`todas_fontes_nt`).
6. **Sem credencial do Claude, nada muda.** O item fica em curadoria pendente, como antes.

## Consequências

- NTs e avisos novos chegam ao validador sem ninguém precisar agir. Quando há dúvida, o resultado
  aparece como atenção, nunca como erro.
- Cada item novo custa duas chamadas ao LLM. O PDF da NT é cortado em 60 mil caracteres.
- **Limite conhecido:** ao desfazer uma NT, não restauramos o fechamento de vigência que a precedência
  causou em outras NTs. Isso se corrige no próximo ciclo de ingestão, ou à mão.
- Também corrigimos a regex que detecta avisos sobre NT. Ela não reconhecia "NT_2026.008" e, por isso,
  esses avisos nem chegavam à curadoria.
