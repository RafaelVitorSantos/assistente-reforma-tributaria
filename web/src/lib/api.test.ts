import { describe, expect, it } from "vitest";

import { interpretarReadiness } from "./api";

describe("interpretarReadiness", () => {
  it("considera pronta só com HTTP 200 e checks", () => {
    const corpo = { status: "ok", checks: { database: "ok", pgvector: "0.8.7", migration: "0001" } };
    expect(interpretarReadiness(200, corpo)).toEqual({ ok: true, checks: corpo.checks });
  });

  it("repassa os checks quando a API responde 503", () => {
    const corpo = { status: "indisponivel", checks: { database: "erro" } };
    expect(interpretarReadiness(503, corpo)).toEqual({
      ok: false,
      motivo: "HTTP 503",
      checks: { database: "erro" },
    });
  });

  it("tolera corpo inválido", () => {
    expect(interpretarReadiness(502, null)).toEqual({ ok: false, motivo: "HTTP 502", checks: undefined });
  });
});
