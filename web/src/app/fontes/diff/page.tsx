import Link from "next/link";
import { Suspense } from "react";

import { Badge } from "@/components/ui/badge";
import { buscarDiff, type Diferenca } from "@/lib/api";
import { diffPalavras } from "@/lib/diff";
import { dataBr } from "@/lib/formatos";

export default function PaginaDiff({ searchParams }: PageProps<"/fontes/diff">) {
  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-4 px-4 py-6">
      <Link href="/fontes" className="text-sm text-primary underline-offset-4 hover:underline">
        ← Fontes
      </Link>
      <Suspense fallback={<p role="status" className="text-sm text-muted-foreground">Comparando as versões…</p>}>
        <ConteudoDiff searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

const ROTULO = { criado: "Criado", alterado: "Alterado", removido: "Removido" } as const;

async function ConteudoDiff({ searchParams }: { searchParams: PageProps<"/fontes/diff">["searchParams"] }) {
  const sp = await searchParams;
  const de = Number(sp.de);
  const para = Number(sp.para);
  if (!Number.isInteger(de) || !Number.isInteger(para) || de < 1 || para < 1) {
    return <p role="alert" className="text-sm text-destructive">Escolha duas versões para comparar.</p>;
  }
  let diff: Awaited<ReturnType<typeof buscarDiff>>;
  try {
    diff = await buscarDiff(de, para);
  } catch (e) {
    return (
      <p role="alert" className="text-sm text-destructive">
        Não foi possível comparar: {e instanceof Error ? e.message : "falha"}
      </p>
    );
  }
  return (
    <>
      <div>
        <h1 className="text-xl font-semibold tracking-tight">
          {diff.para.identificador}: v{diff.de.versao} → v{diff.para.versao}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Publicações em {dataBr(diff.de.data_publicacao)} e {dataBr(diff.para.data_publicacao)}.{" "}
          {diff.contagem.criado} criados, {diff.contagem.alterado} alterados, {diff.contagem.removido} removidos. O
          histórico de alterações (cronograma) fica fora da comparação.
        </p>
      </div>
      {diff.diferencas.length === 0 ? (
        <p className="text-sm">Nenhum dispositivo mudou entre essas versões.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {diff.diferencas.map((d) => (
            <li key={d.chave} className="rounded-lg border p-3 text-sm">
              <ItemDiff d={d} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function ItemDiff({ d }: { d: Diferenca }) {
  const pedacos = d.tipo === "alterado" ? diffPalavras(d.texto_anterior ?? "", d.texto_novo ?? "") : null;
  return (
    <>
      <p className="mb-2 flex flex-wrap items-center gap-2">
        <Badge variant={d.tipo === "removido" ? "destructive" : d.tipo === "criado" ? "secondary" : "outline"}>
          {ROTULO[d.tipo]}
        </Badge>
        <span className="font-medium">{d.dispositivo}</span>
      </p>
      {d.tipo === "criado" && <p className="whitespace-pre-wrap">{d.texto_novo}</p>}
      {d.tipo === "removido" && <p className="whitespace-pre-wrap text-muted-foreground line-through">{d.texto_anterior}</p>}
      {d.tipo === "alterado" &&
        (pedacos ? (
          <p className="whitespace-pre-wrap">
            {pedacos.map((p, i) =>
              p.tipo === "igual" ? (
                <span key={i}>{p.texto}</span>
              ) : p.tipo === "removido" ? (
                <del key={i} className="bg-destructive/15 text-destructive">
                  {p.texto}
                </del>
              ) : (
                <ins key={i} className="bg-emerald-500/15 text-emerald-700 no-underline dark:text-emerald-400">
                  {p.texto}
                </ins>
              ),
            )}
          </p>
        ) : (
          <div className="grid gap-2 md:grid-cols-2">
            <p className="whitespace-pre-wrap text-muted-foreground">{d.texto_anterior}</p>
            <p className="whitespace-pre-wrap">{d.texto_novo}</p>
          </div>
        ))}
    </>
  );
}
