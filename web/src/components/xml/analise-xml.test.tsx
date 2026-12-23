import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AnaliseXml, DadosUsados, perguntaDoAchado, type Achado, type Analise, type Atualizacao } from "./analise-xml";

const ACHADO: Achado = {
  codigo: "UB56-10",
  mensagem: "Alíquota da CBS (pCBS) diferente do exigido para documentos emitidos em 2026",
  item: 1,
  caminho: "/NFe/infNFe/det[1]/imposto/IBSCBS/gIBSCBS/gCBS/pCBS",
  encontrado: "1.0000",
  esperado: "0.9",
  severidade: "erro",
  icone: "🔴",
  regra_trecho_id: 80506,
  situacao_da_regra: { situacao: "definida", desde: "2026-10-05", nt: "NT 2025.002 v1.53" },
};

const ANALISE: Analise = {
  id: "11111111-1111-1111-1111-111111111111",
  data_referencia: "2026-11-30",
  documento: {
    modelo: 55,
    versao_leiaute: "4.00",
    chave_de_acesso: "351611**************550010000001231000000019",
    crt: 3,
    uf: "SP",
    data_emissao: "2026-11-20",
    finalidade: 1,
    emitente: "12.345.***/****-**",
    destinatario: "98.765.***/****-**",
    itens: 1,
    itens_com_ibscbs: 1,
  },
  xsd: { pacote: "PL_010h_v1.03", valido: true, sem_assinatura: true, erros: [] },
  achados: [ACHADO],
  contagem: { erro: 1, aviso: 0, info: 0 },
  regras_avaliadas: ["UB56-10"],
  regras_que_nao_se_aplicam: {},
  recalculo: { itens: [], totais: { vIBS: { informado: "1.00", soma_dos_itens: "1.00" } } },
  limites: ["Cobertura: 20 das regras da NT 2025.002."],
};

afterEach(() => vi.unstubAllGlobals());

describe("AnaliseXml", () => {
  it("envia o XML, mostra o diagnóstico e leva o achado ao chat", async () => {
    const fetchFalso = vi.fn(async (_url: string, init?: RequestInit) => {
      const form = init?.body as FormData;
      expect((form.get("arquivo") as File).name).toBe("nfe.xml");
      expect(form.get("data_referencia")).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      return Response.json(ANALISE);
    });
    vi.stubGlobal("fetch", fetchFalso);
    const user = userEvent.setup();
    const { container } = render(<AnaliseXml />);

    await user.upload(
      container.querySelector("input[type=file]") as HTMLInputElement,
      new File(["<NFe/>"], "nfe.xml", { type: "text/xml" }),
    );

    expect(await screen.findByRole("heading", { name: /Achados/ })).toBeInTheDocument();
    expect(fetchFalso.mock.calls[0][0]).toBe("/api/xml/analisar");
    expect(screen.getByText("UB56-10")).toBeInTheDocument();
    expect(screen.getByText("1.0000")).toBeInTheDocument();
    expect(screen.getByText(/definida desde 05\/10\/2026/)).toBeInTheDocument();
    expect(screen.getByText("12.345.***/****-**")).toBeInTheDocument();
    expect(screen.getByText(/sem assinatura digital/)).toBeInTheDocument();
    const explicar = screen.getByRole("link", { name: "Explicar o achado UB56-10 com IA" });
    const href = explicar.getAttribute("href") ?? "";
    expect(href.startsWith("/?pergunta=")).toBe(true);
    expect(decodeURIComponent(href)).toContain(ANALISE.id);
    expect(decodeURIComponent(href)).toContain("data=2026-11-30");
  });

  it("mostra o erro da API e recusa arquivo grande", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ detail: "não é uma NF-e/NFC-e" }, { status: 422 })));
    const user = userEvent.setup();
    const { container } = render(<AnaliseXml />);
    const campo = () => container.querySelector("input[type=file]") as HTMLInputElement;
    await user.upload(campo(), new File(["x"], "a.xml"));
    expect(await screen.findByRole("alert")).toHaveTextContent("não é uma NF-e/NFC-e");
    const grande = new File([new Uint8Array(5 * 1024 * 1024 + 1)], "grande.xml");
    await user.upload(campo(), grande);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("limite de 5 MB"));
  });

  it("documento sem achados diz quantas regras passaram", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json({ ...ANALISE, achados: [], contagem: { erro: 0, aviso: 0, info: 0 } })),
    );
    const user = userEvent.setup();
    const { container } = render(<AnaliseXml />);
    await user.upload(container.querySelector("input[type=file]") as HTMLInputElement, new File(["x"], "a.xml"));
    expect(await screen.findByText(/Nenhuma das 1 regras avaliadas/)).toBeInTheDocument();
  });
});

describe("perguntaDoAchado", () => {
  it("cita o código, o item e o id da análise", () => {
    expect(perguntaDoAchado(ACHADO, ANALISE.id)).toContain(`UB56-10 do item 1 da análise de XML ${ANALISE.id}`);
  });
});

describe("DadosUsados", () => {
  const EM_DIA: Atualizacao = {
    pacote_xsd: "PL_010h_v1.03",
    pacote_xsd_publicado_em: "2026-11-13",
    ultima_coleta: "2026-12-21T07:05:00+00:00",
    coleta_atrasada: false,
    curadoria_pendente: 0,
  };

  it("mostra o pacote e a coleta, sem alerta quando está em dia", () => {
    render(<DadosUsados u={EM_DIA} />);
    expect(screen.getByLabelText("Dados usados na análise")).toHaveTextContent(
      "leiaute do pacote PL_010h_v1.03 (publicado em 13/11/2026); situação das regras, tabelas e avisos coletados em 21/12/2026, 04:05",
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("alerta coleta atrasada ou inexistente e conta a curadoria pendente", () => {
    const { rerender } = render(<DadosUsados u={{ ...EM_DIA, coleta_atrasada: true, curadoria_pendente: 2 }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("podem estar desatualizadas: a última coleta completa das fontes oficiais foi em 21/12/2026, 04:05");
    expect(screen.getByText(/2 itens aguardam curadoria/)).toBeInTheDocument();
    rerender(<DadosUsados u={{ ...EM_DIA, ultima_coleta: null, coleta_atrasada: true }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("não há registro de coleta completa");
  });
});
