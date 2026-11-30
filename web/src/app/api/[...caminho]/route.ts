/**
 * Proxy do navegador para a API (que fica na rede interna do compose, sem CORS público).
 *
 * Só repassa as rotas que a interface usa. O corpo do POST /chat segue em streaming (SSE),
 * e o cancelamento do navegador (fechar a aba, "Parar") cancela a chamada à API, que encerra o
 * turno do LLM (ADR 0017).
 */
import type { NextRequest } from "next/server";

import { apiUrl } from "@/lib/api";

const PERMITIDAS: Record<string, RegExp> = {
  GET: /^(conversas\/[0-9a-f-]{36}|trechos\/\d+|documentos\/\d+|fontes|fontes\/diff)$/,
  POST: /^chat$/,
};

async function repassar(req: NextRequest, caminho: string[]): Promise<Response> {
  const rota = caminho.join("/");
  if (!PERMITIDAS[req.method]?.test(rota)) {
    return Response.json({ detail: "rota não encontrada" }, { status: 404 });
  }
  const destino = `${apiUrl()}/${rota}${req.nextUrl.search}`;
  let resp: Response;
  try {
    resp = await fetch(destino, {
      method: req.method,
      headers: { "content-type": "application/json", accept: req.headers.get("accept") ?? "*/*" },
      body: req.method === "POST" ? await req.text() : undefined,
      signal: req.signal,
      cache: "no-store",
    });
  } catch (erro) {
    if (req.signal.aborted) return new Response(null, { status: 499 });
    const motivo = erro instanceof Error ? erro.message : "falha de rede";
    return Response.json({ detail: `API indisponível: ${motivo}` }, { status: 502 });
  }
  const headers = new Headers({
    "content-type": resp.headers.get("content-type") ?? "application/json",
    "cache-control": "no-store",
  });
  if (headers.get("content-type")?.startsWith("text/event-stream")) {
    headers.set("x-accel-buffering", "no");
  }
  return new Response(resp.body, { status: resp.status, headers });
}

export async function GET(req: NextRequest, ctx: RouteContext<"/api/[...caminho]">) {
  return repassar(req, (await ctx.params).caminho);
}

export async function POST(req: NextRequest, ctx: RouteContext<"/api/[...caminho]">) {
  return repassar(req, (await ctx.params).caminho);
}
