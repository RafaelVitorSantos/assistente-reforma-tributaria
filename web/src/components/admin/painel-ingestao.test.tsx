import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PainelIngestao, hora, resumoCuradoria, type Ingestao, type ItemCuradoria } from "./painel-ingestao";

const BASE: Ingestao = {
  agenda: { hora_brasilia: 4, proxima: "2026-12-05" },
  pedido: null,
  curadoria_pendente: [{ passo: "nts", desde: "2026-12-04T07:00:00Z", itens: ["NT 2026.099 sem configuração"] }],
  log: [
    {
      id: 2,
      iniciado_em: "2026-12-04T07:00:00Z",
      finalizado_em: "2026-12-04T07:01:00Z",
      origem: "agendada",
      fonte: "coletor:nts",
      status: "sucesso",
      mensagem: null,
      documentos_novos: "2",
      saida: "NT 2026.099 ingerida",
    },
    {
      id: 3,
      iniciado_em: "2026-12-04T06:59:00Z",
      finalizado_em: "2026-12-04T07:00:00Z",
      origem: "manual",
      fonte: "planalto:lc214",
      status: "sem_novidade",
      mensagem: "conteúdo igual ao já ingerido",
      documentos_novos: null,
      saida: null,
    },
    {
      id: 1,
      iniciado_em: "2026-12-04T07:00:00Z",
      finalizado_em: null,
      origem: "manual",
      fonte: "coletor:tabelas",
      status: "falha",
      mensagem: "RuntimeError: portal fora do ar",
      documentos_novos: "0",
      saida: null,
    },
  ],
};

afterEach(() => vi.unstubAllGlobals());

describe("PainelIngestao", () => {
  it("mostra agenda, curadoria e log, e pede a coleta manual", async () => {
    let pedido: Ingestao["pedido"] = null;
    const fetchFalso = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/admin/coleta" && init?.method === "POST") {
        pedido = { id: 1, status: "pendente", pedido_em: "2026-12-04T08:00:00Z" };
        return Response.json({ id: 1, status: "pendente" }, { status: 202 });
      }
      return Response.json({ ...BASE, pedido });
    });
    vi.stubGlobal("fetch", fetchFalso);
    const user = userEvent.setup();
    render(<PainelIngestao />);

    expect(await screen.findByText("NT 2026.099 sem configuração")).toBeInTheDocument();
    expect(screen.getByText(/Próxima coleta agendada/)).toHaveTextContent("05/12/2026 às 04:00");
    expect(screen.getByText("Coleta · NTs (Portal NF-e)")).toBeInTheDocument();
    expect(screen.getByText("novidade ingerida")).toBeInTheDocument();
    expect(screen.getByText("RuntimeError: portal fora do ar")).toBeInTheDocument();
    // o log de cada fonte fica escondido até marcar a opção
    expect(screen.queryByText("planalto:lc214")).not.toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /Incluir o log de cada fonte/ }));
    expect(screen.getByText("planalto:lc214")).toBeInTheDocument();
    expect(screen.getByText("conteúdo igual ao já ingerido")).not.toHaveClass("text-destructive");

    await user.click(screen.getByRole("button", { name: "ver saída" }));
    expect(screen.getByText("NT 2026.099 ingerida")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Atualizar agora/ }));
    await waitFor(() => expect(screen.getByText(/aguardando o coletor/)).toBeInTheDocument());
    expect(screen.getByRole("button", { name: /Atualizar agora/ })).toBeDisabled();
  });

  it("coleta agendada rodando: bloqueia o botão e diz que o pedido será atendido por ela", async () => {
    let dados: Ingestao = { ...BASE, coleta_em_andamento: true };
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json(dados)),
    );
    const { rerender } = render(<PainelIngestao />);
    expect(await screen.findByText("Coleta em andamento…")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Atualizar agora/ })).toBeDisabled();

    dados = { ...dados, pedido: { id: 1, status: "pendente", pedido_em: "2026-12-04T08:00:00Z" } };
    rerender(<PainelIngestao key="2" />);
    expect(await screen.findByText(/seu pedido será atendido por ela/)).toBeInTheDocument();
  });

  it("mostra o erro quando já há coleta em andamento", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_u: string, init?: RequestInit) =>
        init?.method === "POST"
          ? Response.json({ detail: "já existe uma coleta pedida ou em andamento" }, { status: 409 })
          : Response.json(BASE),
      ),
    );
    const user = userEvent.setup();
    render(<PainelIngestao />);
    await user.click(await screen.findByRole("button", { name: /Atualizar agora/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("já existe uma coleta");
  });
});

const ADIADO: ItemCuradoria = {
  id: 7,
  tipo: "aviso",
  chave: "3030",
  criada_em: "2026-12-22T07:10:00Z",
  veredito: "aceita",
  motivo: null,
  aplicado: { efeitos: [{ nt: "NT 2026.008", versao: "1.02", efeito: "adia", de: null, para: "01/02/2027" }] },
  desfeita_em: null,
};

describe("curadoria automática", () => {
  it("resume o que foi aplicado", () => {
    expect(resumoCuradoria(ADIADO)).toBe("Aviso 3030: NT 2026.008 v1.02 adiada para 01/02/2027");
    expect(
      resumoCuradoria({ ...ADIADO, tipo: "nt", chave: "2026.011", veredito: "incerta", aplicado: { crts: [1, 2, 3, 4], incerta: true } }),
    ).toBe("NT 2026.011: ingerida para todos os CRTs, regras em atenção");
    expect(resumoCuradoria({ ...ADIADO, tipo: "nt", chave: "2026.012", veredito: "fora_do_escopo", aplicado: {} })).toContain(
      "não trata da reforma",
    );
  });

  it("lista o resolvido e desfaz depois de confirmar", async () => {
    let item: ItemCuradoria = ADIADO;
    const fetchFalso = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/admin/curadoria/7/desfazer" && init?.method === "POST") {
        item = { ...item, desfeita_em: "2026-12-22T08:00:00Z" };
        return Response.json({ id: 7, alteradas: 3 });
      }
      return Response.json({ ...BASE, curadoria_automatica: [item] });
    });
    vi.stubGlobal("fetch", fetchFalso);
    vi.stubGlobal("confirm", vi.fn(() => true));
    const user = userEvent.setup();
    render(<PainelIngestao />);

    const secao = await screen.findByRole("region", { name: "Resolvido automaticamente" });
    expect(secao).toHaveTextContent("Aviso 3030: NT 2026.008 v1.02 adiada para 01/02/2027");
    await user.click(screen.getByRole("button", { name: "Desfazer" }));
    expect(confirm).toHaveBeenCalled();
    expect(await screen.findByText(/desfeito em/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Desfazer" })).not.toBeInTheDocument();
  });
});

describe("hora", () => {
  it("usa o fuso de Brasília também para a data", () => {
    // 00:49 UTC de 04/12 ainda é 21:49 de 03/12 em Brasília
    expect(hora("2026-12-04T00:49:00Z")).toBe("03/12/2026 21:49");
    expect(hora("2026-12-04T07:00:00Z")).toBe("04/12/2026 04:00");
    expect(hora(null)).toBe("—");
  });
});
