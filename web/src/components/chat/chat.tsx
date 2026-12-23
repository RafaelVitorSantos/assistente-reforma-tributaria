"use client";

import { PanelLeft, SquarePen } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { useMenu } from "@/components/chat/app-shell";
import { Composer } from "@/components/chat/composer";
import { ListaMensagens } from "@/components/chat/lista-mensagens";
import { PainelDocumento } from "@/components/chat/painel-documento";
import { PainelFonte } from "@/components/chat/painel-fonte";
import { avisarConversasAtualizadas, EVENTO_CONVERSA_RENOMEADA } from "@/components/chat/sidebar";
import {
  chaveDaMeta,
  enviarPergunta,
  type Encaminhamento,
  type EventoChat,
  type FonteResposta,
  type MetaCitacao,
  type Modo,
} from "@/lib/chat";
import type { RefCitacao } from "@/lib/citacoes";
import { hojeBrasilia } from "@/lib/formatos";
import { MAX_BYTES_XML, perguntaDaAnalise } from "@/lib/xml-no-chat";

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
  /** id da mensagem gravada (chega no evento "fim" ou ao abrir a conversa) */
  mensagemId?: number;
  encaminhamento?: Encaminhamento;
  fontes?: FonteResposta[];
};

const EXEMPLOS: Record<Modo, { rotulo: string; pergunta: string }[]> = {
  suporte: [
    { rotulo: "Rejeição 1026", pergunta: "O cliente recebeu a Rejeição 1026: Alíquota do IBS da UF inválida. O que fazer?" },
    { rotulo: "Alíquota de teste da CBS em 2026", pergunta: "Qual a alíquota de teste da CBS em 2026 e onde está prevista?" },
    { rotulo: "NFC-e com IBS/CBS no Simples", pergunta: "Desde quando a NFC-e com IBS/CBS é obrigatória para o Simples Nacional?" },
    { rotulo: "Calcular IBS e CBS", pergunta: "Quanto dá o IBS e a CBS de um item de R$ 1.000,00 emitido em 20/11/2026?" },
  ],
  desenvolvimento: [
    { rotulo: "O que mudou na NT 2025.002 v1.61", pergunta: "O que mudou da versão 1.60 para a 1.61 da NT 2025.002 e qual o impacto?" },
    { rotulo: "Campo pIBSUF no leiaute", pergunta: "Como é o campo pIBSUF no leiaute da NT 2025.002 e quais regras o validam?" },
    { rotulo: "Especificar a regra UB18-10", pergunta: "Escreva a especificação para implementar a regra UB18-10 da NT 2025.002." },
    { rotulo: "NT 2026.002 em produção?", pergunta: "Quais alterações da NT 2026.002 já estão em produção e quais estão só em homologação?" },
  ],
};

export const ROTULO_MODO: Record<Modo, string> = { suporte: "Suporte", desenvolvimento: "Desenvolvimento" };

type CitacaoApi = MetaCitacao & { tipo_citacao?: "trecho" | "documento" };

/** Fontes de uma mensagem salva, a partir das citações válidas (mesma forma do evento "fim"). */
export function fontesDasCitacoes(citacoes: CitacaoApi[]): FonteResposta[] {
  return citacoes.map((c) => ({
    tipo: c.tipo_citacao === "documento" ? "documento" : "trecho",
    id: c.id,
    norma: c.norma,
    tipo_documento: c.tipo_documento ?? null,
    versao: c.versao,
    secao: c.caminho,
    url_oficial: c.url_oficial,
  }));
}

/** Mesma regra do servidor: espaços normalizados, até 80 caracteres. */
function tituloDe(pergunta: string): string {
  const t = pergunta.split(/\s+/).filter(Boolean).join(" ");
  return t.length <= 80 ? t : `${t.slice(0, 79)}…`;
}

