import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { agruparConversas, Sidebar, type ConversaResumo } from "./sidebar";

const push = vi.fn();
vi.mock("@/components/theme-toggle", () => ({ ThemeToggle: () => null }));
let busca = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
  useSearchParams: () => busca,
}));

const A = "11111111-1111-1111-1111-111111111111";
const B = "22222222-2222-2222-2222-222222222222";
const agora = new Date().toISOString();

function conversas() {
  return [
    { id: B, titulo: "Alíquota da CBS", atualizado_em: agora, mensagens: 2 },
    { id: A, titulo: "NFC-e do Simples", atualizado_em: agora, mensagens: 4 },
  ];
}

describe("Sidebar", () => {
  const chamadas: { url: string; method: string; body?: string }[] = [];

  beforeEach(() => {
    chamadas.length = 0;
    push.mockClear();
    busca = new URLSearchParams({ c: A });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        chamadas.push({ url, method: init?.method ?? "GET", body: init?.body as string | undefined });
        if (!init?.method) return Response.json(conversas());
        return new Response(null, { status: init.method === "DELETE" ? 204 : 200 });
      }),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("lista as conversas e marca a aberta", async () => {
    render(<Sidebar aberta={false} recolhida={false} aoFechar={() => {}} aoRecolher={() => {}} />);
    expect(await screen.findByText("Alíquota da CBS")).toBeInTheDocument();
    expect(screen.getByText("NFC-e do Simples").closest("button")).toHaveAttribute("aria-current", "page");
    await userEvent.click(screen.getByText("Alíquota da CBS"));
    expect(push).toHaveBeenCalledWith(`/?c=${B}`);
  });

  it("busca nos títulos e avisa quando nada confere", async () => {
    render(<Sidebar aberta={false} recolhida={false} aoFechar={() => {}} aoRecolher={() => {}} />);
    await screen.findByText("Alíquota da CBS");
    await userEvent.click(screen.getByRole("button", { name: "Buscar conversas" }));
    const campo = screen.getByLabelText("Buscar nos títulos das conversas");
    await userEvent.type(campo, "simples");
    expect(screen.queryByText("Alíquota da CBS")).not.toBeInTheDocument();
    expect(screen.getByText("NFC-e do Simples")).toBeInTheDocument();
    await userEvent.clear(campo);
    await userEvent.type(campo, "zzz");
    expect(screen.getByText(/Nenhuma conversa com/)).toBeInTheDocument();
  });

  it("renomeia pelo teclado", async () => {
    render(<Sidebar aberta={false} recolhida={false} aoFechar={() => {}} aoRecolher={() => {}} />);
    await screen.findByText("Alíquota da CBS");
    await userEvent.click(screen.getByRole("button", { name: "Opções da conversa Alíquota da CBS" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Renomear" }));
    const campo = screen.getByLabelText("Novo título da conversa");
    await userEvent.clear(campo);
    await userEvent.type(campo, "CBS 2026{Enter}");
    expect(await screen.findByText("CBS 2026")).toBeInTheDocument();
    const patch = chamadas.find((c) => c.method === "PATCH");
    expect(patch?.url).toBe(`/api/conversas/${B}`);
    expect(JSON.parse(patch?.body ?? "{}")).toEqual({ titulo: "CBS 2026" });
  });

  it("pede confirmação antes de apagar e volta ao início se era a aberta", async () => {
    render(<Sidebar aberta={false} recolhida={false} aoFechar={() => {}} aoRecolher={() => {}} />);
    await screen.findByText("NFC-e do Simples");
    await userEvent.click(screen.getByRole("button", { name: "Opções da conversa NFC-e do Simples" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Excluir" }));
    expect(chamadas.some((c) => c.method === "DELETE")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: /^Excluir$/ }));
    await waitFor(() => expect(screen.queryByText("NFC-e do Simples")).not.toBeInTheDocument());
    expect(chamadas.find((c) => c.method === "DELETE")?.url).toBe(`/api/conversas/${A}`);
    expect(push).toHaveBeenCalledWith("/");
  });
});

describe("agruparConversas", () => {
  const agora = new Date(2026, 11, 4, 15, 0); // 04/12/2026 15:00
  const c = (id: string, d: Date): ConversaResumo => ({ id, titulo: id, atualizado_em: d.toISOString(), mensagens: 2 });

  it("separa Hoje, Últimos 7 dias e Mais antigos e omite grupo vazio", () => {
    const g = agruparConversas(
      [
        c("hoje-cedo", new Date(2026, 11, 4, 0, 5)),
        c("ontem", new Date(2026, 11, 3, 23, 59)),
        c("seis-dias", new Date(2026, 10, 28, 12, 0)),
        c("antiga", new Date(2026, 10, 1, 12, 0)),
      ],
      agora,
    );
    expect(g.map((x) => [x.titulo, x.itens.map((i) => i.id)])).toEqual([
      ["Hoje", ["hoje-cedo"]],
      ["Últimos 7 dias", ["ontem", "seis-dias"]],
      ["Mais antigos", ["antiga"]],
    ]);
    expect(agruparConversas([c("a", new Date(2026, 11, 4, 9, 0))], agora).map((x) => x.titulo)).toEqual(["Hoje"]);
  });
});
