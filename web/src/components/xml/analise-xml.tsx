"use client";

import { FileUp, LoaderCircle, Sparkles } from "lucide-react";
import Link from "next/link";
import { useCallback, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { dataBr, hojeBrasilia } from "@/lib/formatos";

export type Achado = {
  codigo: string;
  mensagem: string;
  item?: number;
  caminho?: string;
  encontrado?: string;
  esperado?: string;
  severidade: "erro" | "aviso" | "info";
  icone: string;
  regra_trecho_id: number | null;
  situacao_da_regra: { situacao: string; desde?: string | null; nt?: string };
};

export type Analise = {
  id: string;
  data_referencia: string;
  documento: {
    modelo: number;
    versao_leiaute: string;
    chave_de_acesso: string;
    crt: number | null;
    uf: string | null;
    data_emissao: string | null;
    finalidade: number | null;
    emitente: string;
    destinatario: string;
    itens: number;
    itens_com_ibscbs: number;
  };
  xsd: { pacote: string; valido: boolean; sem_assinatura: boolean; erros: { caminho: string; mensagem: string }[] };
  achados: Achado[];
  contagem: { erro: number; aviso: number; info: number };
  regras_avaliadas: string[];
  regras_que_nao_se_aplicam: Record<string, string>;
  recalculo: {
    itens: Record<string, unknown>[];
    totais: Record<string, { informado: string | null; soma_dos_itens: string | null }>;
  };
  limites: string[];
};

const SITUACAO: Record<string, string> = {
  definida: "definida",
  implementacao_futura: "implementação futura",
  incerta: "incerta",
  sem_linha_de_vigencia: "sem situação cadastrada",
};

const ROTULO_SEVERIDADE = { erro: "Rejeição", aviso: "Atenção", info: "Informação" } as const;

/** Pergunta enviada ao chat: o modelo lê o achado pela ferramenta analisar_xml (id da análise). */
export function perguntaDoAchado(a: Achado, analiseId: string): string {
  const onde = a.item ? ` do item ${a.item}` : "";
  return `Explique o achado ${a.codigo}${onde} da análise de XML ${analiseId}: o que a regra da NT exige, por que o documento falhou e como corrigir.`;
}

export function AnaliseXml() {
  const [dataRef, setDataRef] = useState(() => hojeBrasilia());
  const [analise, setAnalise] = useState<Analise | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [arrastando, setArrastando] = useState(false);
  const entrada = useRef<HTMLInputElement | null>(null);

  const enviar = useCallback(
    async (arquivo: File) => {
      setErro(null);
      setAnalise(null);
      if (arquivo.size > 5 * 1024 * 1024) {
        setErro("O arquivo passa do limite de 5 MB.");
        return;
      }
      setEnviando(true);
      try {
        const form = new FormData();
        form.append("arquivo", arquivo);
        form.append("data_referencia", dataRef);
        const r = await fetch("/api/xml/analisar", { method: "POST", body: form });
        const corpo = (await r.json().catch(() => null)) as (Analise & { detail?: string }) | null;
        if (!r.ok || !corpo) throw new Error(corpo?.detail ?? `não foi possível analisar (HTTP ${r.status})`);
        setAnalise(corpo);
      } catch (e) {
        setErro(e instanceof Error ? e.message : "falha de rede");
      } finally {
        setEnviando(false);
      }
    },
    [dataRef],
  );

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-5 px-4 py-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Análise de XML (NF-e e NFC-e)</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Validação determinística, sem IA: leitura, XSD do leiaute, 20 regras da NT 2025.002 e recálculo do IBS e da CBS.
          O XML não é guardado: só o resultado, com CPF e CNPJ mascarados.
        </p>
      </div>

      <label className="flex flex-wrap items-center gap-2 text-sm">
        Regras vigentes em:
        <input
          type="date"
          value={dataRef}
          min="2020-01-01"
          max="2040-12-31"
          onChange={(e) => e.target.value && setDataRef(e.target.value)}
          className="rounded-md border bg-background px-2 py-1"
        />
      </label>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setArrastando(true);
        }}
        onDragLeave={() => setArrastando(false)}
        onDrop={(e) => {
          e.preventDefault();
          setArrastando(false);
          const f = e.dataTransfer.files[0];
          if (f) void enviar(f);
        }}
        className={`flex flex-col items-center gap-2 rounded-lg border-2 border-dashed px-4 py-10 text-center ${arrastando ? "border-primary bg-primary/5" : ""}`}
      >
        {enviando ? (
          <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
            <LoaderCircle className="size-4 animate-spin" aria-hidden /> Analisando…
          </p>
        ) : (
          <>
            <FileUp className="size-6 text-muted-foreground" aria-hidden />
            <p className="text-sm">Arraste o XML da NF-e ou da NFC-e para cá</p>
            <input
              ref={entrada}
              id="arquivo-xml"
              type="file"
              accept=".xml,text/xml,application/xml"
              className="sr-only"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void enviar(f);
                e.target.value = "";
              }}
            />
            <Button variant="outline" onClick={() => entrada.current?.click()}>
              Escolher arquivo
            </Button>
          </>
        )}
      </div>

      {erro && (
        <p role="alert" className="text-sm text-destructive">
          {erro}
        </p>
      )}
      {analise && <Diagnostico a={analise} />}
    </div>
  );
}

