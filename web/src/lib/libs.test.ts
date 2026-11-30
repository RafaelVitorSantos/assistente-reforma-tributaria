import { describe, expect, it, vi } from "vitest";

import { enviarPergunta, type EventoChat } from "./chat";
import { marcarCitacoes, ordemDasCitacoes, refDaCitacao, rotuloCitacao } from "./citacoes";
import { diffPalavras } from "./diff";
import { dataBr, hojeBrasilia, vigenciaBr } from "./formatos";
import { criarLeitorSse } from "./sse";

describe("criarLeitorSse", () => {
  it("monta eventos de pedaços arbitrários e ignora pings", () => {
    const corpo =
      'event: inicio\ndata: {"conversa_id": "c1"}\n\n: ping\n\nevent: texto\ndata: {"texto": "olá"}\n\n';
    const ler = criarLeitorSse();
    const eventos = [];
    for (let i = 0; i < corpo.length; i += 7) eventos.push(...ler(corpo.slice(i, i + 7)));
    expect(eventos).toEqual([
      { evento: "inicio", dados: { conversa_id: "c1" } },
      { evento: "texto", dados: { texto: "olá" } },
    ]);
  });

  it("aceita CRLF e várias linhas de data", () => {
    const ler = criarLeitorSse();
    expect(ler('event: x\r\ndata: {"a":\r\ndata: 1}\r\n\r\n')).toEqual([
      { evento: "x", dados: { a: 1 } },
    ]);
  });
});

describe("enviarPergunta", () => {
  it("lê o stream do /api/chat e entrega os eventos em ordem", async () => {
    const sse =
      'event: inicio\ndata: {"conversa_id":"c1","mensagem_usuario_id":1,"data_referencia":"2026-11-29"}\n\n' +
      'event: citacao\ndata: {"id":7,"norma":"LC 214/2025","caminho":"art. 346"}\n\n' +
      'event: texto\ndata: {"texto":"0,9% [[fonte:7]]"}\n\n' +
      'event: fim\ndata: {"mensagem_id":2,"citacoes_validas":1,"citacoes_invalidas":0,"uso":{}}\n\n';
    const fetchFalso = vi.fn(async () => new Response(sse, { status: 200 }));
    const eventos: EventoChat[] = [];
    await enviarPergunta(
      { mensagem: "CBS?", data_referencia: "2026-11-29" },
      (e) => eventos.push(e),
      undefined,
      fetchFalso as unknown as typeof fetch,
    );
    expect(eventos.map((e) => e.tipo)).toEqual(["inicio", "citacao", "texto", "fim"]);
    expect(eventos[1]).toMatchObject({ tipo: "citacao", trecho: { id: 7 } });
    const [url, init] = fetchFalso.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/chat");
    expect(JSON.parse(init.body as string)).toEqual({ mensagem: "CBS?", data_referencia: "2026-11-29" });
  });

  it("transforma o erro HTTP em mensagem legível", async () => {
    const fetchFalso = async () =>
      Response.json({ detail: "LLM_PROVIDER=agent_sdk exige CLAUDE_CODE_OAUTH_TOKEN" }, { status: 503 });
    await expect(
      enviarPergunta({ mensagem: "x", data_referencia: "2026-11-29" }, () => {}, undefined, fetchFalso),
    ).rejects.toThrow("CLAUDE_CODE_OAUTH_TOKEN");
  });
});

describe("citações", () => {
  it("vira link interno, numera pela 1ª aparição e gera rótulo curto", () => {
    const texto = "A [[fonte:7]] e B [[fonte:3]] e de novo [[fonte:7]].";
    expect(marcarCitacoes(texto)).toBe("A [7](#fonte-7) e B [3](#fonte-3) e de novo [7](#fonte-7).");
    expect(ordemDasCitacoes(texto)).toEqual(["fonte:7", "fonte:3"]);
    expect(refDaCitacao("#fonte-7")).toEqual({ tipo: "fonte", id: 7, chave: "fonte:7" });
    expect(refDaCitacao("https://x")).toBeNull();
    // [[doc:ID]]: metadados do documento; a chave não colide com o trecho de mesmo número
    expect(marcarCitacoes("publicada em 14/01 [[doc:7]]")).toBe("publicada em 14/01 [7](#doc-7)");
    expect(ordemDasCitacoes("[[fonte:7]] [[doc:7]]")).toEqual(["fonte:7", "doc:7"]);
    expect(rotuloCitacao({ norma: "LC 227/2026", caminho: "x", tipo_citacao: "documento" })).toBe(
      "dados · LC 227/2026",
    );
    expect(rotuloCitacao({ norma: "LC 214/2025", caminho: "art. 343 > parágrafo único > inciso II" })).toBe(
      "inciso II · LC 214/2025",
    );
    expect(rotuloCitacao({ norma: "NT 2025.002", caminho: "NT 2025.002 > regra UB56-10" })).toBe(
      "regra UB56-10 · NT 2025.002",
    );
  });
});

describe("formatos", () => {
  it("datas sem fuso", () => {
    expect(dataBr("2026-10-05")).toBe("05/10/2026");
    expect(vigenciaBr("2026-01-01", null)).toBe("desde 01/01/2026");
    expect(vigenciaBr("2026-01-01", "2026-06-01")).toBe("01/01/2026 a 01/06/2026 (exclusive)");
    // 01h UTC de 30/11 ainda é 29/11 em Brasília
    expect(hojeBrasilia(new Date("2026-11-30T01:00:00Z"))).toBe("2026-11-29");
  });
});

describe("diffPalavras", () => {
  it("marca palavras removidas e inseridas", () => {
    expect(diffPalavras("pCBS deve ser 0,9%", "pCBS deve ser igual a 0,9%")).toEqual([
      { tipo: "igual", texto: "pCBS deve ser " },
      { tipo: "inserido", texto: "igual a " },
      { tipo: "igual", texto: "0,9%" },
    ]);
    expect(diffPalavras("a b", "a c")).toEqual([
      { tipo: "igual", texto: "a " },
      { tipo: "removido", texto: "b" },
      { tipo: "inserido", texto: "c" },
    ]);
  });
});
