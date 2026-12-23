"use client";

import { Check, CircleAlert, ClipboardList, Copy, FileCheck2, LoaderCircle, MessageSquareText, RefreshCw, UserRound } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Resposta } from "@/components/chat/resposta";
import type { MensagemUI } from "@/components/chat/chat";
import type { FonteResposta, Modo } from "@/lib/chat";
import type { RefCitacao } from "@/lib/citacoes";
import { secaoDoTexto, semMarcadores } from "@/lib/secoes";
import { dataBr } from "@/lib/formatos";
import { textoVisivel } from "@/lib/xml-no-chat";

const ROTULO_FERRAMENTA: Record<string, string> = {
  buscar_legislacao: "Buscando na legislação",
  obter_dispositivo: "Lendo o dispositivo",
  historico_versoes: "Consultando o histórico de versões",
  consultar_obrigatoriedade: "Consultando a obrigatoriedade de emissão",
  consultar_tabela: "Consultando a tabela do IT 2025.002",
  analisar_xml: "Analisando o XML",
  consultar_nt: "Consultando versões e cronograma da NT",
  calcular_tributos: "Calculando IBS e CBS",
  explicar_rejeicao: "Procurando a regra da rejeição",
  consultar_sistema: "Consultando o sistema da empresa",
  consultar_leiaute: "Consultando o leiaute",
  comparar_versoes_nt: "Comparando versões da NT",
  buscar_solucoes_conhecidas: "Procurando soluções aprovadas",
};

/** Versão com sentido para o usuário: NT e tabela. Nas leis, a "versão" é a coleta interna. */
function rotuloFonte(f: FonteResposta): string {
  const versao = f.tipo_documento === "nt" || f.tipo_documento === "tabela" ? ` v${f.versao}` : "";
  return `${f.norma}${versao} — ${f.secao}`;
}

function resumoEntrada(entrada: Record<string, unknown> | null): string {
  if (!entrada) return "";
  const partes = ["consulta", "identificador", "artigo_ou_regra", "tabela", "codigo", "campo", "versao"]
    .map((k) => entrada[k])
    .filter((v): v is string => typeof v === "string");
  if (typeof entrada.modelo === "number") partes.push(`modelo ${entrada.modelo}`);
  if (typeof entrada.crt === "number") partes.push(`CRT ${entrada.crt}`);
  return partes.join(" · ");
}

/** Texto para a área de transferência: sem os marcadores [[fonte:ID]] / [[doc:ID]]. */
export function textoParaCopiar(texto: string): string {
  return texto.replace(/\s*\[\[(?:fonte|doc):\d+\]\]/g, "").trim();
}

const acao =
  "inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-muted-foreground transition-colors duration-150 hover:bg-accent hover:text-foreground focus-visible:outline-2 focus-visible:outline-marca";

type Props = {
  mensagem: MensagemUI;
  modo?: Modo;
  ultimaResposta: boolean;
  podeRegenerar: boolean;
  aoAbrirFonte: (ref: RefCitacao & { data: string }) => void;
  aoRegenerar: () => void;
};

