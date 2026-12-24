"use client";

import { CircleAlert, CircleCheck, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { enviarJson, mensagemDeErro as msg, pedir } from "@/lib/pedir";

type AliquotaPendente = {
  id: number;
  tributo: string;
  ambiente: string;
  vigencia_inicio: string;
  vigencia_fim: string | null;
  aliquota: string;
  fonte_identificador: string;
  fonte_versao: string;
  fonte_dispositivo: string;
};

type EspecificacaoPendente = { id: string; numero: number; titulo: string; chamado_id: string | null };

type Solucao = {
  id: number;
  titulo: string;
  codigos: string[];
  status: "ativa" | "revogada";
  analista: string;
  aprovado_em: string;
  especificacao_id: string;
  especificacao_numero: number;
};

type Pendentes = { aliquotas: AliquotaPendente[]; especificacoes: EspecificacaoPendente[] };

const TRIBUTO: Record<string, string> = { IBS_UF: "IBS da UF", IBS_MUN: "IBS do município", CBS: "CBS" };
const dataBr = (d: string) => new Date(`${d.slice(0, 10)}T12:00:00`).toLocaleDateString("pt-BR");

export function Aprovacoes() {
  const [pendentes, setPendentes] = useState<Pendentes | null>(null);
  const [solucoes, setSolucoes] = useState<Solucao[]>([]);
  const [analista, setAnalista] = useState("");
  const [nota, setNota] = useState("");
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro"; texto: string } | null>(null);
  const [ocupado, setOcupado] = useState(false);

  const carregar = useCallback(() => {
    Promise.all([pedir<Pendentes>("/api/aprovacoes"), pedir<Solucao[]>("/api/solucoes?status=ativa")])
      .then(([p, s]) => {
        setPendentes(p);
        setSolucoes(s);
      })
      .catch((e: unknown) => setAviso({ tipo: "erro", texto: `Não foi possível carregar: ${msg(e)}` }));
  }, []);
  useEffect(carregar, [carregar]);

  const semNome = analista.trim().length < 2;

  const decidir = async (url: string, corpo: Record<string, unknown>, ok: string) => {
    setOcupado(true);
    setAviso(null);
    try {
      await pedir(url, enviarJson("POST", { analista: analista.trim(), ...corpo }));
      setAviso({ tipo: "ok", texto: ok });
      setNota("");
      carregar();
    } catch (e) {
      setAviso({ tipo: "erro", texto: msg(e) });
    } finally {
      setOcupado(false);
    }
  };

  const botoes = (base: string, rotulo: string) => (
    <div className="flex gap-2">
      <Button
        type="button"
        size="sm"
        disabled={semNome || ocupado}
        aria-label={`Aprovar ${rotulo}`}
        onClick={() => void decidir(base, { decisao: "aprovar", nota: nota || null }, `${rotulo}: aprovada.`)}
      >
        Aprovar
      </Button>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={semNome || ocupado}
        aria-label={`Rejeitar ${rotulo}`}
        onClick={() => void decidir(base, { decisao: "rejeitar", nota: nota || null }, `${rotulo}: rejeitada.`)}
      >
        Rejeitar
      </Button>
    </div>
  );

  const vazio = pendentes && pendentes.aliquotas.length === 0 && pendentes.especificacoes.length === 0;

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-6">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold">
          <ShieldCheck className="size-5" aria-hidden /> Aprovações do analista fiscal
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Nada fiscal novo vale antes desta aprovação: alíquotas entram na validação e no cálculo; especificações ligadas a um
          chamado viram solução conhecida para o Suporte.
        </p>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row">
        <label className="flex flex-1 flex-col gap-1 text-sm">
          <span className="font-medium">Seu nome (analista fiscal)</span>
          <input className="rounded-md border bg-background px-3 py-2" value={analista} maxLength={120} onChange={(e) => setAnalista(e.target.value)} />
        </label>
        <label className="flex flex-[2] flex-col gap-1 text-sm">
          <span className="font-medium">Nota da decisão (opcional; obrigatória ao revogar)</span>
          <input className="rounded-md border bg-background px-3 py-2" value={nota} maxLength={2000} onChange={(e) => setNota(e.target.value)} />
        </label>
      </div>

      {aviso &&
        (aviso.tipo === "ok" ? (
          <p role="status" className="flex items-center gap-1.5 text-sm text-emerald-700 dark:text-emerald-400">
            <CircleCheck className="size-4" aria-hidden /> {aviso.texto}
          </p>
        ) : (
          <p role="alert" className="flex items-center gap-1.5 text-sm text-destructive">
            <CircleAlert className="size-4" aria-hidden /> {aviso.texto}
          </p>
        ))}

      {vazio && <p className="text-sm text-muted-foreground">Nada aguardando aprovação.</p>}

      {pendentes && pendentes.especificacoes.length > 0 && (
        <section aria-label="Especificações aguardando aprovação" className="flex flex-col gap-2">
          <h2 className="font-semibold">Especificações</h2>
          <ul className="flex flex-col gap-2">
            {pendentes.especificacoes.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm">
                <span>
                  <Link href={`/especificacoes?id=${e.id}`} className="font-medium hover:underline">
                    #{e.numero} {e.titulo}
                  </Link>
                  {e.chamado_id && <span className="ml-2 text-xs text-muted-foreground">(de um chamado: vira solução conhecida)</span>}
                </span>
                {botoes(`/api/aprovacoes/especificacao/${e.id}`, `Especificação #${e.numero}`)}
              </li>
            ))}
          </ul>
        </section>
      )}

      {pendentes && pendentes.aliquotas.length > 0 && (
        <section aria-label="Alíquotas aguardando aprovação" className="flex flex-col gap-2">
          <h2 className="font-semibold">Alíquotas</h2>
          <ul className="flex flex-col gap-2">
            {pendentes.aliquotas.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm">
                <span>
                  <strong className="font-medium">
                    {TRIBUTO[a.tributo] ?? a.tributo} {a.aliquota}%
                  </strong>{" "}
                  em {a.ambiente === "homologacao" ? "homologação" : "produção"}, de {dataBr(a.vigencia_inicio)}
                  {a.vigencia_fim ? ` até ${dataBr(a.vigencia_fim)}` : " em diante"}
                  <span className="block text-xs text-muted-foreground">
                    Fonte: {a.fonte_identificador} v{a.fonte_versao}, {a.fonte_dispositivo}
                  </span>
                </span>
                {botoes(`/api/aprovacoes/aliquota/${a.id}`, `Alíquota ${a.id}`)}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-label="Soluções conhecidas ativas" className="flex flex-col gap-2">
        <h2 className="font-semibold">Soluções conhecidas em uso pelo Suporte</h2>
        {solucoes.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhuma ainda.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {solucoes.map((s) => (
              <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-sm">
                <span>
                  <Link href={`/especificacoes?id=${s.especificacao_id}`} className="font-medium hover:underline">
                    {s.titulo}
                  </Link>
                  <span className="block text-xs text-muted-foreground">
                    Aprovada por {s.analista} em {dataBr(s.aprovado_em)}
                    {s.codigos.length ? ` · ${s.codigos.join(", ")}` : ""}
                  </span>
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={semNome || nota.trim().length < 3 || ocupado}
                  aria-label={`Revogar ${s.titulo}`}
                  onClick={() => void decidir(`/api/aprovacoes/solucao/${s.id}/revogar`, { motivo: nota.trim() }, "Solução revogada.")}
                >
                  Revogar
                </Button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
