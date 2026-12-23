/** fetch JSON da API (via proxy); erro com o `detail` da API quando houver. */
export async function pedir<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  const corpo = (await r.json().catch(() => null)) as (T & { detail?: unknown }) | null;
  if (!r.ok || corpo === null) {
    throw new Error(typeof corpo?.detail === "string" ? corpo.detail : `HTTP ${r.status}`);
  }
  return corpo;
}

export const mensagemDeErro = (e: unknown) => (e instanceof Error ? e.message : "falha de rede");

export function enviarJson(metodo: "POST" | "PATCH", corpo: unknown): RequestInit {
  return { method: metodo, headers: { "content-type": "application/json" }, body: JSON.stringify(corpo) };
}