/** Pergunta: balão arredondado à direita. Resposta: sem balão, à esquerda, com Markdown e ações. */
export function Mensagem({ mensagem: m, modo = "suporte", ultimaResposta, podeRegenerar, aoAbrirFonte, aoRegenerar }: Props) {
  const [copiado, setCopiado] = useState(false);
  const [copiadoCliente, setCopiadoCliente] = useState(false);
  const [chamado, setChamado] = useState<{ id: string; numero: number } | null>(null);
  const [especificacao, setEspecificacao] = useState<{ id: string; numero: number } | null>(null);
  const [criando, setCriando] = useState(false);
  const [erroAcao, setErroAcao] = useState<string | null>(null);

  if (m.papel === "user") {
    return (
      <div className="ml-auto max-w-[85%] rounded-3xl bg-card px-4 py-2.5 text-[15px] leading-relaxed">
        <p className="whitespace-pre-wrap">{textoVisivel(m.texto)}</p>
        <p className="mt-1 text-right text-xs text-muted-foreground">vigência em {dataBr(m.dataReferencia)}</p>
      </div>
    );
  }

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(textoParaCopiar(m.texto));
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    } catch {
      /* sem permissão da área de transferência: nada a fazer */
    }
  };

  const mensagemCliente = m.texto ? secaoDoTexto(m.texto, "mensagem_para_o_cliente") : null;

  const copiarParaCliente = async () => {
    if (!mensagemCliente) return;
    try {
      await navigator.clipboard.writeText(semMarcadores(mensagemCliente));
      setCopiadoCliente(true);
      setTimeout(() => setCopiadoCliente(false), 2000);
    } catch {
      /* sem permissão da área de transferência */
    }
  };

  const registrar = async (tipo: "chamados" | "especificacoes") => {
    if (!m.mensagemId || criando) return;
    setCriando(true);
    setErroAcao(null);
    try {
      const r = await fetch(`/api/${tipo}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ mensagem_id: m.mensagemId }),
      });
      const corpo = (await r.json().catch(() => null)) as { id?: string; numero?: number; detail?: unknown } | null;
      if (!r.ok || !corpo?.id || corpo.numero === undefined) {
        throw new Error(typeof corpo?.detail === "string" ? corpo.detail : `HTTP ${r.status}`);
      }
      (tipo === "chamados" ? setChamado : setEspecificacao)({ id: corpo.id, numero: corpo.numero });
    } catch (e) {
      const oque = tipo === "chamados" ? "criar o chamado" : "registrar a especificação";
      setErroAcao(`Não foi possível ${oque}: ${e instanceof Error ? e.message : "falha de rede"}.`);
    } finally {
      setCriando(false);
    }
  };

  return (
    <article className="group flex flex-col gap-2 text-[15px] leading-relaxed">
      {m.ferramentas.length > 0 && (
        <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
          {m.ferramentas.map((f, i) => (
            <li key={i} className="flex items-center gap-1.5">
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
        <Resposta texto={m.texto} citacoes={m.citacoes} aoAbrirFonte={(ref) => aoAbrirFonte({ ...ref, data: m.dataReferencia })} />
      ) : (
        m.estado === "gerando" && (
          <p role="status" className="flex items-center gap-2 text-muted-foreground">
            <span className="flex gap-1" aria-hidden>
              <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.3s]" />
              <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.15s]" />
              <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground" />
            </span>
            Pesquisando e redigindo…
          </p>
        )
      )}
      {m.removidas > 0 && (
        <p role="note" className="flex items-center gap-1 text-xs text-destructive">
          <CircleAlert className="size-3.5" aria-hidden />
          {m.removidas === 1
            ? "1 citação inválida (trecho não recuperado nesta resposta) foi removida."
            : `${m.removidas} citações inválidas (trechos não recuperados nesta resposta) foram removidas.`}
        </p>
      )}
      {(m.estado === "erro" || m.estado === "recusada") && (
        <p role="alert" className="text-destructive">
          {m.erro}
          {m.erro && /acesso ao Claude|CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_API_KEY/.test(m.erro) && (
            <>
              {" "}
              <Link href="/configuracoes" className="font-medium underline underline-offset-4">
                Abrir Configurações
              </Link>
            </>
          )}
        </p>
      )}
      {m.estado === "interrompida" && <p className="text-xs text-muted-foreground">Resposta interrompida.</p>}
      {m.estado !== "gerando" && m.encaminhamento?.encaminhar && (
        <p
          role="note"
          className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm"
        >
          <UserRound className="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden />
          <span>
            <strong className="font-medium">Encaminhar a um analista fiscal.</strong>{" "}
            {m.encaminhamento.motivos.join("; ")}
          </span>
        </p>
      )}
      {m.estado !== "gerando" && m.fontes && m.fontes.length > 0 && (
        <div className="text-xs text-muted-foreground">
          <p className="font-medium text-foreground/80">Fontes</p>
          <ul className="mt-1 flex flex-col gap-0.5">
            {m.fontes.map((f) => (
              <li key={`${f.tipo}:${f.id}`}>
                <a href={f.url_oficial} target="_blank" rel="noreferrer" className="hover:underline">
                  {rotuloFonte(f)}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
      {m.estado !== "gerando" && m.texto && (
        <>
          <p className="text-xs text-muted-foreground">Conforme a legislação vigente em {dataBr(m.dataReferencia)}.</p>
          <div className="-ml-2 flex items-center gap-1">
            <button type="button" onClick={() => void copiar()} aria-label="Copiar a resposta" className={acao}>
              {copiado ? <Check className="size-3.5 text-marca" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
              {copiado ? "Copiado" : "Copiar"}
            </button>
            {ultimaResposta && podeRegenerar && (
              <button type="button" onClick={aoRegenerar} aria-label="Regenerar a resposta" className={acao}>
                <RefreshCw className="size-3.5" aria-hidden /> Regenerar
              </button>
            )}
            {modo === "suporte" && mensagemCliente && (
              <button type="button" onClick={() => void copiarParaCliente()} className={acao}>
                {copiadoCliente ? (
                  <Check className="size-3.5 text-marca" aria-hidden />
                ) : (
                  <MessageSquareText className="size-3.5" aria-hidden />
                )}
                {copiadoCliente ? "Mensagem copiada" : "Copiar mensagem para o cliente"}
              </button>
            )}
            {modo === "suporte" && m.mensagemId && m.estado === "pronta" && !chamado && (
              <button type="button" onClick={() => void registrar("chamados")} disabled={criando} className={acao}>
                <ClipboardList className="size-3.5" aria-hidden />
                {criando ? "Criando…" : "Criar rascunho de chamado"}
              </button>
            )}
            {chamado && (
              <Link href={`/chamados?id=${chamado.id}`} className={`${acao} text-foreground`}>
                <ClipboardList className="size-3.5" aria-hidden /> Chamado #{chamado.numero}
              </Link>
            )}
            {modo === "desenvolvimento" && m.mensagemId && m.estado === "pronta" && !especificacao && (
              <button type="button" onClick={() => void registrar("especificacoes")} disabled={criando} className={acao}>
                <FileCheck2 className="size-3.5" aria-hidden />
                {criando ? "Registrando…" : "Registrar especificação"}
              </button>
            )}
            {especificacao && (
              <Link href={`/especificacoes?id=${especificacao.id}`} className={`${acao} text-foreground`}>
                <FileCheck2 className="size-3.5" aria-hidden /> Especificação #{especificacao.numero}
              </Link>
            )}
          </div>
          {erroAcao && (
            <p role="alert" className="text-xs text-destructive">
              {erroAcao}
            </p>
          )}
        </>
      )}
    </article>
  );
}
