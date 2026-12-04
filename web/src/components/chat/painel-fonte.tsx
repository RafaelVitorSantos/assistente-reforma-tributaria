"use client";

import { CircleExclamationPoint, ExternalLink, LoaderCircle, RotateCcwClock, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CRT, SITUACAO_REGRA, TIPO_DOCUMENTO, dataBr, vigenciaBr } from "@/lib/formatos";

type Vigencia = { inicio: string | null; fim: string | null };

export type DetalheTrecho = {
  id: number;
  data_referencia: string;
  vigente_na_data: boolean;
  documento: {
    tipo: string;
    identificador: string;
    versao: string;
    titulo: string | null;
    orgao: string;
    data_norma: string | null;
    data_publicacao: string | null;
    vigencia_inicio: string | null;
    status: string;
    url_oficial: string;
  };
  dispositivo: string;
  texto: string;
  contexto: string | null;
  vigencia: Vigencia;
  redacao: string | null;
  alterado_por: string | null;
  historico: {
    id: number;
    versao: string;
    vigencia: Vigencia;
    redacao: string | null;
    alterado_por: string | null;
    texto: string;
    igual_anterior: boolean;
    atual: boolean;
  }[];
  regra?: {
    codigo: string;
    situacoes: {
      modelo: number;
      crt: number;
      situacao: string;
      inicio: string | null;
      fim: string | null;
      precisao: string | null;
      nota: string | null;
      aviso: { trecho_id: number; data: string; url: string } | null;
    }[];
    alertas: string[];
    precedencia: unknown;
    removida_por: unknown;
  };
};

type Estado = { carregando: true } | { carregando: false; erro: string } | { carregando: false; dado: DetalheTrecho };

/** Painel lateral do chip: trecho original, norma, dispositivo, vigência, link e histórico. */
export function PainelFonte({
  trechoId,
  dataReferencia,
  aoFechar,
}: {
  trechoId: number;
  dataReferencia: string;
  aoFechar: () => void;
}) {
  const [estado, setEstado] = useState<Estado>({ carregando: true });

  // quem usa monta o painel com `key` = trecho + data: cada troca começa em "carregando"
  useEffect(() => {
    const ctrl = new AbortController();
    fetch(`/api/trechos/${trechoId}?data=${dataReferencia}`, { signal: ctrl.signal })
      .then(async (r) => {
        if (!r.ok) throw new Error(r.status === 404 ? "trecho não encontrado" : `HTTP ${r.status}`);
        setEstado({ carregando: false, dado: (await r.json()) as DetalheTrecho });
      })
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) {
          setEstado({ carregando: false, erro: e instanceof Error ? e.message : "falha ao carregar" });
        }
      });
    return () => ctrl.abort();
  }, [trechoId, dataReferencia]);

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [aoFechar]);

  return (
    <aside
      aria-label="Fonte citada"
      className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col border-l bg-background shadow-xl lg:static lg:z-auto lg:h-full lg:w-[28rem] lg:max-w-none lg:shrink-0 lg:shadow-none"
    >
      <div className="flex items-center justify-between border-b px-4 py-3">
        <h2 className="font-medium">Fonte citada</h2>
        <Button variant="ghost" size="icon" aria-label="Fechar painel da fonte" onClick={aoFechar}>
          <X aria-hidden />
        </Button>
      </div>
      <div className="flex-1 overflow-y-auto px-4 py-4 text-sm">
        {estado.carregando ? (
          <p role="status" className="flex items-center gap-2 text-muted-foreground">
            <LoaderCircle className="size-4 animate-spin" aria-hidden /> Carregando o trecho…
          </p>
        ) : "erro" in estado ? (
          <p role="alert" className="text-destructive">
            Não foi possível carregar o trecho: {estado.erro}
          </p>
        ) : (
          <ConteudoPainel d={estado.dado} />
        )}
      </div>
    </aside>
  );
}

