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
