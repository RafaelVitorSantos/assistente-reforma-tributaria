"use client";

import {
  BookOpen,
  Check,
  ClipboardList,
  FileCheck2,
  FileCode2,
  MoreHorizontal,
  PanelLeftClose,
  Pencil,
  RefreshCw,
  Settings,
  ShieldCheck,
  Scale,
  Search,
  SquarePen,
  Trash2,
  User,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { ThemeToggle } from "@/components/theme-toggle";

export const EVENTO_ATUALIZAR_CONVERSAS = "conversas:atualizar";
export const EVENTO_CONVERSA_RENOMEADA = "conversas:renomeada";

export type ConversaResumo = { id: string; titulo: string; atualizado_em: string; mensagens: number };

/** Avisa a lista de que uma conversa foi criada ou recebeu uma resposta. */
export function avisarConversasAtualizadas() {
  window.dispatchEvent(new Event(EVENTO_ATUALIZAR_CONVERSAS));
}

const GRUPOS = ["Hoje", "Últimos 7 dias", "Mais antigos"] as const;

/** Agrupa por dia de calendário local: Hoje, Últimos 7 dias (até 7 dias atrás) e Mais antigos. */
export function agruparConversas(
  conversas: ConversaResumo[],
  agora: Date = new Date(),
): { titulo: (typeof GRUPOS)[number]; itens: ConversaResumo[] }[] {
  const inicioHoje = new Date(agora.getFullYear(), agora.getMonth(), agora.getDate()).getTime();
  const dia = 24 * 60 * 60 * 1000;
  const baldes: Record<(typeof GRUPOS)[number], ConversaResumo[]> = {
    Hoje: [],
    "Últimos 7 dias": [],
    "Mais antigos": [],
  };
  for (const c of conversas) {
    const t = new Date(c.atualizado_em).getTime();
    if (t >= inicioHoje) baldes.Hoje.push(c);
    else if (t >= inicioHoje - 7 * dia) baldes["Últimos 7 dias"].push(c);
    else baldes["Mais antigos"].push(c);
  }
  return GRUPOS.map((titulo) => ({ titulo, itens: baldes[titulo] })).filter((g) => g.itens.length > 0);
}

type Props = {
  /** Gaveta aberta (só vale em tela estreita). */
  aberta: boolean;
  /** Recolhida no desktop. */
  recolhida: boolean;
  aoFechar: () => void;
  aoRecolher: () => void;
};

export function Sidebar({ aberta, recolhida, aoFechar, aoRecolher }: Props) {
  const router = useRouter();
  const params = useSearchParams();
  const ativa = params.get("c");
  const [conversas, setConversas] = useState<ConversaResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [versao, setVersao] = useState(0);
  const [buscando, setBuscando] = useState(false);
  const [termo, setTermo] = useState("");
  const [menuAberto, setMenuAberto] = useState<string | null>(null);
  const [editando, setEditando] = useState<string | null>(null);
  const [rascunho, setRascunho] = useState("");
  const [apagando, setApagando] = useState<string | null>(null);
  const campo = useRef<HTMLInputElement | null>(null);
  const busca = useRef<HTMLInputElement | null>(null);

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

  useEffect(() => {
    if (buscando) busca.current?.focus();
  }, [buscando]);

  // fecha o menu ⋯ com Esc ou clique fora
  useEffect(() => {
    if (!menuAberto) return;
    const fora = (e: MouseEvent) => {
      if (!(e.target as HTMLElement).closest("[data-menu-conversa]")) setMenuAberto(null);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setMenuAberto(null);
    document.addEventListener("mousedown", fora);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", fora);
      document.removeEventListener("keydown", esc);
    };
  }, [menuAberto]);

  const filtradas = useMemo(() => {
    const t = termo.trim().toLowerCase();
    return (conversas ?? []).filter((c) => !t || c.titulo.toLowerCase().includes(t));
  }, [conversas, termo]);
  const grupos = useMemo(() => agruparConversas(filtradas), [filtradas]);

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
      return;
    }
    window.dispatchEvent(new CustomEvent(EVENTO_CONVERSA_RENOMEADA, { detail: { id, titulo } }));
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
    aoFechar();
    router.push(`/?c=${id}`);
  };

  const novoChat = () => {
    aoFechar();
    router.push("/");
  };

  const atalho =
    "flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-sidebar-foreground transition-colors duration-150 hover:bg-sidebar-accent focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-marca";
  const iconeBtn =
    "inline-flex size-8 items-center justify-center rounded-lg text-muted-foreground transition-colors duration-150 hover:bg-sidebar-accent hover:text-sidebar-foreground focus-visible:outline-2 focus-visible:outline-marca";

  return (
    <>
      {aberta && (
        <button
          type="button"
          aria-label="Fechar o menu"
          onClick={aoFechar}
          className="fixed inset-0 z-30 bg-black/60 md:hidden"
        />
      )}
      <aside
        aria-label="Barra lateral"
        className={`fixed inset-y-0 left-0 z-40 flex w-[280px] max-w-[85vw] flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-transform duration-150 md:static md:z-auto md:max-w-none md:shrink-0 md:translate-x-0 ${
          aberta ? "translate-x-0" : "-translate-x-full"
        } ${recolhida ? "md:hidden" : ""}`}
      >
        <div className="flex items-center justify-between gap-2 px-3 pt-3">
          <Link href="/" onClick={aoFechar} className="flex items-center gap-2 rounded-lg px-1.5 py-1 font-semibold">
            <Scale className="size-5 text-marca" aria-hidden />
            Assistente Fiscal
          </Link>
          <div className="flex items-center">
            <button
              type="button"
              aria-label="Buscar conversas"
              aria-pressed={buscando}
              onClick={() => {
                setBuscando((b) => !b);
                setTermo("");
              }}
              className={iconeBtn}
            >
              <Search className="size-4" aria-hidden />
            </button>
            <button type="button" aria-label="Recolher a barra lateral" onClick={aoRecolher} className={`${iconeBtn} hidden md:inline-flex`}>
              <PanelLeftClose className="size-4" aria-hidden />
            </button>
            <button type="button" aria-label="Fechar o menu" onClick={aoFechar} className={`${iconeBtn} md:hidden`}>
              <X className="size-4" aria-hidden />
            </button>
          </div>
        </div>

        {buscando && (
          <div className="px-3 pt-2">
            <input
              ref={busca}
              type="search"
              aria-label="Buscar nos títulos das conversas"
              placeholder="Buscar conversas"
              value={termo}
              onChange={(e) => setTermo(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape") {
                  setBuscando(false);
                  setTermo("");
                }
              }}
              className="w-full rounded-xl border border-sidebar-border bg-background px-3 py-2 text-sm outline-none placeholder:text-muted-foreground focus-visible:border-marca"
            />
          </div>
        )}

        <div className="px-3 pt-3">
          <button
            type="button"
            onClick={novoChat}
            className="flex w-full items-center gap-2.5 rounded-xl bg-sidebar-accent px-3 py-2.5 text-sm font-medium transition-colors duration-150 hover:bg-accent focus-visible:outline-2 focus-visible:outline-marca"
          >
            <SquarePen className="size-4" aria-hidden />
            Novo chat
          </button>
        </div>

        <nav aria-label="Atalhos" className="flex flex-col gap-0.5 px-3 pt-2">
          <Link href="/xml" onClick={aoFechar} className={atalho}>
            <FileCode2 className="size-4 text-muted-foreground" aria-hidden /> Análise de XML
          </Link>
          <Link href="/chamados" onClick={aoFechar} className={atalho}>
            <ClipboardList className="size-4 text-muted-foreground" aria-hidden /> Chamados
          </Link>
          <Link href="/especificacoes" onClick={aoFechar} className={atalho}>
            <FileCheck2 className="size-4 text-muted-foreground" aria-hidden /> Especificações
          </Link>
          <Link href="/aprovacoes" onClick={aoFechar} className={atalho}>
            <ShieldCheck className="size-4 text-muted-foreground" aria-hidden /> Aprovações
          </Link>
          <Link href="/fontes" onClick={aoFechar} className={atalho}>
            <BookOpen className="size-4 text-muted-foreground" aria-hidden /> Fontes da base
          </Link>
          <Link href="/admin/ingestao" onClick={aoFechar} className={atalho}>
            <RefreshCw className="size-4 text-muted-foreground" aria-hidden /> Ingestão
          </Link>
          <Link href="/configuracoes" onClick={aoFechar} className={atalho}>
            <Settings className="size-4 text-muted-foreground" aria-hidden /> Configurações
          </Link>
        </nav>

        <div className="mt-4 min-h-0 flex-1 overflow-y-auto px-2 pb-2" aria-label="Recentes" role="region">
          {erro && (
            <p role="alert" className="px-3 py-1 text-xs text-destructive">
              {erro}
            </p>
          )}
          {conversas?.length === 0 && (
            <p className="px-3 py-2 text-xs text-muted-foreground">Nenhuma conversa ainda. Faça uma pergunta para começar.</p>
          )}
          {conversas && conversas.length > 0 && grupos.length === 0 && (
            <p className="px-3 py-2 text-xs text-muted-foreground">Nenhuma conversa com “{termo}”.</p>
          )}
          {grupos.map((g) => (
            <section key={g.titulo} aria-label={g.titulo} className="mb-3">
              <h2 className="px-3 pb-1 text-xs font-medium text-muted-foreground">{g.titulo}</h2>
              <ul className="flex flex-col gap-0.5">
                {g.itens.map((c) => (
                  <li key={c.id} className="relative">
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
                          className="min-w-0 flex-1 rounded-lg border border-sidebar-border bg-background px-2 py-1.5 text-sm outline-none focus-visible:border-marca"
                        />
                        <button type="submit" aria-label="Salvar título" className={iconeBtn}>
                          <Check className="size-4" aria-hidden />
                        </button>
                        <button type="button" aria-label="Cancelar" onClick={() => setEditando(null)} className={iconeBtn}>
                          <X className="size-4" aria-hidden />
                        </button>
                      </form>
                    ) : apagando === c.id ? (
                      <div
                        role="alertdialog"
                        aria-label={`Excluir a conversa ${c.titulo}?`}
                        className="flex flex-col gap-2 rounded-xl bg-sidebar-accent px-3 py-2 text-sm"
                      >
                        <span className="truncate">Excluir “{c.titulo}”?</span>
                        <span className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => void apagar(c.id)}
                            className="rounded-lg bg-destructive px-3 py-1 text-xs font-medium text-background focus-visible:outline-2 focus-visible:outline-marca"
                          >
                            Excluir
                          </button>
                          <button
                            type="button"
                            onClick={() => setApagando(null)}
                            className="rounded-lg px-3 py-1 text-xs hover:bg-accent focus-visible:outline-2 focus-visible:outline-marca"
                          >
                            Cancelar
                          </button>
                        </span>
                      </div>
                    ) : (
                      <div
                        className={`group flex items-center rounded-xl transition-colors duration-150 hover:bg-sidebar-accent ${
                          c.id === ativa ? "bg-sidebar-accent" : ""
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => abrir(c.id)}
                          aria-current={c.id === ativa ? "page" : undefined}
                          title={c.titulo}
                          className={`min-w-0 flex-1 truncate rounded-xl px-3 py-2 text-left text-sm focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-marca ${
                            c.id === ativa ? "font-medium text-marca" : ""
                          }`}
                        >
                          {c.titulo}
                        </button>
                        <span data-menu-conversa className="relative pr-1">
                          <button
                            type="button"
                            aria-label={`Opções da conversa ${c.titulo}`}
                            aria-haspopup="menu"
                            aria-expanded={menuAberto === c.id}
                            onClick={() => setMenuAberto((m) => (m === c.id ? null : c.id))}
                            className={`${iconeBtn} ${menuAberto === c.id ? "opacity-100" : "opacity-0 group-hover:opacity-100 focus-visible:opacity-100"} max-md:opacity-100`}
                          >
                            <MoreHorizontal className="size-4" aria-hidden />
                          </button>
                          {menuAberto === c.id && (
                            <div
                              role="menu"
                              aria-label={`Ações da conversa ${c.titulo}`}
                              className="absolute top-8 right-0 z-10 w-40 rounded-xl border border-sidebar-border bg-popover p-1 shadow-lg"
                            >
                              <button
                                type="button"
                                role="menuitem"
                                onClick={() => {
                                  setMenuAberto(null);
                                  setRascunho(c.titulo);
                                  setEditando(c.id);
                                }}
                                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm hover:bg-accent focus-visible:outline-2 focus-visible:outline-marca"
                              >
                                <Pencil className="size-4" aria-hidden /> Renomear
                              </button>
                              <button
                                type="button"
                                role="menuitem"
                                onClick={() => {
                                  setMenuAberto(null);
                                  setApagando(c.id);
                                }}
                                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-destructive hover:bg-accent focus-visible:outline-2 focus-visible:outline-marca"
                              >
                                <Trash2 className="size-4" aria-hidden /> Excluir
                              </button>
                            </div>
                          )}
                        </span>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>

        <div className="flex items-center gap-3 border-t border-sidebar-border px-3 py-3">
          <span
            aria-hidden
            className="flex size-9 shrink-0 items-center justify-center rounded-full bg-sidebar-accent text-muted-foreground"
          >
            <User className="size-4" />
          </span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate text-sm font-medium">Uso local</p>
            <p className="truncate text-xs text-muted-foreground">Sem login · dados neste servidor</p>
          </div>
          <ThemeToggle />
        </div>
      </aside>
    </>
  );
}
