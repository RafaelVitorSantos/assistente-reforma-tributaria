"use client";

import { ExternalLink, LoaderCircle, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TIPO_DOCUMENTO, dataBr } from "@/lib/formatos";

type Documento = {
  id: number;
  tipo: string;
  identificador: string;
  versao: string;
  titulo: string | null;
  orgao: string;
  url_oficial: string;
  data_norma: string | null;
  data_publicacao: string | null;
  vigencia_inicio: string | null;
  vigencia_fim: string | null;
  status: string;
  versoes: { id: number; versao: string; data_publicacao: string | null; vigencia_inicio: string | null; atual: boolean }[];
};

type Estado = { carregando: true } | { carregando: false; erro: string } | { carregando: false; dado: Documento };

/** Painel do chip [[doc:ID]]: os dados do documento que a citação sustenta (datas, versão). */
export function PainelDocumento({ documentoId, aoFechar }: { documentoId: number; aoFechar: () => void }) {
  const [estado, setEstado] = useState<Estado>({ carregando: true });

  // montado com `key` = documento: cada troca começa em "carregando"
  useEffect(() => {
    const ctrl = new AbortController();
    fetch(`/api/documentos/${documentoId}`, { signal: ctrl.signal })
      .then(async (r) => {
        if (!r.ok) throw new Error(r.status === 404 ? "documento não encontrado" : `HTTP ${r.status}`);
        setEstado({ carregando: false, dado: (await r.json()) as Documento });
      })
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setEstado({ carregando: false, erro: e instanceof Error ? e.message : "falha" });
      });
    return () => ctrl.abort();
  }, [documentoId]);

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [aoFechar]);

  return (
    <aside
      aria-label="Documento citado"
      className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col border-l bg-background shadow-xl lg:static lg:z-auto lg:h-full lg:w-[28rem] lg:max-w-none lg:shrink-0 lg:shadow-none"
    >
      <div className="flex items-center justify-between border-b px-4 py-3">
        <h2 className="font-medium">Documento citado</h2>
        <Button variant="ghost" size="icon" aria-label="Fechar painel do documento" onClick={aoFechar}>
          <X aria-hidden />
        </Button>
      </div>
      <div className="flex-1 overflow-y-auto px-4 py-4 text-sm">
        {estado.carregando ? (
          <p role="status" className="flex items-center gap-2 text-muted-foreground">
            <LoaderCircle className="size-4 animate-spin" aria-hidden /> Carregando o documento…
          </p>
        ) : "erro" in estado ? (
          <p role="alert" className="text-destructive">
            Não foi possível carregar o documento: {estado.erro}
          </p>
        ) : (
          <Dados d={estado.dado} />
        )}
      </div>
    </aside>
  );
}

function Dados({ d }: { d: Documento }) {
  const temVersao = d.tipo === "nt" || d.tipo === "tabela";
  return (
    <div className="flex flex-col gap-4">
      <div>
        <p className="text-xs text-muted-foreground">{TIPO_DOCUMENTO[d.tipo] ?? d.tipo}</p>
        <p className="text-base font-semibold">{d.identificador}</p>
        {d.titulo && <p className="mt-1 text-muted-foreground">{d.titulo}</p>}
      </div>
      <p className="text-xs text-muted-foreground">
        A citação deste documento sustenta os dados abaixo (datas e versão), não um trecho do texto.
      </p>
      <dl className="grid grid-cols-[max-content_1fr] gap-x-3 gap-y-1">
        {d.data_norma && !temVersao && (
          <>
            <dt className="text-muted-foreground">Data da norma</dt>
            <dd>{dataBr(d.data_norma)}</dd>
          </>
        )}
        {temVersao && (
          <>
            <dt className="text-muted-foreground">Versão</dt>
            <dd>{d.versao}</dd>
          </>
        )}
        <dt className="text-muted-foreground">Publicação</dt>
        <dd>{dataBr(d.data_publicacao)}</dd>
        <dt className="text-muted-foreground">Início da vigência</dt>
        <dd>{dataBr(d.vigencia_inicio)}</dd>
        {d.vigencia_fim && (
          <>
            <dt className="text-muted-foreground">Fim da vigência</dt>
            <dd>{dataBr(d.vigencia_fim)}</dd>
          </>
        )}
        <dt className="text-muted-foreground">Órgão</dt>
        <dd>{d.orgao}</dd>
      </dl>
      <a
        href={d.url_oficial}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
      >
        Abrir na fonte oficial <ExternalLink className="size-3.5" aria-hidden />
      </a>
      {d.versoes.length > 1 && (
        <section aria-label="Versões">
          <h3 className="mb-2 font-medium">Versões</h3>
          <ol className="flex flex-col gap-1">
            {[...d.versoes].reverse().map((v) => (
              <li key={v.id} className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs">{v.versao}</span>
                <span className="text-muted-foreground">
                  publicada em {dataBr(v.data_publicacao)} · vigência desde {dataBr(v.vigencia_inicio)}
                </span>
                {v.atual && <Badge variant="secondary">esta versão</Badge>}
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}
