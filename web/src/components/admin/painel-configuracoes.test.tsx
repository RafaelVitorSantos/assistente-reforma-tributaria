import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PainelConfiguracoes, type Configuracao } from "./painel-configuracoes";

const SEM_CREDENCIAL: Configuracao = {
  editavel: true,
  modo: null,
  credencial_final: null,
  modelo: "claude-sonnet-5-5",
  coletor_hora: 4,
  versao: "v0.2.1",
  pode_abrir_login: true,
  pode_atualizar: true,
};

function api(estado: Configuracao, respostas: Record<string, () => Response> = {}) {
  const chamadas: { url: string; corpo: unknown }[] = [];
  const f = vi.fn(async (url: string, init?: RequestInit) => {
    chamadas.push({ url, corpo: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (respostas[url]) return respostas[url]();
    return Response.json(estado);
  });
  vi.stubGlobal("fetch", f);
  return chamadas;
}

afterEach(() => vi.unstubAllGlobals());

describe("PainelConfiguracoes", () => {
  it("sem credencial: abre o login, salva o token e mostra conectado", async () => {
    const conectado = { ...SEM_CREDENCIAL, modo: "assinatura" as const, credencial_final: "abcd" };
    const chamadas = api(SEM_CREDENCIAL, {
      "/api/admin/configuracao/abrir-login": () => Response.json({ ok: true }),
      "/api/admin/configuracao/credencial": () => Response.json(conectado),
    });
    const user = userEvent.setup();
    render(<PainelConfiguracoes />);

    expect(await screen.findByText("Não configurado")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Entrar na minha conta do Claude/ }));
    expect(await screen.findByText(/Abrimos uma janela do Claude/)).toBeInTheDocument();

    const salvar = screen.getByRole("button", { name: /Salvar e testar/ });
    expect(salvar).toBeDisabled();
    await user.type(screen.getByLabelText("Token da assinatura"), "  sk-ant-oat01-xxxxxxxxxxxxxxxxxxxxabcd ");
    await user.click(salvar);

    expect(await screen.findByText(/Conectado\. O chat/)).toBeInTheDocument();
    expect(screen.getByText(/Assinatura · termina em abcd/)).toBeInTheDocument();
    expect(chamadas.find((c) => c.url.endsWith("/credencial"))?.corpo).toEqual({
      modo: "assinatura",
      valor: "sk-ant-oat01-xxxxxxxxxxxxxxxxxxxxabcd",
    });
    expect(screen.queryByLabelText("Token da assinatura")).not.toBeInTheDocument();
  });

  it("mostra o motivo quando o Claude recusa a chave", async () => {
    api(SEM_CREDENCIAL, {
      "/api/admin/configuracao/credencial": () =>
        Response.json({ detail: "o Claude não aceitou a credencial: 401" }, { status: 422 }),
    });
    const user = userEvent.setup();
    render(<PainelConfiguracoes />);
    await user.click(await screen.findByLabelText(/Chave da API da Anthropic/));
    await user.type(screen.getByLabelText("Chave da API"), "sk-ant-api03-yyyyyyyyyyyyyyyyyyyy");
    await user.click(screen.getByRole("button", { name: /Salvar e testar/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("o Claude não aceitou a credencial: 401");
  });

  it("com credencial: testa a conexão e troca a hora da coleta", async () => {
    const conectado = { ...SEM_CREDENCIAL, modo: "api" as const, credencial_final: "wxyz" };
    const chamadas = api(conectado, {
      "/api/admin/configuracao/testar": () => Response.json({ ok: true }),
      "/api/admin/configuracao/coleta": () => Response.json({ ...conectado, coletor_hora: 22 }),
    });
    const user = userEvent.setup();
    render(<PainelConfiguracoes />);
    await user.click(await screen.findByRole("button", { name: /Testar conexão/ }));
    expect(await screen.findByText(/O Claude respondeu/)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/Horário/), "22");
    await user.click(screen.getByRole("button", { name: "Salvar" }));
    expect(await screen.findByText(/às 22:00/)).toBeInTheDocument();
    expect(chamadas.find((c) => c.url.endsWith("/coleta"))?.corpo).toEqual({ hora: 22 });
  });

  it("fora do instalador do Windows fica só leitura", async () => {
    api({ ...SEM_CREDENCIAL, editavel: false, pode_abrir_login: false, pode_atualizar: false });
    render(<PainelConfiguracoes />);
    expect(await screen.findByRole("note")).toHaveTextContent("só para consulta");
    expect(screen.queryByLabelText("Token da assinatura")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Atualizar ChatRT/ })).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Horário/)).toBeDisabled();
  });

  it("atualizar pede confirmação e dispara o atualizador", async () => {
    const chamadas = api(SEM_CREDENCIAL, {
      "/api/admin/configuracao/atualizar": () => Response.json({ ok: true }),
    });
    vi.stubGlobal("confirm", vi.fn(() => true));
    const user = userEvent.setup();
    render(<PainelConfiguracoes />);
    await user.click(await screen.findByRole("button", { name: /Atualizar ChatRT/ }));
    await waitFor(() => expect(chamadas.some((c) => c.url.endsWith("/atualizar"))).toBe(true));
    expect(await screen.findByText(/Esta página volta sozinha/)).toBeInTheDocument();
  });
});