type MensagemApi = {
  id: number;
  papel: "user" | "assistant";
  conteudo: string;
  data_referencia: string;
  citacoes: CitacaoApi[];
  encaminhamento?: Encaminhamento;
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
    case "fim": {
      const comFim = {
        ...m,
        mensagemId: e.mensagem_id ?? m.mensagemId,
        encaminhamento: e.encaminhamento ?? m.encaminhamento,
        fontes: e.fontes ?? m.fontes,
      };
      return m.estado === "gerando" ? { ...comFim, estado: "pronta" } : comFim;
    }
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
  const modoDaUrl: Modo = params.get("modo") === "desenvolvimento" ? "desenvolvimento" : "suporte";
  const enviouDaUrl = useRef(false);

  const [dataReferencia, setDataReferencia] = useState(() => hojeBrasilia());
  const [mensagens, setMensagens] = useState<MensagemUI[]>([]);
  const [conversaId, setConversaId] = useState<string | null>(null);
  const [modo, setModo] = useState<Modo>(modoDaUrl);
  const [titulo, setTitulo] = useState<string | null>(null);
  const { menuVisivel, abrirMenu } = useMenu();
  const [pergunta, setPergunta] = useState("");
  const [fonteAberta, setFonteAberta] = useState<(RefCitacao & { data: string }) | null>(null);
  const [erroCarga, setErroCarga] = useState<string | null>(null);
  const [analisandoXml, setAnalisandoXml] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const controle = useRef<AbortController | null>(null);
  const gerando = mensagens.at(-1)?.estado === "gerando";

  // a lista lateral levou a URL para "/" (nova conversa ou conversa apagada): zera a tela
  const urlAnterior = useRef(conversaDaUrl);
  useEffect(() => {
    if (urlAnterior.current && !conversaDaUrl) {
      controle.current?.abort();
      setMensagens([]);
      setConversaId(null);
      setTitulo(null);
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
        const c = (await r.json()) as { titulo?: string | null; modo?: Modo; mensagens: MensagemApi[] };
        setTitulo(c.titulo ?? null);
        setModo(c.modo ?? "suporte");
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
            mensagemId: m.id,
            encaminhamento: m.encaminhamento,
            fontes: m.papel === "assistant" ? fontesDasCitacoes(m.citacoes) : undefined,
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

  const atualizarUltima = useCallback((f: (m: MensagemUI) => MensagemUI) => {
    setMensagens((ms) => (ms.length ? [...ms.slice(0, -1), f(ms[ms.length - 1])] : ms));
  }, []);

  const enviar = useCallback(
    async (texto: string, regenerar = false) => {
      const mensagem = texto.trim();
      if (!mensagem || gerando) return;
      const agora = Date.now();
      setPergunta("");
      setAviso(null);
      if (!conversaId) setTitulo(tituloDe(mensagem));
      // regenerar: o último par pergunta/resposta sai da tela (a API também o substitui)
      const substitui = regenerar && conversaId !== null;
      setMensagens((ms) => [
        ...(substitui ? ms.slice(0, ms.findLastIndex((m) => m.papel === "user")) : ms),
        { chave: `u${agora}`, papel: "user", texto: mensagem, dataReferencia, citacoes: {}, ferramentas: [], removidas: 0, estado: "pronta" },
        { chave: `a${agora}`, papel: "assistant", texto: "", dataReferencia, citacoes: {}, ferramentas: [], removidas: 0, estado: "gerando" },
      ]);
      const ctrl = new AbortController();
      controle.current = ctrl;
      try {
        await enviarPergunta(
          { mensagem, data_referencia: dataReferencia, conversa_id: conversaId, regenerar: substitui, modo },
          (e) => {
            if (e.tipo === "inicio" && e.modo) setModo(e.modo);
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
    [atualizarUltima, conversaId, dataReferencia, gerando, modo, pathname, router],
  );

  /** XML colado ou anexado: o validador analisa (sem LLM) e o chat explica pelo id da análise. */
  const anexarXml = useCallback(
    async (xml: Blob) => {
      if (gerando || analisandoXml) return;
      setAviso(null);
      if (xml.size > MAX_BYTES_XML) {
        setAviso("O XML passa do limite de 5 MB.");
        return;
      }
      setAnalisandoXml(true);
      let pergunta: string;
      try {
        const form = new FormData();
        form.append("arquivo", xml, xml instanceof File ? xml.name : "colado.xml");
        form.append("data_referencia", dataReferencia);
        const r = await fetch("/api/xml/analisar", { method: "POST", body: form });
        const corpo = (await r.json().catch(() => null)) as
          | (Parameters<typeof perguntaDaAnalise>[0] & { detail?: unknown })
          | null;
        if (!r.ok || !corpo?.id) {
          const motivo = typeof corpo?.detail === "string" ? corpo.detail : `HTTP ${r.status}`;
          throw new Error(motivo);
        }
        pergunta = perguntaDaAnalise(corpo);
      } catch (e) {
        setAviso(`Não foi possível analisar o XML: ${e instanceof Error ? e.message : "falha de rede"}.`);
        return;
      } finally {
        setAnalisandoXml(false);
      }
      await enviar(pergunta);
    },
    [analisandoXml, dataReferencia, enviar, gerando],
  );

  // "Explicar com IA" (página /xml): abre o chat já com a pergunta e a data da análise
  useEffect(() => {
    if (!perguntaDaUrl || enviouDaUrl.current || conversaDaUrl) return;
    enviouDaUrl.current = true;
    if (dataDaUrl && /^\d{4}-\d{2}-\d{2}$/.test(dataDaUrl)) setDataReferencia(dataDaUrl);
    void enviar(perguntaDaUrl);
  }, [perguntaDaUrl, dataDaUrl, conversaDaUrl, enviar]);

  // renomeada na barra lateral: o título do cabeçalho acompanha
  useEffect(() => {
    const aoRenomear = (e: Event) => {
      const { id, titulo: novo } = (e as CustomEvent<{ id: string; titulo: string }>).detail;
      if (id === conversaId) setTitulo(novo);
    };
    window.addEventListener(EVENTO_CONVERSA_RENOMEADA, aoRenomear);
    return () => window.removeEventListener(EVENTO_CONVERSA_RENOMEADA, aoRenomear);
  }, [conversaId]);

  const novaConversa = () => {
    controle.current?.abort();
    setMensagens([]);
    setConversaId(null);
    setTitulo(null);
    setFonteAberta(null);
    router.replace(pathname, { scroll: false });
  };

  /** Pergunta de novo a última pergunta e substitui a resposta anterior. */
  const regenerar = () => {
    const ultimaPergunta = [...mensagens].reverse().find((m) => m.papel === "user");
    if (ultimaPergunta) void enviar(ultimaPergunta.texto, true);
  };

  const composer = (
    <Composer
      valor={pergunta}
      aoMudar={setPergunta}
      aoEnviar={() => {
        if (!analisandoXml) void enviar(pergunta);
      }}
      aoParar={() => controle.current?.abort()}
      gerando={gerando}
      dataReferencia={dataReferencia}
      aoMudarData={setDataReferencia}
      autoFoco={mensagens.length === 0}
      aoAnexarXml={(xml) => void anexarXml(xml)}
      analisandoXml={analisandoXml}
      aviso={aviso}
      aoAvisar={setAviso}
    />
  );
  const vazio = mensagens.length === 0;
  const botaoMenu =
    "inline-flex size-9 items-center justify-center rounded-lg text-muted-foreground transition-colors duration-150 hover:bg-accent hover:text-foreground focus-visible:outline-2 focus-visible:outline-marca";

  return (
    <div className="flex min-h-0 flex-1">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3">
          <button
            type="button"
            aria-label="Abrir a barra lateral"
            onClick={abrirMenu}
            className={`${botaoMenu} ${menuVisivel ? "" : "md:hidden"}`}
          >
            <PanelLeft className="size-5" aria-hidden />
          </button>
          <h1 className="min-w-0 flex-1 truncate text-sm font-medium" title={titulo ?? undefined}>
            {vazio ? "ChatRT — Assistente Fiscal & Reforma Tributária" : (titulo ?? "Conversa")}
          </h1>
          {!vazio && (
            <span
              className="rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground"
              title="Modo desta conversa"
              data-testid="modo-da-conversa"
            >
              Modo {ROTULO_MODO[modo]}
            </span>
          )}
          {!vazio && (
            <button type="button" onClick={novaConversa} aria-label="Nova conversa" className={botaoMenu}>
              <SquarePen className="size-5" aria-hidden />
            </button>
          )}
        </header>

        {erroCarga && (
          <p role="alert" className="px-4 pt-3 text-center text-sm text-destructive">
            Não foi possível abrir a conversa: {erroCarga}
          </p>
        )}

        {vazio ? (
          <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-6 overflow-y-auto px-4 py-8">
            <h2 className="text-center text-3xl font-semibold tracking-tight">
              {modo === "suporte" ? "Qual o atendimento de hoje?" : "O que vamos especificar hoje?"}
            </h2>
            <div role="radiogroup" aria-label="Modo" className="inline-flex rounded-full border p-1 text-sm">
              {(["suporte", "desenvolvimento"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  role="radio"
                  aria-checked={modo === m}
                  onClick={() => setModo(m)}
                  className={`rounded-full px-4 py-1.5 transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-marca ${
                    modo === m ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {ROTULO_MODO[m]}
                </button>
              ))}
            </div>
            <p className="max-w-xl text-center text-sm text-muted-foreground">
              {modo === "suporte"
                ? "Cole a dúvida, a rejeição da SEFAZ ou o XML. O ChatRT devolve causa, evidência, correção e fonte, a mensagem para o cliente e, se for provável bug, o rascunho do chamado."
                : "Compare versões de NT, veja o impacto e gere a especificação com campos, regras, cálculos, exceções, critérios de aceite e casos de teste."}
            </p>
            <div className="w-full max-w-3xl">{composer}</div>
            <ul className="flex max-w-3xl flex-wrap justify-center gap-2" aria-label="Sugestões">
              {EXEMPLOS[modo].map((ex) => (
                <li key={ex.rotulo}>
                  <button
                    type="button"
                    title={ex.pergunta}
                    onClick={() => void enviar(ex.pergunta)}
                    className="rounded-full border px-4 py-2 text-sm text-muted-foreground transition-colors duration-150 hover:bg-accent hover:text-foreground focus-visible:outline-2 focus-visible:outline-marca"
                  >
                    {ex.rotulo}
                  </button>
                </li>
              ))}
            </ul>
            <p className="max-w-xl text-center text-xs text-muted-foreground">
              Respostas fundamentadas na EC 132/2023, na LC 214/2025, na LC 227/2026, nos Atos Conjuntos RFB/CGIBS, nas NTs da
              NF-e/NFC-e e nas tabelas do IT 2025.002, conforme a vigência na data escolhida. Clique no chip de uma citação para
              ver o trecho original.
            </p>
          </div>
        ) : (
          <>
            <ListaMensagens
              mensagens={mensagens}
              modo={modo}
              gerando={gerando}
              aoAbrirFonte={setFonteAberta}
              aoRegenerar={regenerar}
            />
            <div className="shrink-0 px-4 pt-2 pb-3">
              <div className="mx-auto w-full max-w-3xl">{composer}</div>
            </div>
          </>
        )}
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
