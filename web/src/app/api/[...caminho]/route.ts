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
  GET: /^(conversas|conversas\/[0-9a-f-]{36}|trechos\/\d+|documentos\/\d+|fontes|fontes\/diff|fontes\/nt|xml\/analises\/[0-9a-f-]{36}|chamados|chamados\/[0-9a-f-]{36}|especificacoes|especificacoes\/[0-9a-f-]{36}|aprovacoes|solucoes|mensagens\/\d+\/secoes|admin\/ingestao|admin\/configuracao)$/,
  POST: /^(chat|chamados|chamados\/[0-9a-f-]{36}\/especificar|especificacoes|aprovacoes\/(aliquota\/\d+|especificacao\/[0-9a-f-]{36}|solucao\/\d+\/revogar)|xml\/analisar|admin\/coleta|admin\/curadoria\/\d+\/desfazer|admin\/configuracao\/(credencial|testar|coleta|abrir-login|atualizar))$/,
  PATCH: /^(conversas|chamados|especificacoes)\/[0-9a-f-]{36}$/,
  DELETE: /^conversas\/[0-9a-f-]{36}$/,
};

const LIMITE_UPLOAD = 6 * 1024 * 1024; // 5 MB do XML + o envelope do multipart

async function repassar(req: NextRequest, caminho: string[]): Promise<Response> {
  const rota = caminho.join("/");
  if (!PERMITIDAS[req.method]?.test(rota)) {
    return Response.json({ detail: "rota não encontrada" }, { status: 404 });
  }
  const destino = `${apiUrl()}/${rota}${req.nextUrl.search}`;
  const upload = rota === "xml/analisar"; // multipart: repassa o tipo (com o boundary) e os bytes
  if (upload && Number(req.headers.get("content-length") ?? 0) > LIMITE_UPLOAD) {
    return Response.json({ detail: "o arquivo passa do limite de 5 MB" }, { status: 413 });
  }
  let resp: Response;
  try {
    resp = await fetch(destino, {
      method: req.method,
      headers: {
        "content-type": upload ? (req.headers.get("content-type") ?? "") : "application/json",
        accept: req.headers.get("accept") ?? "*/*",
        // token de administração: vem do ambiente do servidor Next, nunca do navegador
        ...((rota.startsWith("admin/") || rota.startsWith("aprovacoes/")) && process.env.ADMIN_TOKEN
          ? { "x-admin-token": process.env.ADMIN_TOKEN }
          : {}),
      },
      body: req.method === "GET" || req.method === "DELETE" ? undefined : upload ? await req.arrayBuffer() : await req.text(),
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

export async function PATCH(req: NextRequest, ctx: RouteContext<"/api/[...caminho]">) {
  return repassar(req, (await ctx.params).caminho);
}

export async function DELETE(req: NextRequest, ctx: RouteContext<"/api/[...caminho]">) {
  return repassar(req, (await ctx.params).caminho);
}

export async function POST(req: NextRequest, ctx: RouteContext<"/api/[...caminho]">) {
  return repassar(req, (await ctx.params).caminho);
}
