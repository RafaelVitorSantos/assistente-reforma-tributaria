"use client";

import { CircleExclamationPoint, LoaderCircle, SendHorizontal, Square } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { PainelDocumento } from "@/components/chat/painel-documento";
import { avisarConversasAtualizadas } from "@/components/chat/lista-conversas";
import { PainelFonte } from "@/components/chat/painel-fonte";
import { Resposta } from "@/components/chat/resposta";
import { Button } from "@/components/ui/button";
import { chaveDaMeta, enviarPergunta, type EventoChat, type MetaCitacao } from "@/lib/chat";
import type { RefCitacao } from "@/lib/citacoes";
import { dataBr, hojeBrasilia } from "@/lib/formatos";

type Ferramenta = { nome: string; entrada: Record<string, unknown> | null; concluida: boolean; erro: boolean };

export type MensagemUI = {
  chave: string;
  papel: "user" | "assistant";
  texto: string;
  dataReferencia: string;
  citacoes: Record<string, MetaCitacao>;
  ferramentas: Ferramenta[];
  removidas: number;
  estado: "gerando" | "pronta" | "erro" | "interrompida" | "recusada";
  erro?: string;
};

const ROTULO_FERRAMENTA: Record<string, string> = {
  buscar_legislacao: "Buscando na legislação",
  obter_dispositivo: "Lendo o dispositivo",
  historico_versoes: "Consultando o histórico de versões",
  consultar_obrigatoriedade: "Consultando a obrigatoriedade de emissão",
  consultar_tabela: "Consultando a tabela do IT 2025.002",
  analisar_xml: "Analisando o XML",
};

const EXEMPLOS = [
  "Qual a alíquota de teste da CBS em 2026 e onde está prevista?",
  "Desde quando a NFC-e com IBS/CBS é obrigatória para o Simples Nacional?",
  "O que a regra UB12-10 da NT 2025.002 exige e qual a situação dela?",
];

function resumoEntrada(entrada: Record<string, unknown> | null): string {
  if (!entrada) return "";
  const partes = ["consulta", "identificador", "artigo_ou_regra", "tabela", "codigo"]
    .map((k) => entrada[k])
    .filter((v): v is string => typeof v === "string");
  if (typeof entrada.modelo === "number") partes.push(`modelo ${entrada.modelo}`);
  if (typeof entrada.crt === "number") partes.push(`CRT ${entrada.crt}`);
  return partes.join(" · ");
}

type MensagemApi = {
  id: number;
  papel: "user" | "assistant";
  conteudo: string;
  data_referencia: string;
  citacoes: MetaCitacao[];
};

/** Aplica um evento do stream à mensagem do assistente em geração. */
export function aplicarEvento(m: MensagemUI, e: EventoChat): MensagemUI {
  switch (e.tipo) {
    case "texto":
      return { ...m, texto: m.texto + e.texto };
    case "citacao":
      return { ...m, citacoes: { ...m.citacoes, [chaveDaMeta(e.trecho)]: e.trecho } };
    case "citacao_removida":
      return { ...m, removidas: m.removidas + 1 };
    case "ferramenta":
      if (e.estado === "chamada") {
        return { ...m, ferramentas: [...m.ferramentas, { nome: e.nome, entrada: e.entrada, concluida: false, erro: false }] };
      } else {
        const i = m.ferramentas.findIndex((f) => f.nome === e.nome && !f.concluida);
        if (i === -1) return m;
        const ferramentas = m.ferramentas.map((f, j) => (j === i ? { ...f, concluida: true, erro: e.erro } : f));
        return { ...m, ferramentas };
      }
    case "recusa":
      return { ...m, estado: "recusada", erro: "O modelo não respondeu a esta pergunta." };
    case "erro":
      return { ...m, estado: "erro", erro: e.mensagem };
    case "fim":
      return m.estado === "gerando" ? { ...m, estado: "pronta" } : m;
    default:
      return m;
  }
}

