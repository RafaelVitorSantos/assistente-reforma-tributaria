import { describe, expect, it } from "vitest";

import { ehArquivoXml, pareceNfe, perguntaDaAnalise, textoVisivel } from "./xml-no-chat";

describe("pareceNfe", () => {
  it("reconhece NF-e com e sem nfeProc, com BOM, espaços e prefixo de namespace", () => {
    expect(pareceNfe('<?xml version="1.0"?><nfeProc><NFe><infNFe Id="x">')).toBe(true);
    expect(pareceNfe("\uFEFF  \n<NFe xmlns='http://www.portalfiscal.inf.br/nfe'><infNFe versao='4.00'>")).toBe(true);
    expect(pareceNfe("<ns:NFe><ns:infNFe>")).toBe(true);
  });

  it("não confunde pergunta que cita a tag nem outro XML", () => {
    expect(pareceNfe("O que vai no grupo <infNFe>?")).toBe(false);
    expect(pareceNfe("<cteProc><CTe><infCte>")).toBe(false);
    expect(pareceNfe("<infNFeSupl>")).toBe(false);
  });
});

describe("ehArquivoXml", () => {
  it("aceita pela extensão ou pelo tipo", () => {
    expect(ehArquivoXml(new File([""], "NOTA.XML"))).toBe(true);
    expect(ehArquivoXml(new File([""], "nota", { type: "text/xml" }))).toBe(true);
    expect(ehArquivoXml(new File([""], "nota.pdf", { type: "application/pdf" }))).toBe(false);
  });
});

describe("perguntaDaAnalise e textoVisivel", () => {
  const id = "0a1b2c3d-1234-4abc-8def-0123456789ab";

  it("leva o id para o modelo e o esconde do balão", () => {
    const p = perguntaDaAnalise({ id, documento: { modelo: 65, itens: 1 }, contagem: { erro: 0, aviso: 1, info: 2 } });
    expect(p).toContain(`análise de XML ${id}`);
    expect(p).toContain("XML de NFC-e anexado (1 item): 0 rejeições, 1 atenção, 2 informações.");
    expect(textoVisivel(p)).not.toContain(id);
    expect(textoVisivel(p)).toContain("Explique o resultado da análise de XML:");
  });

  it("também esconde o id na pergunta do botão Explicar com IA", () => {
    expect(textoVisivel(`Explique o achado UB56-10 do item 1 da análise de XML ${id}: o que…`)).toBe(
      "Explique o achado UB56-10 do item 1 da análise de XML: o que…",
    );
  });
});
