import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Chat } from "./chat";
import { Resposta } from "./resposta";

const replace = vi.fn();
let busca = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  usePathname: () => "/",
  useSearchParams: () => busca,
}));

function sse(...eventos: [string, unknown][]): string {
  return eventos.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");
}

const CITACAO = {
  id: 73921,
  norma: "LC 214/2025",
  versao: "planalto-2026-11-29",
  caminho: "art. 346",
  vigencia_inicio: "2026-01-01",
  vigencia_fim: null,
  url_oficial: "https://www.planalto.gov.br/x",
};

const DETALHE = {
  id: 73921,
  data_referencia: "2026-11-29",
  vigente_na_data: true,
  documento: {
    tipo: "lc",
    identificador: "LC 214/2025",
    versao: "planalto-2026-11-29",
    titulo: null,
    orgao: "Presidência da República",
    data_publicacao: "2025-01-16",
    status: "ativo",
    url_oficial: "https://www.planalto.gov.br/x",
  },
  dispositivo: "art. 346",
  texto: "Art. 346. (...) a CBS será cobrada mediante aplicação da alíquota de 0,9%.",
  contexto: null,
  vigencia: { inicio: "2026-01-01", fim: null },
  redacao: null,
  alterado_por: null,
  historico: [],
};

beforeEach(() => {
  busca = new URLSearchParams();
  replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("Chat", () => {
  it("envia, mostra a ferramenta, o texto com chip e abre o painel da fonte", async () => {
    const fetchFalso = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/chat") {
        const corpo = JSON.parse(init?.body as string);
        expect(corpo).toMatchObject({ mensagem: "Qual a alíquota da CBS?", conversa_id: null });
        expect(corpo.data_referencia).toMatch(/^\d{4}-\d{2}-\d{2}$/);
        return new Response(
          sse(
            ["inicio", { conversa_id: "11111111-1111-1111-1111-111111111111", mensagem_usuario_id: 1, data_referencia: corpo.data_referencia }],
            ["ferramenta", { nome: "buscar_legislacao", estado: "chamada", erro: false, entrada: { consulta: "alíquota CBS 2026" } }],
            ["ferramenta", { nome: "buscar_legislacao", estado: "resultado", erro: false, entrada: null }],
            ["citacao", CITACAO],
            ["texto", { texto: "A CBS é de **0,9%** [[fonte:73921]]." }],
            ["fim", { mensagem_id: 2, citacoes_validas: 1, citacoes_invalidas: 0, uso: {} }],
          ),
        );
      }
      if (url.startsWith("/api/trechos/73921")) return Response.json(DETALHE);
      throw new Error(`url inesperada ${url}`);
    });
    vi.stubGlobal("fetch", fetchFalso);
    const user = userEvent.setup();
    render(<Chat />);

    await user.type(screen.getByLabelText("Sua pergunta"), "Qual a alíquota da CBS?{Enter}");

    const chip = await screen.findByRole("button", { name: /Fonte 1: art\. 346 · LC 214\/2025/ });
    expect(screen.getByText(/Buscando na legislação: “alíquota CBS 2026”/)).toBeInTheDocument();
    expect(screen.getByText("0,9%").tagName).toBe("STRONG");
    expect(replace).toHaveBeenCalledWith("/?c=11111111-1111-1111-1111-111111111111", { scroll: false });

    await user.click(chip);
    const painel = await screen.findByRole("complementary", { name: "Fonte citada" });
    await waitFor(() => expect(painel).toHaveTextContent("a CBS será cobrada mediante aplicação da alíquota de 0,9%"));
    expect(painel).toHaveTextContent("vigente em");
    expect(screen.getByRole("link", { name: /Abrir na fonte oficial/ })).toHaveAttribute("href", "https://www.planalto.gov.br/x");

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("complementary", { name: "Fonte citada" })).not.toBeInTheDocument();
  });

  it("avisa citação removida e mostra erro da API", async () => {
    let chamada = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        chamada++;
        if (chamada === 1) {
          return new Response(
            sse(
              ["inicio", { conversa_id: "22222222-2222-2222-2222-222222222222", mensagem_usuario_id: 1, data_referencia: "2026-11-29" }],
              ["texto", { texto: "Resposta sem a fonte inventada." }],
              ["citacao_removida", { marcador: "fonte:999" }],
              ["fim", { mensagem_id: 2, citacoes_validas: 0, citacoes_invalidas: 1, uso: {} }],
            ),
          );
        }
        return Response.json({ detail: "LLM_PROVIDER=agent_sdk exige CLAUDE_CODE_OAUTH_TOKEN no .env" }, { status: 503 });
      }),
    );
    const user = userEvent.setup();
    render(<Chat />);
    await user.type(screen.getByLabelText("Sua pergunta"), "x{Enter}");
    expect(await screen.findByText(/1 citação inválida .* foi removida/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Sua pergunta"), "y{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("CLAUDE_CODE_OAUTH_TOKEN");
  });
});

describe("Resposta", () => {
  it("renderiza tabela Markdown e não interpreta HTML do modelo", () => {
    render(
      <Resposta
        texto={"| CRT | Situação |\n|---|---|\n| 3 | Definida [[fonte:5]] |\n\n<img src=x onerror=alert(1)>"}
        citacoes={{}}
        aoAbrirFonte={() => {}}
      />,
    );
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Fonte 1: fonte 5/ })).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
  });
});
