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

describe("Chat com XML colado", () => {
  const XML = `<?xml version="1.0"?><nfeProc><NFe><infNFe Id="NFe35"><emit><CNPJ>12345678000199</CNPJ></emit>${"<det/>".repeat(2000)}</infNFe></NFe></nfeProc>`;
  const ID = "33333333-3333-4333-8333-333333333333";

  it("manda o XML ao validador e o chat recebe só o id da análise", async () => {
    let enviadoAoChat = "";
    const fetchFalso = vi.fn(async (url: string, init?: RequestInit) => {
      if (url === "/api/xml/analisar") {
        const form = init?.body as FormData;
        expect(await (form.get("arquivo") as Blob).text()).toBe(XML);
        expect(form.get("data_referencia")).toMatch(/^\d{4}-\d{2}-\d{2}$/);
        return Response.json({ id: ID, documento: { modelo: 55, itens: 3 }, contagem: { erro: 2, aviso: 1, info: 0 } });
      }
      if (url === "/api/chat") {
        enviadoAoChat = JSON.parse(init?.body as string).mensagem;
        return new Response(
          sse(
            ["inicio", { conversa_id: "44444444-4444-4444-4444-444444444444", mensagem_usuario_id: 1, data_referencia: "2026-12-21" }],
            ["texto", { texto: "Há 2 rejeições." }],
            ["fim", { mensagem_id: 2, citacoes_validas: 0, citacoes_invalidas: 0, uso: {} }],
          ),
        );
      }
      throw new Error(`url inesperada ${url}`);
    });
    vi.stubGlobal("fetch", fetchFalso);
    const user = userEvent.setup();
    render(<Chat />);

    const campo = screen.getByLabelText("Sua pergunta");
    await user.click(campo);
    await user.paste(XML);

    expect(await screen.findByText("Há 2 rejeições.")).toBeInTheDocument();
    expect(campo).toHaveValue(""); // o XML não entrou no campo
    expect(enviadoAoChat).toContain(`análise de XML ${ID}`);
    expect(enviadoAoChat).not.toContain("12345678000199");
    // o balão mostra o resumo, sem o UUID
    const balao = screen.getByText(/XML de NF-e anexado \(3 itens\): 2 rejeições, 1 atenção, 0 informações/, { selector: "p" });
    expect(balao).not.toHaveTextContent(ID);
  });

  it("mostra o motivo quando o validador recusa o XML", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ detail: "o XML não é NF-e (55) nem NFC-e (65)" }, { status: 422 })),
    );
    const user = userEvent.setup();
    render(<Chat />);
    await user.click(screen.getByLabelText("Sua pergunta"));
    await user.paste(XML);
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível analisar o XML: o XML não é NF-e (55) nem NFC-e (65).");
  });

  it("texto comum colado continua indo para o campo", async () => {
    vi.stubGlobal("fetch", vi.fn());
    const user = userEvent.setup();
    render(<Chat />);
    const campo = screen.getByLabelText("Sua pergunta");
    await user.click(campo);
    await user.paste("O que é o grupo <gIBSCBS>?");
    expect(campo).toHaveValue("O que é o grupo <gIBSCBS>?");
    expect(fetch).not.toHaveBeenCalled();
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

describe("Chat nos modos", () => {
  const RESPOSTA_SUPORTE = [
    "## Causa",
    "Teste.",
    "## Mensagem para o cliente",
    "Prezado cliente, corrija o campo [[fonte:73921]].",
  ].join("\n");

  it("manda o modo escolhido, avisa encaminhamento e cria o rascunho de chamado", async () => {
    const pedidos: { url: string; corpo: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        pedidos.push({ url, corpo: init?.body ? JSON.parse(init.body as string) : null });
        if (url === "/api/chat") {
          return new Response(
            sse(
              ["inicio", { conversa_id: "33333333-3333-3333-3333-333333333333", mensagem_usuario_id: 1, data_referencia: "2026-12-23", modo: "suporte" }],
              ["texto", { texto: RESPOSTA_SUPORTE }],
              [
                "fim",
                {
                  mensagem_id: 7,
                  citacoes_validas: 0,
                  citacoes_invalidas: 0,
                  uso: {},
                  encaminhamento: { encaminhar: true, motivos: ["resposta sem fonte citada"] },
                  fontes: [],
                },
              ],
            ),
          );
        }
        if (url === "/api/chamados") return Response.json({ id: "44444444-4444-4444-4444-444444444444", numero: 12 }, { status: 201 });
        throw new Error(`url inesperada ${url}`);
      }),
    );
    const user = userEvent.setup();
    render(<Chat />);

    const suporte = screen.getByRole("radio", { name: "Suporte" });
    expect(suporte).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getByRole("radio", { name: "Desenvolvimento" }));
    expect(screen.getByRole("radio", { name: "Desenvolvimento" })).toHaveAttribute("aria-checked", "true");
    await user.click(suporte);

    await user.type(screen.getByLabelText("Sua pergunta"), "Rejeição 225{Enter}");
    expect(await screen.findByRole("note")).toHaveTextContent("Encaminhar a um analista fiscal. resposta sem fonte citada");
    expect(pedidos[0].corpo).toMatchObject({ modo: "suporte" });
    expect(screen.getByTestId("modo-da-conversa")).toHaveTextContent("Suporte");
    expect(screen.getByRole("button", { name: "Copiar mensagem para o cliente" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Criar rascunho de chamado" }));
    expect(await screen.findByRole("link", { name: /Chamado #12/ })).toHaveAttribute(
      "href",
      "/chamados?id=44444444-4444-4444-4444-444444444444",
    );
    expect(pedidos.at(-1)).toEqual({ url: "/api/chamados", corpo: { mensagem_id: 7 } });
  });

  it("no modo Desenvolvimento registra a especificação e não oferece ações de suporte", async () => {
    busca = new URLSearchParams("modo=desenvolvimento");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/api/especificacoes") {
          expect(JSON.parse(init?.body as string)).toEqual({ mensagem_id: 9 });
          return Response.json({ id: "88888888-8888-8888-8888-888888888888", numero: 4 }, { status: 201 });
        }
        expect(JSON.parse(init?.body as string)).toMatchObject({ modo: "desenvolvimento" });
        return new Response(
          sse(
            ["inicio", { conversa_id: "55555555-5555-5555-5555-555555555555", mensagem_usuario_id: 1, data_referencia: "2026-12-23", modo: "desenvolvimento" }],
            ["texto", { texto: RESPOSTA_SUPORTE }],
            ["fim", { mensagem_id: 9, citacoes_validas: 0, citacoes_invalidas: 0, uso: {}, encaminhamento: { encaminhar: false, motivos: [] }, fontes: [] }],
          ),
        );
      }),
    );
    const user = userEvent.setup();
    render(<Chat />);
    expect(screen.getByRole("radio", { name: "Desenvolvimento" })).toHaveAttribute("aria-checked", "true");
    await user.type(screen.getByLabelText("Sua pergunta"), "Compare as versões{Enter}");
    expect(await screen.findByText("Teste.")).toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Criar rascunho de chamado" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Copiar mensagem para o cliente" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Registrar especificação" }));
    expect(await screen.findByRole("link", { name: /Especificação #4/ })).toHaveAttribute(
      "href",
      "/especificacoes?id=88888888-8888-8888-8888-888888888888",
    );
  });
});
