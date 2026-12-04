import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ListaConversas } from "./lista-conversas";

const push = vi.fn();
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

describe("ListaConversas", () => {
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
    render(<ListaConversas />);
    expect(await screen.findByText("Alíquota da CBS")).toBeInTheDocument();
    expect(screen.getByText("NFC-e do Simples").closest("button")).toHaveAttribute("aria-current", "page");
    await userEvent.click(screen.getByText("Alíquota da CBS"));
    expect(push).toHaveBeenCalledWith(`/?c=${B}`);
  });

  it("renomeia pelo teclado", async () => {
    render(<ListaConversas />);
    await screen.findByText("Alíquota da CBS");
    await userEvent.click(screen.getByRole("button", { name: "Renomear a conversa Alíquota da CBS" }));
    const campo = screen.getByLabelText("Novo título da conversa");
    await userEvent.clear(campo);
    await userEvent.type(campo, "CBS 2026{Enter}");
    expect(await screen.findByText("CBS 2026")).toBeInTheDocument();
    const patch = chamadas.find((c) => c.method === "PATCH");
    expect(patch?.url).toBe(`/api/conversas/${B}`);
    expect(JSON.parse(patch?.body ?? "{}")).toEqual({ titulo: "CBS 2026" });
  });

  it("pede confirmação antes de apagar e volta ao início se era a aberta", async () => {
    render(<ListaConversas />);
    await screen.findByText("NFC-e do Simples");
    await userEvent.click(screen.getByRole("button", { name: "Apagar a conversa NFC-e do Simples" }));
    expect(chamadas.some((c) => c.method === "DELETE")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Apagar" }));
    await waitFor(() => expect(screen.queryByText("NFC-e do Simples")).not.toBeInTheDocument());
    expect(chamadas.find((c) => c.method === "DELETE")?.url).toBe(`/api/conversas/${A}`);
    expect(push).toHaveBeenCalledWith("/");
  });
});
