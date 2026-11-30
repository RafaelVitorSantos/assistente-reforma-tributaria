import "server-only";

export type StatusApi =
  | { ok: true; checks: Record<string, string> }
  | { ok: false; motivo: string; checks?: Record<string, string> };

/** URL da API vista pelo servidor Next (dentro do docker: http://api:8000). Lida em runtime. */
export function apiUrl(): string {
  return process.env.API_URL ?? "http://localhost:8000";
}

export function interpretarReadiness(httpStatus: number, corpo: unknown): StatusApi {
  const checks =
    corpo && typeof corpo === "object" && "checks" in corpo
      ? (corpo.checks as Record<string, string>)
      : undefined;
  if (httpStatus === 200 && checks) return { ok: true, checks };
  return { ok: false, motivo: `HTTP ${httpStatus}`, checks };
}

export async function buscarStatusApi(): Promise<StatusApi> {
  try {
    const resp = await fetch(`${apiUrl()}/health/ready`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    return interpretarReadiness(resp.status, await resp.json().catch(() => null));
  } catch (erro) {
    return { ok: false, motivo: erro instanceof Error ? erro.message : "falha de rede" };
  }
}

// ---- explorador de fontes (GET /fontes, GET /fontes/diff) ----

export type VersaoFonte = {
  documento_id: number;
  versao: string;
  data_publicacao: string | null;
  vigencia_inicio: string | null;
  vigencia_fim: string | null;
  status: string;
  situacao: string;
  trechos: number;
  trechos_vigentes: number;
  url_oficial: string;
};

export type Fonte = {
  identificador: string;
  tipo: string;
  orgao: string;
  titulo: string | null;
  versoes: VersaoFonte[];
};

export type Diferenca = {
  chave: string;
  dispositivo: string;
  tipo: "criado" | "alterado" | "removido";
  id_anterior: number | null;
  texto_anterior: string | null;
  id_novo: number | null;
  texto_novo: string | null;
};

export type DiffNt = {
  de: { documento_id: number; identificador: string; versao: string; data_publicacao: string | null };
  para: { documento_id: number; identificador: string; versao: string; data_publicacao: string | null };
  contagem: Record<"criado" | "alterado" | "removido", number>;
  diferencas: Diferenca[];
};

async function getJson<T>(caminho: string): Promise<T> {
  const resp = await fetch(`${apiUrl()}${caminho}`, { cache: "no-store", signal: AbortSignal.timeout(15000) });
  if (!resp.ok) {
    const corpo = (await resp.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(typeof corpo?.detail === "string" ? corpo.detail : `HTTP ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export function buscarFontes(data?: string): Promise<{ data_referencia: string; fontes: Fonte[] }> {
  return getJson(`/fontes${data ? `?data=${encodeURIComponent(data)}` : ""}`);
}

export function buscarDiff(de: number, para: number): Promise<DiffNt> {
  return getJson(`/fontes/diff?de=${de}&para=${para}`);
}
