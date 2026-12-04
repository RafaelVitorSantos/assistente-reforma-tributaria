"use client";

import { ArrowUp, FileCode2, Plus, Square } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

const LINHA_PX = 24;
const MAX_LINHAS = 8;

type Props = {
  valor: string;
  aoMudar: (v: string) => void;
  aoEnviar: () => void;
  aoParar: () => void;
  gerando: boolean;
  dataReferencia: string;
  aoMudarData: (d: string) => void;
  autoFoco?: boolean;
};

/** Campo de mensagem em pílula: "+" (anexos), textarea que cresce até 8 linhas e envio circular. */
export function Composer({ valor, aoMudar, aoEnviar, aoParar, gerando, dataReferencia, aoMudarData, autoFoco }: Props) {
  const area = useRef<HTMLTextAreaElement | null>(null);
  const [menu, setMenu] = useState(false);

  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, LINHA_PX * MAX_LINHAS)}px`;
    el.style.overflowY = el.scrollHeight > LINHA_PX * MAX_LINHAS ? "auto" : "hidden";
  }, [valor]);

  useEffect(() => {
    if (autoFoco) area.current?.focus();
  }, [autoFoco]);

  useEffect(() => {
    if (!menu) return;
    const fora = (e: MouseEvent) => {
      if (!(e.target as HTMLElement).closest("[data-menu-anexo]")) setMenu(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    document.addEventListener("mousedown", fora);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", fora);
      document.removeEventListener("keydown", esc);
    };
  }, [menu]);

  return (
    <div className="flex w-full flex-col gap-2">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          aoEnviar();
        }}
        className="flex items-end gap-1 rounded-[28px] border bg-card px-2 py-2 shadow-sm transition-colors duration-150 focus-within:border-muted-foreground"
      >
        <span data-menu-anexo className="relative">
          <button
            type="button"
            aria-label="Anexar"
            aria-haspopup="menu"
            aria-expanded={menu}
            onClick={() => setMenu((m) => !m)}
            className="flex size-10 items-center justify-center rounded-full text-muted-foreground transition-colors duration-150 hover:bg-accent hover:text-foreground focus-visible:outline-2 focus-visible:outline-marca"
          >
            <Plus className="size-5" aria-hidden />
          </button>
          {menu && (
            <div
              role="menu"
              aria-label="Anexar"
              className="absolute bottom-12 left-0 z-10 w-64 rounded-2xl border bg-popover p-1.5 shadow-lg"
            >
              <Link
                href="/xml"
                role="menuitem"
                className="flex items-start gap-2.5 rounded-xl px-3 py-2 text-sm hover:bg-accent focus-visible:outline-2 focus-visible:outline-marca"
              >
                <FileCode2 className="mt-0.5 size-4 shrink-0" aria-hidden />
                <span>
                  XML de NF-e / NFC-e
                  <span className="block text-xs text-muted-foreground">Abre a análise e depois explica o achado no chat</span>
                </span>
              </Link>
            </div>
          )}
        </span>
        <label htmlFor="pergunta" className="sr-only">
          Sua pergunta
        </label>
        <textarea
          ref={area}
          id="pergunta"
          rows={1}
          maxLength={8000}
          value={valor}
          onChange={(e) => aoMudar(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              aoEnviar();
            }
          }}
          placeholder="Pergunte sobre IBS, CBS, IS, NF-e, NFC-e…"
          style={{ lineHeight: `${LINHA_PX}px` }}
          className="max-h-48 min-h-6 flex-1 resize-none self-center bg-transparent px-1 py-2 text-[15px] outline-none placeholder:text-muted-foreground"
        />
        {gerando ? (
          <button
            type="button"
            onClick={aoParar}
            aria-label="Parar a resposta"
            className="flex size-10 shrink-0 items-center justify-center rounded-full bg-foreground text-background transition-opacity duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-marca"
          >
            <Square className="size-4 fill-current" aria-hidden />
          </button>
        ) : (
          <button
            type="submit"
            disabled={!valor.trim()}
            aria-label="Enviar pergunta"
            className="flex size-10 shrink-0 items-center justify-center rounded-full bg-marca text-marca-foreground transition-opacity duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-marca disabled:cursor-not-allowed disabled:bg-accent disabled:text-muted-foreground"
          >
            <ArrowUp className="size-5" aria-hidden />
          </button>
        )}
      </form>
      <label className="flex flex-wrap items-center gap-2 px-3 text-xs text-muted-foreground">
        Responder conforme a legislação vigente em:
        <input
          type="date"
          required
          value={dataReferencia}
          min="2020-01-01"
          max="2040-12-31"
          onChange={(e) => e.target.value && aoMudarData(e.target.value)}
          className="rounded-lg border bg-card px-2 py-1 text-xs text-foreground focus-visible:outline-2 focus-visible:outline-marca"
        />
      </label>
    </div>
  );
}
