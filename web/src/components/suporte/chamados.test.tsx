import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Chamados } from "./chamados";

const replace = vi.fn();
const push = vi.fn();
let busca = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push }),
  usePathname: () => "/chamados",
  useSearchParams: () => busca,
}));

const ID = "66666666-6666-6666-6666-666666666666";
const RESUMO = { id: ID, numero: 3, status: "rascunho", titulo: "Rejeição 225 no envio", provavel_bug: true, criado_em: "2026-12-23T10:00:00Z" };
const CHAMADO = {
  ...RESUMO,
  conversa_id: "77777777-7777-7777-7777-777777777777",
  mensagem_id: 7,
  resumo: "Falha de schema.",
  causa: "Campo fora do leiaute.",
  evidencia: null,
  correcao: null,
  fonte_texto: null,
  mensagem_cliente: "Prezado cliente.",
  impacto_sistema: "impacto a confirmar no Delphi",
  fontes: [{ tipo: "trecho", id: 1, norma: "NT 2025.002", tipo_documento: "nt", versao: "1.61", secao: "UB01", url_oficial: "https://exemplo.invalid/nt" }],
};

beforeEach(() => {
  busca = new URLSearchParams();
  replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("Chamados", () => {
  it("lista e abre o chamado escolhido", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json([RESUMO])));
    const user = userEvent.setup();
    render(<Chamados />);
    await user.click(await screen.findByRole("button", { name: /#3 Rejeição 225 no envio/ }));
    expect(replace).toHaveBeenCalledWith(`/chamados?id=${ID}`, { scroll: false });
  });

  it("mostra o detalhe, salva a edição e muda o status", async () => {
    busca = new URLSearchParams(`id=${ID}`);
    const patches: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/chamados") return Response.json([RESUMO]);
        if (url === `/api/chamados/${ID}` && !init?.method) return Response.json(CHAMADO);
        if (url === `/api/chamados/${ID}` && init?.method === "PATCH") {
          const corpo = JSON.parse(init.body as string);
          patches.push(corpo);
          return Response.json({ ...CHAMADO, ...corpo });
        }
        throw new Error(`url inesperada ${url}`);
      }),
    );
    const user = userEvent.setup();
    render(<Chamados />);
    const detalhe = await screen.findByRole("region", { name: "Chamado 3" });
    expect(detalhe).toHaveTextContent("impacto a confirmar no Delphi");
    expect(detalhe).toHaveTextContent("Provável bug");
    expect(screen.getByRole("link", { name: /NT 2025\.002 v1\.61 — UB01/ })).toHaveAttribute("href", "https://exemplo.invalid/nt");
    expect(screen.getByRole("link", { name: "Abrir o atendimento" })).toHaveAttribute("href", "/?c=77777777-7777-7777-7777-777777777777");

    const salvar = screen.getByRole("button", { name: "Salvar" });
    expect(salvar).toBeDisabled();
    const correcao = screen.getByLabelText("Correção");
    await user.type(correcao, "Ajustar o campo.");
    await user.click(salvar);
    await waitFor(() => expect(patches).toEqual([{ correcao: "Ajustar o campo." }]));
    expect(await screen.findByRole("status")).toHaveTextContent("Chamado salvo.");

    expect(screen.queryByRole("button", { name: /resolvido/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Especificar/ })).not.toBeInTheDocument(); // rascunho
    await user.click(screen.getByRole("button", { name: "Marcar como aberto" }));
    await waitFor(() => expect(patches.at(-1)).toEqual({ status: "aberto" }));
    expect(await screen.findByRole("button", { name: "Marcar como resolvido" })).toBeInTheDocument();
  });

  it("aberto vai para o Desenvolvimento na conversa ligada ao chamado", async () => {
    busca = new URLSearchParams(`id=${ID}`);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/chamados") return Response.json([{ ...RESUMO, status: "aberto" }]);
        if (url === `/api/chamados/${ID}/especificar` && init?.method === "POST") {
          return Response.json({ conversa_id: "12121212-1212-1212-1212-121212121212", status: "em_especificacao" });
        }
        return Response.json({ ...CHAMADO, status: "aberto" });
      }),
    );
    const user = userEvent.setup();
    render(<Chamados />);
    await user.click(await screen.findByRole("button", { name: "Especificar no Desenvolvimento" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/?c=12121212-1212-1212-1212-121212121212"));
  });

  it("mostra o erro da API ao mudar de status", async () => {
    busca = new URLSearchParams(`id=${ID}`);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/chamados") return Response.json([RESUMO]);
        if (init?.method === "PATCH") return Response.json({ detail: "não dá para ir de 'rascunho' para 'x'" }, { status: 409 });
        return Response.json(CHAMADO);
      }),
    );
    const user = userEvent.setup();
    render(<Chamados />);
    await user.click(await screen.findByRole("button", { name: "Marcar como descartado" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("não dá para ir de 'rascunho' para 'x'");
  });
});
