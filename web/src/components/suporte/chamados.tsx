"use client";

import { CircleAlert, CircleCheck, ClipboardList, ExternalLink, FileCheck2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { FonteResposta } from "@/lib/chat";
import { enviarJson, mensagemDeErro as msg, pedir } from "@/lib/pedir";

export type StatusChamado = "rascunho" | "aberto" | "em_especificacao" | "resolvido" | "descartado";

export type ChamadoResumo = {
  id: string;
  numero: number;
  status: StatusChamado;
  titulo: string;
  provavel_bug: boolean;
  criado_em: string;
};

export type Chamado = ChamadoResumo & {
  conversa_id: string | null;
  mensagem_id: number | null;
  resumo: string | null;
  causa: string | null;
  evidencia: string | null;
  correcao: string | null;
  fonte_texto: string | null;
  mensagem_cliente: string | null;
  impacto_sistema: string;
  fontes: FonteResposta[];
};

export const ROTULO_STATUS: Record<StatusChamado, string> = {
  rascunho: "Rascunho",
  aberto: "Aberto",
  em_especificacao: "Em especificação",
  resolvido: "Resolvido",
  descartado: "Descartado",
};

/** Mesmas transições do backend (app/suporte/chamados.py). */
export const TRANSICOES: Record<StatusChamado, StatusChamado[]> = {
  rascunho: ["aberto", "descartado"],
  aberto: ["em_especificacao", "resolvido", "descartado"],
  em_especificacao: ["aberto", "resolvido"],
  resolvido: [],
  descartado: ["rascunho"],
};

const CAMPOS: { chave: keyof Chamado; rotulo: string }[] = [
  { chave: "resumo", rotulo: "Resumo" },
  { chave: "causa", rotulo: "Causa" },
  { chave: "evidencia", rotulo: "Evidência" },
  { chave: "correcao", rotulo: "Correção" },
  { chave: "mensagem_cliente", rotulo: "Mensagem para o cliente" },
];

function Detalhe({ id, aoMudar }: { id: string; aoMudar: () => void }) {
  const router = useRouter();
  const [c, setC] = useState<Chamado | null>(null);
  const [rascunho, setRascunho] = useState<Partial<Chamado>>({});
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro"; texto: string } | null>(null);
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    let vivo = true;
    pedir<Chamado>(`/api/chamados/${id}`)
      .then((x) => {
        if (vivo) {
          setC(x);
          setRascunho({});
        }
      })
      .catch((e: unknown) => vivo && setAviso({ tipo: "erro", texto: msg(e) }));
    return () => {
      vivo = false;
    };
  }, [id]);

  const salvar = async (extra: Partial<Chamado> = {}) => {
    setSalvando(true);
    setAviso(null);
    try {
      const novo = await pedir<Chamado>(`/api/chamados/${id}`, enviarJson("PATCH", { ...rascunho, ...extra }));
      setC(novo);
      setRascunho({});
      setAviso({ tipo: "ok", texto: "Chamado salvo." });
      aoMudar();
    } catch (e) {
      setAviso({ tipo: "erro", texto: msg(e) });
    } finally {
      setSalvando(false);
    }
  };

  const especificar = async () => {
    setSalvando(true);
    setAviso(null);
    try {
      const r = await pedir<{ conversa_id: string }>(`/api/chamados/${id}/especificar`, enviarJson("POST", {}));
      router.push(`/?c=${r.conversa_id}`);
    } catch (e) {
      setAviso({ tipo: "erro", texto: msg(e) });
      setSalvando(false);
    }
  };

  if (!c) {
    return aviso ? (
      <p role="alert" className="text-sm text-destructive">
        {aviso.texto}
      </p>
    ) : (
      <p role="status" className="text-sm text-muted-foreground">
        Carregando o chamado…
      </p>
    );
  }
  const valor = (k: keyof Chamado) => (k in rascunho ? rascunho[k] : c[k]) as string | null;
  const alterado = Object.keys(rascunho).length > 0;

  return (
    <section aria-label={`Chamado ${c.numero}`} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">Chamado #{c.numero}</h2>
        <Badge variant="outline">{ROTULO_STATUS[c.status]}</Badge>
        {c.provavel_bug && <Badge>Provável bug</Badge>}
        {c.conversa_id && (
          <Link href={`/?c=${c.conversa_id}`} className="ml-auto text-sm text-muted-foreground hover:underline">
            Abrir o atendimento
          </Link>
        )}
      </div>
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Título</span>
        <input
          className="rounded-md border bg-background px-3 py-2"
          value={valor("titulo") ?? ""}
          maxLength={200}
          onChange={(e) => setRascunho((r) => ({ ...r, titulo: e.target.value }))}
        />
      </label>
      {CAMPOS.map(({ chave, rotulo }) => (
        <label key={chave} className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{rotulo}</span>
          <textarea
            className="min-h-20 rounded-md border bg-background px-3 py-2 font-mono text-[13px]"
            value={valor(chave) ?? ""}
            onChange={(e) => setRascunho((r) => ({ ...r, [chave]: e.target.value }))}
          />
        </label>
      ))}
      <div className="text-sm">
        <p className="font-medium">Impacto no sistema</p>
        <p className="text-muted-foreground">{c.impacto_sistema}</p>
      </div>
      <div className="text-sm">
        <p className="font-medium">Fontes citadas na resposta</p>
        {c.fontes.length === 0 ? (
          <p className="text-muted-foreground">Nenhuma citação válida na resposta de origem.</p>
        ) : (
          <ul className="mt-1 flex flex-col gap-0.5 text-muted-foreground">
            {c.fontes.map((f) => (
              <li key={`${f.tipo}:${f.id}`}>
                <a href={f.url_oficial} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 hover:underline">
                  {f.norma}
                  {f.tipo_documento === "nt" || f.tipo_documento === "tabela" ? ` v${f.versao}` : ""} — {f.secao}
                  <ExternalLink className="size-3" aria-hidden />
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" onClick={() => void salvar()} disabled={!alterado || salvando}>
          {salvando ? "Salvando…" : "Salvar"}
        </Button>
        {(c.status === "aberto" || c.status === "em_especificacao") && (
          <Button type="button" variant="outline" disabled={salvando} onClick={() => void especificar()}>
            <FileCheck2 className="size-4" aria-hidden /> Especificar no Desenvolvimento
          </Button>
        )}
        {TRANSICOES[c.status].map((s) => (
          <Button key={s} type="button" variant="outline" disabled={salvando} onClick={() => void salvar({ status: s })}>
            Marcar como {ROTULO_STATUS[s].toLowerCase()}
          </Button>
        ))}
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
    </section>
  );
}

export function Chamados() {
  const router = useRouter();
  const params = useSearchParams();
  const selecionado = params.get("id");
  const [lista, setLista] = useState<ChamadoResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    pedir<ChamadoResumo[]>("/api/chamados")
      .then((x) => {
        setLista(x);
        setErro(null);
      })
      .catch((e: unknown) => setErro(msg(e)));
  }, []);
  useEffect(carregar, [carregar]);

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-4 py-6 md:flex-row">
      <aside className="md:w-80 md:shrink-0" aria-label="Chamados">
        <h1 className="mb-3 flex items-center gap-2 text-xl font-semibold">
          <ClipboardList className="size-5" aria-hidden /> Chamados
        </h1>
        {erro && (
          <p role="alert" className="text-sm text-destructive">
            Não foi possível carregar: {erro}
          </p>
        )}
        {lista?.length === 0 && (
          <p className="text-sm text-muted-foreground">
            Nenhum chamado ainda. No chat, modo Suporte, use &quot;Criar rascunho de chamado&quot; numa resposta.
          </p>
        )}
        <ul className="flex flex-col gap-1">
          {lista?.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => router.replace(`/chamados?id=${c.id}`, { scroll: false })}
                aria-current={c.id === selecionado ? "true" : undefined}
                className={`w-full rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-accent ${
                  c.id === selecionado ? "bg-accent" : ""
                }`}
              >
                <span className="block truncate font-medium">
                  #{c.numero} {c.titulo}
                </span>
                <span className="text-xs text-muted-foreground">
                  {ROTULO_STATUS[c.status]}
                  {c.provavel_bug ? " · provável bug" : ""}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </aside>
      <div className="min-w-0 flex-1">
        {selecionado ? (
          <Detalhe key={selecionado} id={selecionado} aoMudar={carregar} />
        ) : (
          <p className="text-sm text-muted-foreground">Escolha um chamado na lista.</p>
        )}
      </div>
    </div>
  );
}
