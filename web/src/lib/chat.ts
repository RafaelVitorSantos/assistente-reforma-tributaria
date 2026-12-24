/** Cliente do POST /chat (SSE). Contrato dos eventos: docs/adr/0017-chat-sse-e-validacao-de-citacoes.md */

import { criarLeitorSse } from "@/lib/sse";

export type MetaCitacao = {
  /** "documento" quando a citação é [[doc:ID]] (metadados); ausente/"trecho" para [[fonte:ID]] */
  tipo_citacao?: "trecho" | "documento";
  id: number;
  norma: string;
  versao: string;
  caminho: string;
  dispositivo?: string;
  tipo_documento?: string;
  tipo_trecho?: string;
  texto?: string;
  vigencia_inicio: string | null;
  vigencia_fim: string | null;
  url_oficial: string;
  data_norma?: string | null;
  data_publicacao?: string | null;
};

/** Chave do chip: IDs de trecho e de documento podem coincidir. */
export function chaveDaMeta(m: MetaCitacao): string {
  return `${m.tipo_citacao === "documento" ? "doc" : "fonte"}:${m.id}`;
}

export type Modo = "suporte" | "desenvolvimento";

/** Documento, versão e seção de cada citação válida (montado pelo backend). */
export type FonteResposta = {
  tipo: "trecho" | "documento";
  id: number;
  norma: string;
  tipo_documento?: string | null;
  versao: string;
  secao: string;
  url_oficial: string;
};

/** Encaminhar a uma pessoa: pedido do modelo ou resposta sem fonte citada. */
export type Encaminhamento = { encaminhar: boolean; motivos: string[] };

export type EventoChat =
  | {
      tipo: "inicio";
      conversa_id: string;
      mensagem_usuario_id: number;
      data_referencia: string;
      modo?: Modo;
    }
  | { tipo: "texto"; texto: string }
  | { tipo: "citacao"; trecho: MetaCitacao }
  | { tipo: "citacao_removida"; marcador: string }
  | {
      tipo: "ferramenta";
      nome: string;
      estado: "chamada" | "resultado";
      erro: boolean;
      entrada: Record<string, unknown> | null;
    }
  | { tipo: "recusa"; categoria: string | null }
  | { tipo: "erro"; mensagem: string }
  | {
      tipo: "fim";
      mensagem_id: number | null;
      citacoes_validas: number;
      citacoes_invalidas: number;
      uso: Record<string, unknown>;
      encaminhamento?: Encaminhamento;
      fontes?: FonteResposta[];
    };

export type PedidoChat = {
  mensagem: string;
  data_referencia: string;
  conversa_id?: string | null;
  /** Substitui o último par pergunta/resposta da conversa (mesmo texto) em vez de acrescentar. */
  regenerar?: boolean;
  /** Modo da conversa nova (numa conversa existente vale o modo gravado nela). */
  modo?: Modo;
};

export class ErroChat extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
  }
}

export function converterEvento(evento: string, dados: unknown): EventoChat | null {
  const d = (dados ?? {}) as Record<string, unknown>;
  switch (evento) {
    case "citacao":
      return { tipo: "citacao", trecho: d as unknown as MetaCitacao };
    case "inicio":
    case "texto":
    case "citacao_removida":
    case "ferramenta":
    case "recusa":
    case "erro":
    case "fim":
      return { tipo: evento, ...d } as EventoChat;
    default:
      return null;
  }
}

/** Envia a pergunta e entrega cada evento em ordem. Resolve quando o stream termina. */
export async function enviarPergunta(
  pedido: PedidoChat,
  aoEvento: (e: EventoChat) => void,
  sinal?: AbortSignal,
  fetchFn: typeof fetch = fetch,
): Promise<void> {
  const resp = await fetchFn("/api/chat", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(pedido),
    signal: sinal,
  });
  if (!resp.ok || !resp.body) {
    const corpo = (await resp.json().catch(() => null)) as { detail?: unknown } | null;
    const detalhe =
      typeof corpo?.detail === "string" ? corpo.detail : `não foi possível enviar (HTTP ${resp.status})`;
    throw new ErroChat(detalhe, resp.status);
  }
  const ler = criarLeitorSse();
  const decodificador = new TextDecoder();
  const leitor = resp.body.getReader();
  for (;;) {
    const { value, done } = await leitor.read();
    if (done) break;
    for (const { evento, dados } of ler(decodificador.decode(value, { stream: true }))) {
      const e = converterEvento(evento, dados);
      if (e) aoEvento(e);
    }
  }
  for (const { evento, dados } of ler(decodificador.decode() + "\n\n")) {
    const e = converterEvento(evento, dados);
    if (e) aoEvento(e);
  }
}
