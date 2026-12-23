"use client";

import { Check, CircleAlert, Copy, LoaderCircle, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Resposta } from "@/components/chat/resposta";
import type { MensagemUI } from "@/components/chat/chat";
import type { RefCitacao } from "@/lib/citacoes";
import { dataBr } from "@/lib/formatos";
import { textoVisivel } from "@/lib/xml-no-chat";

const ROTULO_FERRAMENTA: Record<string, string> = {
  buscar_legislacao: "Buscando na legislação",
  obter_dispositivo: "Lendo o dispositivo",
  historico_versoes: "Consultando o histórico de versões",
  consultar_obrigatoriedade: "Consultando a obrigatoriedade de emissão",
  consultar_tabela: "Consultando a tabela do IT 2025.002",
  analisar_xml: "Analisando o XML",
};

function resumoEntrada(entrada: Record<string, unknown> | null): string {
  if (!entrada) return "";
  const partes = ["consulta", "identificador", "artigo_ou_regra", "tabela", "codigo"]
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
  ultimaResposta: boolean;
  podeRegenerar: boolean;
  aoAbrirFonte: (ref: RefCitacao & { data: string }) => void;
  aoRegenerar: () => void;
};

/** Pergunta: balão arredondado à direita. Resposta: sem balão, à esquerda, com Markdown e ações. */
export function Mensagem({ mensagem: m, ultimaResposta, podeRegenerar, aoAbrirFonte, aoRegenerar }: Props) {
  const [copiado, setCopiado] = useState(false);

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
          </div>
        </>
      )}
    </article>
  );
}
