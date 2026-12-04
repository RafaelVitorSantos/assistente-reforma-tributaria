import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PainelIngestao, hora, type Ingestao } from "./painel-ingestao";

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

describe("hora", () => {
  it("usa o fuso de Brasília também para a data", () => {
    // 00:49 UTC de 04/12 ainda é 21:49 de 03/12 em Brasília
    expect(hora("2026-12-04T00:49:00Z")).toBe("03/12/2026 21:49");
    expect(hora("2026-12-04T07:00:00Z")).toBe("04/12/2026 04:00");
    expect(hora(null)).toBe("—");
  });
});