export function Chat() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const conversaDaUrl = params.get("c");
  const perguntaDaUrl = params.get("pergunta");
  const dataDaUrl = params.get("data");
  const enviouDaUrl = useRef(false);

  const [dataReferencia, setDataReferencia] = useState(() => hojeBrasilia());
  const [mensagens, setMensagens] = useState<MensagemUI[]>([]);
  const [conversaId, setConversaId] = useState<string | null>(null);
  const [pergunta, setPergunta] = useState("");
  const [fonteAberta, setFonteAberta] = useState<(RefCitacao & { data: string }) | null>(null);
  const [erroCarga, setErroCarga] = useState<string | null>(null);
  const controle = useRef<AbortController | null>(null);
  const fimDaLista = useRef<HTMLDivElement | null>(null);
  const gerando = mensagens.at(-1)?.estado === "gerando";

  // a lista lateral levou a URL para "/" (nova conversa ou conversa apagada): zera a tela
  const urlAnterior = useRef(conversaDaUrl);
  useEffect(() => {
    if (urlAnterior.current && !conversaDaUrl) {
      controle.current?.abort();
      setMensagens([]);
      setConversaId(null);
      setFonteAberta(null);
      setErroCarga(null);
    }
    urlAnterior.current = conversaDaUrl;
  }, [conversaDaUrl]);

  // conversa salva (?c=uuid): recarrega o histórico com as citações válidas
  useEffect(() => {
    if (!conversaDaUrl || conversaDaUrl === conversaId) return;
    controle.current?.abort(); // trocar de conversa interrompe a resposta em andamento
    setFonteAberta(null);
    setErroCarga(null);
    const ctrl = new AbortController();
    fetch(`/api/conversas/${conversaDaUrl}`, { signal: ctrl.signal })
      .then(async (r) => {
        if (!r.ok) throw new Error(r.status === 404 ? "conversa não encontrada" : `HTTP ${r.status}`);
        const c = (await r.json()) as { mensagens: MensagemApi[] };
        setConversaId(conversaDaUrl);
        setMensagens(
          c.mensagens.map((m) => ({
            chave: String(m.id),
            papel: m.papel,
            texto: m.conteudo,
            dataReferencia: m.data_referencia,
            citacoes: Object.fromEntries(m.citacoes.map((x) => [chaveDaMeta(x), x])),
            ferramentas: [],
            removidas: 0,
            estado: "pronta",
          })),
        );
        const ultima = c.mensagens.at(-1);
        if (ultima) setDataReferencia(ultima.data_referencia);
      })
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setErroCarga(e instanceof Error ? e.message : "falha ao carregar");
      });
    return () => ctrl.abort();
  }, [conversaDaUrl, conversaId]);

  useEffect(() => {
    fimDaLista.current?.scrollIntoView?.({ block: "end" });
  }, [mensagens]);

  const atualizarUltima = useCallback((f: (m: MensagemUI) => MensagemUI) => {
    setMensagens((ms) => (ms.length ? [...ms.slice(0, -1), f(ms[ms.length - 1])] : ms));
  }, []);

  const enviar = useCallback(
    async (texto: string) => {
      const mensagem = texto.trim();
      if (!mensagem || gerando) return;
      const agora = Date.now();
      setPergunta("");
      setMensagens((ms) => [
        ...ms,
        { chave: `u${agora}`, papel: "user", texto: mensagem, dataReferencia, citacoes: {}, ferramentas: [], removidas: 0, estado: "pronta" },
        { chave: `a${agora}`, papel: "assistant", texto: "", dataReferencia, citacoes: {}, ferramentas: [], removidas: 0, estado: "gerando" },
      ]);
      const ctrl = new AbortController();
      controle.current = ctrl;
      try {
        await enviarPergunta(
          { mensagem, data_referencia: dataReferencia, conversa_id: conversaId },
          (e) => {
            if (e.tipo === "inicio" && e.conversa_id !== conversaId) {
              setConversaId(e.conversa_id);
              router.replace(`${pathname}?c=${e.conversa_id}`, { scroll: false });
              avisarConversasAtualizadas();
            }
            atualizarUltima((m) => aplicarEvento(m, e));
          },
          ctrl.signal,
        );
        atualizarUltima((m) => (m.estado === "gerando" ? { ...m, estado: "pronta" } : m));
        avisarConversasAtualizadas();
      } catch (e) {
        if (ctrl.signal.aborted) {
          atualizarUltima((m) => ({ ...m, estado: "interrompida" }));
        } else {
          atualizarUltima((m) => ({ ...m, estado: "erro", erro: e instanceof Error ? e.message : "falha de rede" }));
        }
      } finally {
        controle.current = null;
      }
    },
    [atualizarUltima, conversaId, dataReferencia, gerando, pathname, router],
  );

  // "Explicar com IA" (página /xml): abre o chat já com a pergunta e a data da análise
  useEffect(() => {
    if (!perguntaDaUrl || enviouDaUrl.current || conversaDaUrl) return;
    enviouDaUrl.current = true;
    if (dataDaUrl && /^\d{4}-\d{2}-\d{2}$/.test(dataDaUrl)) setDataReferencia(dataDaUrl);
    void enviar(perguntaDaUrl);
  }, [perguntaDaUrl, dataDaUrl, conversaDaUrl, enviar]);

  const novaConversa = () => {
    controle.current?.abort();
    setMensagens([]);
    setConversaId(null);
    setFonteAberta(null);
    router.replace(pathname, { scroll: false });
  };

  return (
    <div className={`mx-auto grid w-full flex-1 gap-4 px-4 py-4 ${fonteAberta ? "max-w-6xl lg:grid-cols-[1fr_28rem]" : "max-w-3xl"}`}>
      <div className="flex min-h-0 flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border px-3 py-2">
          <label className="flex flex-wrap items-center gap-2 text-sm">
            Responder conforme a legislação vigente em:
            <input
              type="date"
              required
              value={dataReferencia}
              min="2020-01-01"
              max="2040-12-31"
              onChange={(e) => e.target.value && setDataReferencia(e.target.value)}
              className="rounded-md border bg-background px-2 py-1 text-sm"
            />
          </label>
          {mensagens.length > 0 && (
            <Button variant="ghost" size="sm" onClick={novaConversa}>
              Nova conversa
            </Button>
          )}
        </div>

        {erroCarga && (
          <p role="alert" className="text-sm text-destructive">
            Não foi possível abrir a conversa: {erroCarga}
          </p>
        )}

        <div className="flex flex-1 flex-col gap-4" aria-live="polite" aria-busy={gerando}>
          {mensagens.length === 0 && (
            <section className="flex flex-col gap-3 py-6">
              <h1 className="text-xl font-semibold tracking-tight">Assistente Fiscal &amp; Reforma Tributária</h1>
              <p className="text-sm text-muted-foreground">
                Respostas fundamentadas na EC 132/2023, na LC 214/2025, na LC 227/2026, nos Atos Conjuntos RFB/CGIBS, nas
                NTs da NF-e/NFC-e e nas tabelas do IT 2025.002, conforme a vigência na data escolhida. Cada afirmação traz a
                fonte: clique no chip para ver o trecho original.
              </p>
              <ul className="flex flex-col gap-2">
                {EXEMPLOS.map((ex) => (
                  <li key={ex}>
                    <button
                      type="button"
                      onClick={() => void enviar(ex)}
                      className="w-full rounded-md border px-3 py-2 text-left text-sm hover:bg-muted"
                    >
                      {ex}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {mensagens.map((m) =>
            m.papel === "user" ? (
              <div key={m.chave} className="ml-auto max-w-[85%] rounded-lg bg-primary/10 px-3 py-2 text-sm">
                <p className="whitespace-pre-wrap">{m.texto}</p>
                <p className="mt-1 text-right text-xs text-muted-foreground">vigência em {dataBr(m.dataReferencia)}</p>
              </div>
            ) : (
              <article key={m.chave} className="flex flex-col gap-2 text-sm">
                {m.ferramentas.length > 0 && (
                  <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
                    {m.ferramentas.map((f, i) => (
                      <li key={i} className="flex items-center gap-1">
                        {f.concluida ? (
                          <span aria-hidden>{f.erro ? "⚠" : "✓"}</span>
                        ) : (
                          <LoaderCircle className="size-3 animate-spin" aria-hidden />
                        )}
                        {ROTULO_FERRAMENTA[f.nome] ?? f.nome}
                        {resumoEntrada(f.entrada) && `: “${resumoEntrada(f.entrada)}”`}
                      </li>
                    ))}
                  </ul>
                )}
                {m.texto ? (
                  <Resposta
                    texto={m.texto}
                    citacoes={m.citacoes}
                    aoAbrirFonte={(ref) => setFonteAberta({ ...ref, data: m.dataReferencia })}
                  />
                ) : (
                  m.estado === "gerando" && (
                    <p role="status" className="flex items-center gap-2 text-muted-foreground">
                      <LoaderCircle className="size-4 animate-spin" aria-hidden /> Pesquisando e redigindo…
                    </p>
                  )
                )}
                {m.removidas > 0 && (
                  <p role="note" className="flex items-center gap-1 text-xs text-destructive">
                    <CircleExclamationPoint className="size-3.5" aria-hidden />
                    {m.removidas === 1
                      ? "1 citação inválida (trecho não recuperado nesta resposta) foi removida."
                      : `${m.removidas} citações inválidas (trechos não recuperados nesta resposta) foram removidas.`}
                  </p>
                )}
                {(m.estado === "erro" || m.estado === "recusada") && (
                  <p role="alert" className="text-destructive">
                    {m.erro}
                  </p>
                )}
                {m.estado === "interrompida" && <p className="text-xs text-muted-foreground">Resposta interrompida.</p>}
                {m.estado !== "gerando" && m.texto && (
                  <p className="text-xs text-muted-foreground">Conforme a legislação vigente em {dataBr(m.dataReferencia)}.</p>
                )}
              </article>
            ),
          )}
          <div ref={fimDaLista} />
        </div>

        <form
          className="sticky bottom-10 flex items-end gap-2 rounded-lg border bg-background p-2"
          onSubmit={(e) => {
            e.preventDefault();
            void enviar(pergunta);
          }}
        >
          <label htmlFor="pergunta" className="sr-only">
            Sua pergunta
          </label>
          <textarea
            id="pergunta"
            rows={2}
            maxLength={8000}
            value={pergunta}
            onChange={(e) => setPergunta(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void enviar(pergunta);
              }
            }}
            placeholder="Pergunte sobre IBS, CBS, IS, NF-e, NFC-e… (Enter envia, Shift+Enter quebra linha)"
            className="min-h-10 flex-1 resize-none bg-transparent px-2 py-1 text-sm outline-none"
          />
          {gerando ? (
            <Button type="button" variant="outline" onClick={() => controle.current?.abort()} aria-label="Parar a resposta">
              <Square aria-hidden /> Parar
            </Button>
          ) : (
            <Button type="submit" disabled={!pergunta.trim()} aria-label="Enviar pergunta">
              <SendHorizontal aria-hidden /> Enviar
            </Button>
          )}
        </form>
      </div>

      {fonteAberta?.tipo === "doc" && (
        <PainelDocumento key={fonteAberta.chave} documentoId={fonteAberta.id} aoFechar={() => setFonteAberta(null)} />
      )}
      {fonteAberta?.tipo === "fonte" && (
        <PainelFonte
          key={`${fonteAberta.chave}-${fonteAberta.data}`}
          trechoId={fonteAberta.id}
          dataReferencia={fonteAberta.data}
          aoFechar={() => setFonteAberta(null)}
        />
      )}
    </div>
  );
}
