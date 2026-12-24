import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Aprovacoes } from "./aprovacoes";

const ESPEC = { id: "99999999-9999-9999-9999-999999999999", numero: 5, titulo: "Alíquota pela tabela", chamado_id: "66666666-6666-6666-6666-666666666666" };
const ALIQ = {
  id: 6,
  tributo: "IBS_UF",
  ambiente: "homologacao",
  vigencia_inicio: "2026-01-01",
  vigencia_fim: "2027-01-01",
  aliquota: "0.05",
  fonte_identificador: "NT 2025.002",
  fonte_versao: "1.61",
  fonte_dispositivo: "UB18-10, exceção 3",
};
const SOL = { id: 1, titulo: "Solução X", codigos: ["1026"], status: "ativa", analista: "Analista Fictício", aprovado_em: "2026-12-23T10:00:00Z", especificacao_id: ESPEC.id, especificacao_numero: 5 };

afterEach(() => vi.unstubAllGlobals());

describe("Aprovações", () => {
  it("exige o nome do analista e envia a decisão", async () => {
    const posts: { url: string; corpo: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === "POST") {
          posts.push({ url, corpo: JSON.parse(init.body as string) });
          return Response.json({ status: "aprovada" });
        }
        if (url === "/api/aprovacoes") return Response.json(posts.length ? { aliquotas: [ALIQ], especificacoes: [] } : { aliquotas: [ALIQ], especificacoes: [ESPEC] });
        return Response.json([SOL]);
      }),
    );
    const user = userEvent.setup();
    render(<Aprovacoes />);
    const aprovar = await screen.findByRole("button", { name: "Aprovar Especificação #5" });
    expect(screen.getByText(/IBS da UF 0.05%/).closest("li")).toHaveTextContent("em homologação, de 01/01/2026 até 01/01/2027");
    expect(screen.getByText(/de um chamado/)).toBeInTheDocument();
    expect(aprovar).toBeDisabled();

    await user.type(screen.getByLabelText("Seu nome (analista fiscal)"), "Analista Fictício");
    await user.click(aprovar);
    await waitFor(() =>
      expect(posts).toEqual([
        { url: `/api/aprovacoes/especificacao/${ESPEC.id}`, corpo: { analista: "Analista Fictício", decisao: "aprovar", nota: null } },
      ]),
    );
    expect(await screen.findByRole("status")).toHaveTextContent("Especificação #5: aprovada.");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Aprovar Especificação #5" })).not.toBeInTheDocument());
  });

  it("revogar exige motivo", async () => {
    const posts: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === "POST") {
          posts.push(JSON.parse(init.body as string));
          return Response.json({ detail: "solução já revogada" }, { status: 409 });
        }
        return url === "/api/aprovacoes" ? Response.json({ aliquotas: [], especificacoes: [] }) : Response.json([SOL]);
      }),
    );
    const user = userEvent.setup();
    render(<Aprovacoes />);
    expect(await screen.findByText("Nada aguardando aprovação.")).toBeInTheDocument();
    const revogar = await screen.findByRole("button", { name: "Revogar Solução X" });
    await user.type(screen.getByLabelText("Seu nome (analista fiscal)"), "Analista Fictício");
    expect(revogar).toBeDisabled();
    await user.type(screen.getByLabelText(/Nota da decisão/), "regra mudou");
    await user.click(revogar);
    expect(await screen.findByRole("alert")).toHaveTextContent("solução já revogada");
    expect(posts).toEqual([{ analista: "Analista Fictício", motivo: "regra mudou" }]);
  });
});
