"use client";

import { Check, MessageSquare, Pencil, Plus, Trash2, X } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";

export const EVENTO_ATUALIZAR_CONVERSAS = "conversas:atualizar";

type ConversaResumo = { id: string; titulo: string; atualizado_em: string; mensagens: number };

/** Avisa a lista de que uma conversa foi criada ou recebeu uma resposta. */
export function avisarConversasAtualizadas() {
  window.dispatchEvent(new Event(EVENTO_ATUALIZAR_CONVERSAS));
}

function quando(iso: string, agora = new Date()): string {
  const d = new Date(iso);
  const mesmoDia = d.toDateString() === agora.toDateString();
  if (mesmoDia) return d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  const ontem = new Date(agora);
  ontem.setDate(agora.getDate() - 1);
  if (d.toDateString() === ontem.toDateString()) return "ontem";
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
}

export function ListaConversas() {
  const router = useRouter();
  const params = useSearchParams();
  const ativa = params.get("c");
  const [conversas, setConversas] = useState<ConversaResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [editando, setEditando] = useState<string | null>(null);
  const [rascunho, setRascunho] = useState("");
  const [apagando, setApagando] = useState<string | null>(null);
  const [aberta, setAberta] = useState(false); // só importa em telas estreitas
  const campo = useRef<HTMLInputElement | null>(null);

  const [versao, setVersao] = useState(0); // sobe a cada aviso de que a lista mudou

  useEffect(() => {
    const atualizar = () => setVersao((v) => v + 1);
    window.addEventListener(EVENTO_ATUALIZAR_CONVERSAS, atualizar);
    return () => window.removeEventListener(EVENTO_ATUALIZAR_CONVERSAS, atualizar);
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    fetch("/api/conversas", { cache: "no-store", signal: ctrl.signal })
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        setConversas((await r.json()) as ConversaResumo[]);
        setErro(null);
      })
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setErro(e instanceof Error ? e.message : "falha ao carregar");
      });
    return () => ctrl.abort();
  }, [versao]);

  useEffect(() => {
    if (editando) campo.current?.select();
  }, [editando]);

  const salvarTitulo = async (id: string) => {
    const titulo = rascunho.trim();
    setEditando(null);
    if (!titulo) return;
    const antes = conversas;
    setConversas((cs) => cs?.map((c) => (c.id === id ? { ...c, titulo } : c)) ?? null);
    const r = await fetch(`/api/conversas/${id}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ titulo }),
    }).catch(() => null);
    if (!r?.ok) {
      setConversas(antes);
      setErro("não foi possível renomear");
    }
  };

  const apagar = async (id: string) => {
    setApagando(null);
    const r = await fetch(`/api/conversas/${id}`, { method: "DELETE" }).catch(() => null);
    if (!r || (!r.ok && r.status !== 404)) {
      setErro("não foi possível apagar");
      return;
    }
    setConversas((cs) => cs?.filter((c) => c.id !== id) ?? null);
    if (id === ativa) router.push("/");
  };

  const abrir = (id: string) => {
    setAberta(false);
    router.push(`/?c=${id}`);
  };

  return (
    <aside aria-label="Conversas" className="border-b md:w-64 md:shrink-0 md:border-r md:border-b-0">
      <div className="flex items-center justify-between gap-2 px-3 py-2">
        <Button variant="outline" size="sm" onClick={() => router.push("/")} className="flex-1 justify-start">
          <Plus aria-hidden /> Nova conversa
        </Button>
        <Button
          variant="ghost"
          size="sm"
          className="md:hidden"
          aria-expanded={aberta}
          aria-controls="lista-de-conversas"
          onClick={() => setAberta((a) => !a)}
        >
          <MessageSquare aria-hidden /> Conversas
        </Button>
      </div>

      <div id="lista-de-conversas" className={`${aberta ? "block" : "hidden"} max-h-[70vh] overflow-y-auto px-2 pb-2 md:block`}>
        {erro && (
          <p role="alert" className="px-2 py-1 text-xs text-destructive">
            {erro}
          </p>
        )}
        {conversas?.length === 0 && (
          <p className="px-2 py-3 text-xs text-muted-foreground">Nenhuma conversa ainda. Faça uma pergunta para começar.</p>
        )}
        <ul className="flex flex-col gap-0.5">
          {conversas?.map((c) => (
            <li key={c.id}>
              {editando === c.id ? (
                <form
                  className="flex items-center gap-1 px-1 py-1"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void salvarTitulo(c.id);
                  }}
                >
                  <input
                    ref={campo}
                    aria-label="Novo título da conversa"
                    value={rascunho}
                    maxLength={120}
                    onChange={(e) => setRascunho(e.target.value)}
                    onKeyDown={(e) => e.key === "Escape" && setEditando(null)}
                    className="min-w-0 flex-1 rounded-md border bg-background px-2 py-1 text-sm"
                  />
                  <Button type="submit" variant="ghost" size="icon-sm" aria-label="Salvar título">
                    <Check aria-hidden />
                  </Button>
                  <Button type="button" variant="ghost" size="icon-sm" aria-label="Cancelar" onClick={() => setEditando(null)}>
                    <X aria-hidden />
                  </Button>
                </form>
              ) : apagando === c.id ? (
                <div role="alertdialog" aria-label={`Apagar a conversa ${c.titulo}?`} className="flex flex-col gap-1 rounded-md bg-destructive/10 px-2 py-2 text-sm">
                  <span>Apagar “{c.titulo}”?</span>
                  <span className="flex gap-1">
                    <Button size="sm" variant="destructive" onClick={() => void apagar(c.id)}>
                      Apagar
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setApagando(null)}>
                      Cancelar
                    </Button>
                  </span>
                </div>
              ) : (
                <div className={`group flex items-center rounded-md hover:bg-muted ${c.id === ativa ? "bg-muted" : ""}`}>
                  <button
                    type="button"
                    onClick={() => abrir(c.id)}
                    aria-current={c.id === ativa ? "page" : undefined}
                    className="flex min-w-0 flex-1 flex-col px-2 py-1.5 text-left text-sm"
                  >
                    <span className="truncate">{c.titulo}</span>
                    <span className="text-xs text-muted-foreground">{quando(c.atualizado_em)}</span>
                  </button>
                  <span className="flex pr-1 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Renomear a conversa ${c.titulo}`}
                      onClick={() => {
                        setRascunho(c.titulo);
                        setEditando(c.id);
                      }}
                    >
                      <Pencil aria-hidden />
                    </Button>
                    <Button variant="ghost" size="icon-sm" aria-label={`Apagar a conversa ${c.titulo}`} onClick={() => setApagando(c.id)}>
                      <Trash2 aria-hidden />
                    </Button>
                  </span>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </aside>
  );
}
