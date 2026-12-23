import { describe, expect, it } from "vitest";

import { normalizarTitulo, secaoDoTexto, semMarcadores } from "./secoes";

const RESPOSTA = `Intro.

## Causa
Alíquota errada [[fonte:7]].

## Mensagem para o cliente
Prezado cliente, a nota foi rejeitada [[fonte:7]].
Segunda linha.

## Rascunho do chamado
**Título:** x`;

describe("secoes", () => {
  it("normaliza títulos sem acento e sem caixa", () => {
    expect(normalizarTitulo("Mensagem para o Cliente")).toBe("mensagem_para_o_cliente");
    expect(normalizarTitulo("Evidência")).toBe("evidencia");
  });
  it("extrai a seção até o próximo título e tira os marcadores", () => {
    const msg = secaoDoTexto(RESPOSTA, "mensagem_para_o_cliente");
    expect(msg).toBe("Prezado cliente, a nota foi rejeitada [[fonte:7]].\nSegunda linha.");
    expect(semMarcadores(msg ?? "")).toBe("Prezado cliente, a nota foi rejeitada.\nSegunda linha.");
    expect(secaoDoTexto(RESPOSTA, "correcao")).toBeNull();
    expect(secaoDoTexto("```\n## Causa\n```", "causa")).toBeNull();
  });
});
