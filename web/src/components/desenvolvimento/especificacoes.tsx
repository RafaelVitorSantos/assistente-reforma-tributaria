"use client";

import { CircleAlert, CircleCheck, ExternalLink, FileCheck2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { FonteResposta } from "@/lib/chat";
import { enviarJson, mensagemDeErro as msg, pedir } from "@/lib/pedir";

export type StatusEspecificacao = "rascunho" | "aguardando_aprovacao" | "aprovada" | "rejeitada";

export type EspecificacaoResumo = {
  id: string;
  numero: number;
  status: StatusEspecificacao;
  titulo: string;
  chamado_id: string | null;
  criado_em: string;
};

export type Especificacao = EspecificacaoResumo & {
  conversa_id: string | null;
  mensagem_id: number | null;
  secoes: Record<string, string>;
  fontes: FonteResposta[];
  impacto_sistema: string;
  analista: string | null;
  decidido_em: string | null;
  nota_decisao: string | null;
  faltando: string[];
};

export const ROTULO_STATUS: Record<StatusEspecificacao, string> = {
  rascunho: "Rascunho",
  aguardando_aprovacao: "Aguardando aprovação",
  aprovada: "Aprovada",
  rejeitada: "Rejeitada",
};

/** Mesma ordem e títulos do backend (app/desenvolvimento/especificacoes.py). */
export const SECOES: { chave: string; rotulo: string }[] = [
  { chave: "resumo_da_mudanca", rotulo: "Resumo da mudança" },
  { chave: "campos", rotulo: "Campos" },
  { chave: "regras_de_validacao", rotulo: "Regras de validação" },
  { chave: "calculos", rotulo: "Cálculos" },
  { chave: "excecoes", rotulo: "Exceções" },
  { chave: "criterios_de_aceite", rotulo: "Critérios de aceite" },
  { chave: "casos_de_teste", rotulo: "Casos de teste" },
  { chave: "fonte", rotulo: "Fonte" },
];

function Detalhe({ id, aoMudar }: { id: string; aoMudar: () => void }) {
  const [e, setE] = useState<Especificacao | null>(null);
  const [titulo, setTitulo] = useState<string | null>(null);
  const [secoes, setSecoes] = useState<Record<string, string>>({});
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro"; texto: string } | null>(null);
  const [salvando, setSalvando] = useState(false);

  useEffect(() => {
    let vivo = true;
    pedir<Especificacao>(`/api/especificacoes/${id}`)
      .then((x) => vivo && setE(x))
      .catch((err: unknown) => vivo && setAviso({ tipo: "erro", texto: msg(err) }));
    return () => {
      vivo = false;
    };
  }, [id]);

  const enviar = async (corpo: Record<string, unknown>, ok: string) => {
    setSalvando(true);
    setAviso(null);
    try {
      const nova = await pedir<Especificacao>(`/api/especificacoes/${id}`, enviarJson("PATCH", corpo));
      setE(nova);
      setTitulo(null);
      setSecoes({});
      setAviso({ tipo: "ok", texto: ok });
      aoMudar();
    } catch (err) {
      setAviso({ tipo: "erro", texto: msg(err) });
    } finally {
      setSalvando(false);
    }
  };

  if (!e) {
    return aviso ? (
      <p role="alert" className="text-sm text-destructive">
        {aviso.texto}
      </p>
    ) : (
      <p role="status" className="text-sm text-muted-foreground">
        Carregando a especificação…
      </p>
    );
  }
  const editavel = e.status === "rascunho";
  const alterado = titulo !== null || Object.keys(secoes).length > 0;
  const salvar = () =>
    void enviar({ ...(titulo !== null ? { titulo } : {}), ...(Object.keys(secoes).length ? { secoes } : {}) }, "Especificação salva.");

  return (
    <section aria-label={`Especificação ${e.numero}`} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">Especificação #{e.numero}</h2>
        <Badge variant="outline">{ROTULO_STATUS[e.status]}</Badge>
        {e.chamado_id && (
          <Link href={`/chamados?id=${e.chamado_id}`} className="ml-auto text-sm text-muted-foreground hover:underline">
            Ver o chamado de origem
          </Link>
        )}
        {e.conversa_id && (
          <Link href={`/?c=${e.conversa_id}`} className={`${e.chamado_id ? "" : "ml-auto "}text-sm text-muted-foreground hover:underline`}>
            Abrir a conversa
          </Link>
        )}
      </div>
      {e.analista && (
        <p className="text-sm text-muted-foreground">
          {e.status === "aprovada" ? "Aprovada" : "Decidida"} por {e.analista}
          {e.decidido_em ? ` em ${new Date(e.decidido_em).toLocaleDateString("pt-BR")}` : ""}.
        </p>
      )}
      {e.nota_decisao && (
        <p className="rounded-lg border px-3 py-2 text-sm">
          <strong className="font-medium">Nota do analista:</strong> {e.nota_decisao}
        </p>
      )}
      {e.faltando.length > 0 && (
        <p role="note" className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm">
          Faltam seções para enviar à aprovação: {e.faltando.join(", ")}.
        </p>
      )}
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">Título</span>
        <input
          className="rounded-md border bg-background px-3 py-2 disabled:opacity-70"
          value={titulo ?? e.titulo}
          maxLength={200}
          disabled={!editavel}
          onChange={(ev) => setTitulo(ev.target.value)}
        />
      </label>
      {SECOES.map(({ chave, rotulo }) => (
        <label key={chave} className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{rotulo}</span>
          <textarea
            className="min-h-24 rounded-md border bg-background px-3 py-2 font-mono text-[13px] disabled:opacity-70"
            value={secoes[chave] ?? e.secoes[chave] ?? ""}
            disabled={!editavel}
            onChange={(ev) => setSecoes((s) => ({ ...s, [chave]: ev.target.value }))}
          />
        </label>
      ))}
      <div className="text-sm">
        <p className="font-medium">Impacto no sistema</p>
        <p className="text-muted-foreground">{e.impacto_sistema}</p>
      </div>
      <div className="text-sm">
        <p className="font-medium">Fontes citadas na resposta</p>
        {e.fontes.length === 0 ? (
          <p className="text-muted-foreground">Nenhuma citação válida: a especificação não pode ir para aprovação.</p>
        ) : (
          <ul className="mt-1 flex flex-col gap-0.5 text-muted-foreground">
            {e.fontes.map((f) => (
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
        {editavel && (
          <>
            <Button type="button" onClick={salvar} disabled={!alterado || salvando}>
              {salvando ? "Salvando…" : "Salvar"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={salvando || alterado}
              title={alterado ? "Salve antes de enviar" : undefined}
              onClick={() => void enviar({ status: "aguardando_aprovacao" }, "Enviada para o analista fiscal.")}
            >
              Enviar para aprovação
            </Button>
          </>
        )}
        {(e.status === "aguardando_aprovacao" || e.status === "rejeitada") && (
          <Button type="button" variant="outline" disabled={salvando} onClick={() => void enviar({ status: "rascunho" }, "Voltou a rascunho.")}>
            {e.status === "rejeitada" ? "Corrigir (voltar a rascunho)" : "Retirar da aprovação"}
          </Button>
        )}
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

export function Especificacoes() {
  const router = useRouter();
  const params = useSearchParams();
  const selecionada = params.get("id");
  const [lista, setLista] = useState<EspecificacaoResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(() => {
    pedir<EspecificacaoResumo[]>("/api/especificacoes")
      .then((x) => {
        setLista(x);
        setErro(null);
      })
      .catch((err: unknown) => setErro(msg(err)));
  }, []);
  useEffect(carregar, [carregar]);

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-4 py-6 md:flex-row">
      <aside className="md:w-80 md:shrink-0" aria-label="Especificações">
        <h1 className="mb-3 flex items-center gap-2 text-xl font-semibold">
          <FileCheck2 className="size-5" aria-hidden /> Especificações
        </h1>
        {erro && (
          <p role="alert" className="text-sm text-destructive">
            Não foi possível carregar: {erro}
          </p>
        )}
        {lista?.length === 0 && (
          <p className="text-sm text-muted-foreground">
            Nenhuma especificação ainda. No chat, modo Desenvolvimento, use &quot;Registrar especificação&quot; numa resposta.
          </p>
        )}
        <ul className="flex flex-col gap-1">
          {lista?.map((x) => (
            <li key={x.id}>
              <button
                type="button"
                onClick={() => router.replace(`/especificacoes?id=${x.id}`, { scroll: false })}
                aria-current={x.id === selecionada ? "true" : undefined}
                className={`w-full rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-accent ${
                  x.id === selecionada ? "bg-accent" : ""
                }`}
              >
                <span className="block truncate font-medium">
                  #{x.numero} {x.titulo}
                </span>
                <span className="text-xs text-muted-foreground">{ROTULO_STATUS[x.status]}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>
      <div className="min-w-0 flex-1">
        {selecionada ? (
          <Detalhe key={selecionada} id={selecionada} aoMudar={carregar} />
        ) : (
          <p className="text-sm text-muted-foreground">Escolha uma especificação na lista.</p>
        )}
      </div>
    </div>
  );
}