function Diagnostico({ a }: { a: Analise }) {
  const d = a.documento;
  const totalAchados = a.achados.length;
  return (
    <div className="flex flex-col gap-5" aria-live="polite">
      <section aria-label="Resumo do documento" className="rounded-lg border p-4">
        <h2 className="mb-2 font-medium">Resumo do documento</h2>
        <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm sm:grid-cols-[max-content_minmax(0,1fr)_max-content_minmax(0,1fr)]">
          <dt className="text-muted-foreground">Modelo</dt>
          <dd>{d.modelo === 55 ? "NF-e (55)" : "NFC-e (65)"}</dd>
          <dt className="text-muted-foreground">Leiaute</dt>
          <dd>{d.versao_leiaute}</dd>
          <dt className="text-muted-foreground">Emitente</dt>
          <dd className="font-mono text-xs">{d.emitente}</dd>
          <dt className="text-muted-foreground">Destinatário</dt>
          <dd className="font-mono text-xs">{d.destinatario}</dd>
          <dt className="text-muted-foreground">CRT</dt>
          <dd>{d.crt ?? "—"}</dd>
          <dt className="text-muted-foreground">UF</dt>
          <dd>{d.uf ?? "—"}</dd>
          <dt className="text-muted-foreground">Emissão</dt>
          <dd>{dataBr(d.data_emissao)}</dd>
          <dt className="text-muted-foreground">Itens</dt>
          <dd>
            {d.itens} ({d.itens_com_ibscbs} com IBS/CBS)
          </dd>
          <dt className="text-muted-foreground">Chave</dt>
          <dd className="font-mono text-xs break-all">{d.chave_de_acesso}</dd>
        </dl>
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          Leiaute (XSD {a.xsd.pacote}):{" "}
          <Badge variant={a.xsd.valido ? "secondary" : "destructive"}>{a.xsd.valido ? "válido" : "com erros"}</Badge>
          {a.xsd.sem_assinatura && <Badge variant="outline">sem assinatura digital (não verificada)</Badge>}
        </p>
        {a.xsd.erros.length > 0 && (
          <ul className="mt-2 list-disc pl-5 text-sm text-destructive">
            {a.xsd.erros.map((e, i) => (
              <li key={i}>
                <span className="font-mono text-xs">{e.caminho}</span>: {e.mensagem}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-label="Achados">
        <h2 className="mb-2 flex flex-wrap items-center gap-2 font-medium">
          Achados
          <Badge variant="destructive">🔴 {a.contagem.erro}</Badge>
          <Badge variant="outline">🟡 {a.contagem.aviso}</Badge>
          <Badge variant="secondary">🔵 {a.contagem.info}</Badge>
          <span className="text-xs font-normal text-muted-foreground">em {dataBr(a.data_referencia)}</span>
        </h2>
        {totalAchados === 0 ? (
          <p className="rounded-lg border p-4 text-sm">
            Nenhuma das {a.regras_avaliadas.length} regras avaliadas encontrou problema neste documento.
          </p>
        ) : (
          <div className="relative overflow-x-auto rounded-lg border">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="text-left text-xs text-muted-foreground">
                  <th scope="col" className="border-b p-2 font-medium">Sev.</th>
                  <th scope="col" className="border-b p-2 font-medium">Regra</th>
                  <th scope="col" className="border-b p-2 font-medium">Item · campo</th>
                  <th scope="col" className="border-b p-2 font-medium">Encontrado</th>
                  <th scope="col" className="border-b p-2 font-medium">Esperado</th>
                  <th scope="col" className="border-b p-2 font-medium">Situação da regra</th>
                  <th scope="col" className="border-b p-2 font-medium"><span className="sr-only">Ação</span></th>
                </tr>
              </thead>
              <tbody>
                {a.achados.map((x, i) => (
                  <tr key={i} className="align-top">
                    <td className="border-b p-2" title={ROTULO_SEVERIDADE[x.severidade]}>
                      <span aria-label={ROTULO_SEVERIDADE[x.severidade]}>{x.icone}</span>
                    </td>
                    <td className="border-b p-2">
                      <span className="font-mono text-xs font-semibold">{x.codigo}</span>
                      <span className="block text-muted-foreground">{x.mensagem}</span>
                    </td>
                    <td className="border-b p-2">
                      {x.item ? `item ${x.item}` : "documento"}
                      {x.caminho && <span className="block font-mono text-xs break-all text-muted-foreground">{x.caminho}</span>}
                    </td>
                    <td className="border-b p-2 font-mono text-xs">{x.encontrado ?? "—"}</td>
                    <td className="border-b p-2 font-mono text-xs">{x.esperado ?? "—"}</td>
                    <td className="border-b p-2 text-xs">
                      {SITUACAO[x.situacao_da_regra.situacao] ?? x.situacao_da_regra.situacao}
                      {x.situacao_da_regra.desde && ` desde ${dataBr(x.situacao_da_regra.desde)}`}
                      {x.situacao_da_regra.nt && <span className="block text-muted-foreground">{x.situacao_da_regra.nt}</span>}
                    </td>
                    <td className="border-b p-2">
                      <Link
                        href={`/?pergunta=${encodeURIComponent(perguntaDoAchado(x, a.id))}&data=${a.data_referencia}`}
                        className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs hover:bg-muted"
                        aria-label={`Explicar o achado ${x.codigo} com IA`}
                      >
                        <Sparkles className="size-3.5" aria-hidden /> Explicar com IA
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {Object.keys(a.recalculo.totais).length > 0 && (
        <section aria-label="Recálculo dos totais" className="rounded-lg border p-4">
          <h2 className="mb-2 font-medium">Totais do IBS/CBS: informado × soma dos itens</h2>
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="text-left text-xs text-muted-foreground">
                <th scope="col" className="border-b py-1 font-medium">Total</th>
                <th scope="col" className="border-b py-1 font-medium">Informado</th>
                <th scope="col" className="border-b py-1 font-medium">Soma dos itens</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(a.recalculo.totais).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row" className="border-b py-1 text-left font-normal">{k}</th>
                  <td className="border-b py-1 font-mono text-xs">{v.informado ?? "—"}</td>
                  <td className="border-b py-1 font-mono text-xs">{v.soma_dos_itens ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section aria-label="Limites da análise" className="text-xs text-muted-foreground">
        <h2 className="mb-1 font-medium text-foreground">Limites desta análise</h2>
        <ul className="list-disc pl-5">
          {a.limites.map((l) => (
            <li key={l}>{l}</li>
          ))}
          {Object.keys(a.regras_que_nao_se_aplicam).length > 0 && (
            <li>
              Regras que o documento viola, mas não se aplicam ao CRT {d.crt ?? "—"} e ao modelo {d.modelo} nesta data:{" "}
              {Object.keys(a.regras_que_nao_se_aplicam).join(", ")}.
            </li>
          )}
        </ul>
      </section>
    </div>
  );
}