function ConteudoPainel({ d }: { d: DetalheTrecho }) {
  const doc = d.documento;
  return (
    <div className="flex flex-col gap-5">
      <section aria-label="Identificação">
        <p className="text-xs text-muted-foreground">{TIPO_DOCUMENTO[doc.tipo] ?? doc.tipo}</p>
        <p className="text-base font-semibold">{doc.identificador}</p>
        <p className="mt-1">{d.dispositivo}</p>
        <dl className="mt-3 grid grid-cols-[max-content_1fr] gap-x-3 gap-y-1">
          {doc.data_norma && doc.tipo !== "nt" && doc.tipo !== "tabela" && (
            <>
              <dt className="text-muted-foreground">Data da norma</dt>
              <dd>{dataBr(doc.data_norma)}</dd>
            </>
          )}
          <dt className="text-muted-foreground">Versão</dt>
          <dd>
            {doc.versao}
            {doc.data_publicacao && ` · publicada em ${dataBr(doc.data_publicacao)}`}
          </dd>
          <dt className="text-muted-foreground">Vigência</dt>
          <dd className="flex flex-wrap items-center gap-2">
            {vigenciaBr(d.vigencia.inicio, d.vigencia.fim)}
            <Badge variant={d.vigente_na_data ? "secondary" : "destructive"}>
              {d.vigente_na_data
                ? `vigente em ${dataBr(d.data_referencia)}`
                : `fora da vigência em ${dataBr(d.data_referencia)}`}
            </Badge>
          </dd>
          {d.alterado_por && (
            <>
              <dt className="text-muted-foreground">Redação dada por</dt>
              <dd>{d.alterado_por}</dd>
            </>
          )}
          <dt className="text-muted-foreground">Órgão</dt>
          <dd>{doc.orgao}</dd>
        </dl>
        <a
          href={doc.url_oficial}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-3 inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
        >
          Abrir na fonte oficial <ExternalLink className="size-3.5" aria-hidden />
        </a>
      </section>

      {d.contexto && (
        <details className="rounded-md border px-3 py-2">
          <summary className="cursor-pointer text-muted-foreground">Contexto (dispositivos acima)</summary>
          <p className="mt-2 whitespace-pre-wrap text-muted-foreground">{d.contexto}</p>
        </details>
      )}

      <section aria-label="Texto do trecho">
        <h3 className="mb-1 font-medium">Texto</h3>
        {d.redacao === "anterior" && (
          <p className="mb-2 text-xs text-destructive">Redação anterior, não mais vigente.</p>
        )}
        <blockquote className="border-l-2 pl-3 whitespace-pre-wrap">{d.texto}</blockquote>
      </section>

      {d.regra && <SituacaoRegra regra={d.regra} />}

      {d.historico.length > 1 && (
        <section aria-label="Histórico de versões">
          <h3 className="mb-2 flex items-center gap-1 font-medium">
            <RotateCcwClock className="size-4" aria-hidden /> Histórico de versões
          </h3>
          <ol className="flex flex-col gap-2">
            {[...d.historico].reverse().map((h) => (
              <li key={h.id} className={h.atual ? "rounded-md border border-primary/40 p-2" : "rounded-md border p-2"}>
                <p className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{h.versao}</span>
                  <span className="text-muted-foreground">{vigenciaBr(h.vigencia.inicio, h.vigencia.fim)}</span>
                  {h.atual && <Badge variant="secondary">esta versão</Badge>}
                  {h.alterado_por && <span className="text-xs text-muted-foreground">redação: {h.alterado_por}</span>}
                </p>
                {h.igual_anterior ? (
                  <p className="mt-1 text-xs text-muted-foreground">Texto igual ao da versão anterior.</p>
                ) : (
                  !h.atual && (
                    <details className="mt-1">
                      <summary className="cursor-pointer text-xs text-muted-foreground">Ver texto</summary>
                      <p className="mt-1 whitespace-pre-wrap">{h.texto}</p>
                    </details>
                  )
                )}
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}

function SituacaoRegra({ regra }: { regra: NonNullable<DetalheTrecho["regra"]> }) {
  const crts = [...new Set(regra.situacoes.map((s) => s.crt))].sort();
  const modelos = [...new Set(regra.situacoes.map((s) => s.modelo))].sort();
  const celula = (crt: number, modelo: number) => regra.situacoes.find((s) => s.crt === crt && s.modelo === modelo);
  return (
    <section aria-label="Situação de vigência da regra">
      <h3 className="mb-2 font-medium">Situação da regra {regra.codigo}</h3>
      {regra.alertas.map((a) => (
        <p key={a} role="note" className="mb-2 flex gap-1 rounded-md bg-destructive/10 p-2 text-xs">
          <CircleExclamationPoint className="mt-0.5 size-3.5 shrink-0" aria-hidden /> {a}
        </p>
      ))}
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr>
              <th scope="col" className="border-b py-1 pr-2 text-left font-medium">CRT</th>
              {modelos.map((m) => (
                <th key={m} scope="col" className="border-b py-1 pr-2 text-left font-medium">
                  {m === 55 ? "NF-e (55)" : "NFC-e (65)"}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {crts.map((crt) => (
              <tr key={crt}>
                <th scope="row" className="border-b py-1 pr-2 text-left font-normal">{CRT[crt] ?? crt}</th>
                {modelos.map((m) => {
                  const s = celula(crt, m);
                  return (
                    <td key={m} className="border-b py-1 pr-2 align-top">
                      {s ? (
                        <>
                          {SITUACAO_REGRA[s.situacao] ?? s.situacao}
                          {s.inicio && ` desde ${dataBr(s.inicio)}`}
                          {s.fim && ` até ${dataBr(s.fim)}`}
                          {s.aviso && (
                            <a
                              href={s.aviso.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="block text-primary underline-offset-4 hover:underline"
                            >
                              data fixada por aviso do Portal DF-e de {dataBr(s.aviso.data)}
                            </a>
                          )}
                          {s.nota && <span className="block text-muted-foreground">{s.nota}</span>}
                        </>
                      ) : (
                        "—"
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
