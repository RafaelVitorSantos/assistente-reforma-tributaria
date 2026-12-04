import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

import { StatusApi } from "@/components/status-api";
import { Badge } from "@/components/ui/badge";
import { buscarFontes, type Fonte } from "@/lib/api";
import { SITUACAO_VERSAO, TIPO_DOCUMENTO, dataBr } from "@/lib/formatos";

export default function PaginaFontes({ searchParams }: PageProps<"/fontes">) {
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-4 py-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Fontes da base</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Normas, NTs e tabelas ingeridas, com as versões e a situação de cada uma na data escolhida. A situação vem
          dos trechos em vigor na base.
        </p>
      </div>
      <Suspense fallback={<p role="status" className="text-sm text-muted-foreground">Carregando as fontes…</p>}>
        <ListaFontes searchParams={searchParams} />
      </Suspense>
      <Suspense fallback={null}>
        <StatusApi />
      </Suspense>
    </div>
  );
}

const VARIANTE: Record<string, "secondary" | "outline" | "destructive"> = {
  vigente: "secondary",
  futura: "outline",
  revogada: "destructive",
};

async function ListaFontes({ searchParams }: { searchParams: PageProps<"/fontes">["searchParams"] }) {
  const { data } = await searchParams;
  const dataParam = typeof data === "string" && /^\d{4}-\d{2}-\d{2}$/.test(data) ? data : undefined;
  let resultado: Awaited<ReturnType<typeof buscarFontes>>;
  try {
    resultado = await buscarFontes(dataParam);
  } catch (e) {
    return (
      <p role="alert" className="text-sm text-destructive">
        Não foi possível carregar as fontes: {e instanceof Error ? e.message : "falha"}
      </p>
    );
  }
  return (
    <>
      <form method="get" className="flex flex-wrap items-center gap-2 text-sm">
        <label htmlFor="data" className="text-muted-foreground">
          Situação em
        </label>
        <input
          id="data"
          name="data"
          type="date"
          defaultValue={resultado.data_referencia}
          min="2020-01-01"
          max="2040-12-31"
          className="rounded-md border bg-background px-2 py-1"
        />
        <button type="submit" className="rounded-md border px-2 py-1 hover:bg-muted">
          Atualizar
        </button>
      </form>
      <ul className="flex flex-col gap-4">
        {resultado.fontes.map((f) => (
          <li key={f.identificador}>
            <CartaoFonte fonte={f} />
          </li>
        ))}
      </ul>
    </>
  );
}

function CartaoFonte({ fonte }: { fonte: Fonte }) {
  const versoes = [...fonte.versoes].reverse(); // mais recente primeiro
  const comparavel = fonte.tipo === "nt" && fonte.versoes.length > 1;
  return (
    <section aria-labelledby={`f-${fonte.identificador}`} className="rounded-lg border p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={`f-${fonte.identificador}`} className="font-semibold">
          {fonte.identificador}
        </h2>
        <span className="text-xs text-muted-foreground">
          {TIPO_DOCUMENTO[fonte.tipo] ?? fonte.tipo} · {fonte.orgao}
        </span>
      </div>
      {fonte.titulo && <p className="mt-1 text-sm text-muted-foreground">{fonte.titulo}</p>}
      <div className="relative mt-3 overflow-x-auto">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="text-left text-xs text-muted-foreground">
              <th scope="col" className="border-b py-1 pr-3 font-medium">Versão</th>
              <th scope="col" className="border-b py-1 pr-3 font-medium">Publicação</th>
              <th scope="col" className="border-b py-1 pr-3 font-medium">Início da vigência</th>
              <th scope="col" className="border-b py-1 pr-3 font-medium">Situação</th>
              <th scope="col" className="border-b py-1 pr-3 font-medium">Trechos em vigor</th>
              <th scope="col" className="border-b py-1 font-medium"><span className="sr-only">Link</span></th>
            </tr>
          </thead>
          <tbody>
            {versoes.map((v) => (
              <tr key={v.documento_id}>
                <td className="border-b py-1 pr-3 font-mono text-xs">{v.versao}</td>
                <td className="border-b py-1 pr-3">{dataBr(v.data_publicacao)}</td>
                <td className="border-b py-1 pr-3">{dataBr(v.vigencia_inicio)}</td>
                <td className="border-b py-1 pr-3">
                  <Badge variant={VARIANTE[v.situacao] ?? "outline"}>{SITUACAO_VERSAO[v.situacao] ?? v.situacao}</Badge>
                </td>
                <td className="border-b py-1 pr-3">
                  {v.trechos_vigentes} de {v.trechos}
                </td>
                <td className="border-b py-1">
                  <a
                    href={v.url_oficial}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`Fonte oficial de ${fonte.identificador} ${v.versao}`}
                    className="text-primary"
                  >
                    <ExternalLink className="size-3.5" aria-hidden />
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {comparavel && <FormDiff fonte={fonte} />}
    </section>
  );
}

function FormDiff({ fonte }: { fonte: Fonte }) {
  const vs = fonte.versoes;
  return (
    <form action="/fontes/diff" method="get" className="mt-3 flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted-foreground">Comparar versões:</span>
      <label className="sr-only" htmlFor={`de-${fonte.identificador}`}>
        Versão anterior
      </label>
      <select
        id={`de-${fonte.identificador}`}
        name="de"
        defaultValue={vs[vs.length - 2].documento_id}
        className="rounded-md border bg-background px-2 py-1"
      >
        {vs.map((v) => (
          <option key={v.documento_id} value={v.documento_id}>
            {v.versao}
          </option>
        ))}
      </select>
      <span aria-hidden>→</span>
      <label className="sr-only" htmlFor={`para-${fonte.identificador}`}>
        Versão nova
      </label>
      <select
        id={`para-${fonte.identificador}`}
        name="para"
        defaultValue={vs[vs.length - 1].documento_id}
        className="rounded-md border bg-background px-2 py-1"
      >
        {vs.map((v) => (
          <option key={v.documento_id} value={v.documento_id}>
            {v.versao}
          </option>
        ))}
      </select>
      <button type="submit" className="rounded-md border px-2 py-1 hover:bg-muted">
        Ver diferenças
      </button>
      <Link href="/" className="sr-only">
        Voltar ao chat
      </Link>
    </form>
  );
}
