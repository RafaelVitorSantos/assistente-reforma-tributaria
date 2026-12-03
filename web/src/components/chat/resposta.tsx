"use client";

import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import type { MetaCitacao } from "@/lib/chat";
import { marcarCitacoes, ordemDasCitacoes, refDaCitacao, rotuloCitacao, type RefCitacao } from "@/lib/citacoes";

/**
 * Resposta do assistente em Markdown (tabelas, listas, blocos XML), com cada `[[fonte:ID]]` como
 * chip clicável. O Markdown do modelo é dado não confiável: HTML cru não é renderizado (padrão do
 * react-markdown) e links externos abrem em nova aba sem `opener`.
 */
export function Resposta({
  texto,
  citacoes,
  aoAbrirFonte,
}: {
  texto: string;
  citacoes: Record<string, MetaCitacao>;
  aoAbrirFonte: (ref: RefCitacao) => void;
}) {
  const ordem = ordemDasCitacoes(texto);
  const componentes: Components = {
    a: ({ href, children }) => {
      const ref = refDaCitacao(href);
      if (ref === null) {
        return (
          <a href={href} target="_blank" rel="noopener noreferrer" className="text-primary underline underline-offset-4">
            {children}
          </a>
        );
      }
      const numero = ordem.indexOf(ref.chave) + 1;
      const rotulo =
        rotuloCitacao(citacoes[ref.chave]) ?? (ref.tipo === "doc" ? `documento ${ref.id}` : `fonte ${ref.id}`);
      return (
        <button
          type="button"
          onClick={() => aoAbrirFonte(ref)}
          title={rotulo}
          aria-label={`Fonte ${numero}: ${rotulo}. Abrir ${ref.tipo === "doc" ? "os dados do documento" : "o trecho citado"}`}
          className="mx-0.5 inline-flex max-w-[16rem] items-center gap-1 rounded-full border bg-muted px-2 py-0 align-baseline text-[0.7rem] leading-5 font-medium text-foreground hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <span className="text-muted-foreground">{numero}</span>
          <span className="truncate">{rotulo}</span>
        </button>
      );
    },
    table: ({ children }) => (
      <div className="my-3 overflow-x-auto">
        <table className="w-full border-collapse text-sm [&_td]:border-b [&_td]:px-2 [&_td]:py-1 [&_th]:border-b [&_th]:px-2 [&_th]:py-1 [&_th]:text-left">
          {children}
        </table>
      </div>
    ),
    pre: ({ children }) => <pre className="my-3 overflow-x-auto rounded-md bg-muted p-3 text-xs">{children}</pre>,
  };
  return (
    <div className="prose-chat flex flex-col gap-2 leading-relaxed [&_h2]:mt-3 [&_h2]:text-base [&_h2]:font-semibold [&_h3]:font-semibold [&_li]:ml-5 [&_ol]:list-decimal [&_ul]:list-disc">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={componentes}>
        {marcarCitacoes(texto)}
      </ReactMarkdown>
    </div>
  );
}
