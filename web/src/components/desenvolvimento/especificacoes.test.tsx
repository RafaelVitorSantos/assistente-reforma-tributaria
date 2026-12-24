import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Especificacoes } from "./especificacoes";

let busca = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/especificacoes",
  useSearchParams: () => busca,
}));

const ID = "99999999-9999-9999-9999-999999999999";
const RESUMO = { id: ID, numero: 5, status: "rascunho", titulo: "Novo campo X03", chamado_id: null, criado_em: "2026-12-23T10:00:00Z" };
const ESPEC = {
  ...RESUMO,
  conversa_id: "77777777-7777-7777-7777-777777777777",
  mensagem_id: 9,
  secoes: { campos: "| X03 |", fonte: "NT 2099.002 v1.20" },
  fontes: [{ tipo: "trecho", id: 1, norma: "NT 2099.002", tipo_documento: "nt", versao: "1.20", secao: "regra C", url_oficial: "https://exemplo.invalid/nt" }],
  impacto_sistema: "impacto a confirmar no Delphi",
  analista: null,
  decidido_em: null,
  nota_decisao: null,
  faltando: ["Regras de validação", "Cálculos"],
};

beforeEach(() => {
  busca = new URLSearchParams(`id=${ID}`);
});
afterEach(() => vi.unstubAllGlobals());

describe("Especificações", () => {
  it("mostra o que falta, salva a seção e envia para aprovação", async () => {
    const patches: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/especificacoes") return Response.json([RESUMO]);
        if (init?.method === "PATCH") {
          const corpo = JSON.parse(init.body as string);
          patches.push(corpo);
          if (corpo.status) return Response.json({ ...ESPEC, faltando: [], status: corpo.status });
          return Response.json({ ...ESPEC, secoes: { ...ESPEC.secoes, ...corpo.secoes }, faltando: ["Cálculos"] });
        }
        return Response.json(ESPEC);
      }),
    );
    const user = userEvent.setup();
    render(<Especificacoes />);
    const detalhe = await screen.findByRole("region", { name: "Especificação 5" });
    expect(screen.getByRole("note")).toHaveTextContent("Regras de validação, Cálculos");
    expect(detalhe).toHaveTextContent("impacto a confirmar no Delphi");
    expect(screen.getByRole("link", { name: /NT 2099\.002 v1\.20 — regra C/ })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Regras de validação"), "Regra C");
    expect(screen.getByRole("button", { name: "Enviar para aprovação" })).toBeDisabled(); // salvar antes
    await user.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(patches).toEqual([{ secoes: { regras_de_validacao: "Regra C" } }]));
    expect(await screen.findByRole("note")).toHaveTextContent("Cálculos");

    await user.click(screen.getByRole("button", { name: "Enviar para aprovação" }));
    expect(await screen.findByText("Aguardando aprovação", { selector: "[data-slot=badge], span" })).toBeInTheDocument();
    expect(patches.at(-1)).toEqual({ status: "aguardando_aprovacao" });
    expect(screen.getByLabelText("Campos")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Retirar da aprovação" })).toBeInTheDocument();
  });

  it("aprovada fica só leitura e mostra o analista", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/especificacoes"
          ? Response.json([{ ...RESUMO, status: "aprovada" }])
          : Response.json({ ...ESPEC, status: "aprovada", faltando: [], analista: "Analista Fictício", decidido_em: "2026-12-23T12:00:00Z" }),
      ),
    );
    render(<Especificacoes />);
    expect(await screen.findByText(/Aprovada por Analista Fictício em 23\/12\/2026/)).toBeInTheDocument();
    expect(screen.getByLabelText("Título")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /aprovação|rascunho/ })).not.toBeInTheDocument();
  });

  it("mostra o motivo quando a API recusa o envio", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/especificacoes") return Response.json([RESUMO]);
        if (init?.method === "PATCH") return Response.json({ detail: "sem fonte citada: a especificação não vai para aprovação" }, { status: 422 });
        return Response.json({ ...ESPEC, faltando: [] });
      }),
    );
    const user = userEvent.setup();
    render(<Especificacoes />);
    await user.click(await screen.findByRole("button", { name: "Enviar para aprovação" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("sem fonte citada");
  });
});
