"use client";

import { ArrowUp, FileCode2, LoaderCircle, Plus, Square, TableProperties } from "lucide-react";
import Link from "next/link";
import { type ClipboardEvent, useEffect, useRef, useState } from "react";

import { ehArquivoXml, pareceNfe } from "@/lib/xml-no-chat";

const LINHA_PX = 24;
const MAX_LINHAS = 8;
const MAX_CARACTERES = 8000;

type Props = {
  valor: string;
  aoMudar: (v: string) => void;
  aoEnviar: () => void;
  aoParar: () => void;
  gerando: boolean;
  dataReferencia: string;
  aoMudarData: (d: string) => void;
  autoFoco?: boolean;
  /** XML de NF-e/NFC-e colado, arrastado ou escolhido: vai para o validador, não para o campo. */
  aoAnexarXml: (xml: Blob) => void;
  analisandoXml?: boolean;
  /** Aviso sob o campo (falha na análise do XML, texto colado cortado). */
  aviso?: string | null;
  aoAvisar: (aviso: string | null) => void;
};

/** Campo de mensagem em pílula: "+" (anexos), textarea que cresce até 8 linhas e envio circular. */
export function Composer({
  valor,
  aoMudar,
  aoEnviar,
  aoParar,
  gerando,
  dataReferencia,
  aoMudarData,
  autoFoco,
  aoAnexarXml,
  analisandoXml = false,
  aviso,
  aoAvisar,
}: Props) {
  const area = useRef<HTMLTextAreaElement | null>(null);
  const seletor = useRef<HTMLInputElement | null>(null);
  const [menu, setMenu] = useState(false);
  const ocupado = gerando || analisandoXml;

  const anexarArquivo = (f: File | undefined) => {
    if (!f) return;
    if (!ehArquivoXml(f)) {
      aoAvisar("Só dá para anexar XML de NF-e ou NFC-e.");
      return;
    }
    aoAnexarXml(f);
  };

  const aoColar = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const arquivo = e.clipboardData.files[0];
    if (arquivo && ehArquivoXml(arquivo)) {
      e.preventDefault();
      if (!ocupado) aoAnexarXml(arquivo);
      return;
    }
    const texto = e.clipboardData.getData("text/plain");
    if (pareceNfe(texto)) {
      // o XML não entra no campo (limite de 8.000 caracteres, CPF/CNPJ): vai direto para o validador
      e.preventDefault();
      if (!ocupado) aoAnexarXml(new Blob([texto], { type: "application/xml" }));
      return;
    }
    const el = e.currentTarget;
    const restante = MAX_CARACTERES - (valor.length - (el.selectionEnd - el.selectionStart));
    aoAvisar(
      texto.length > restante
        ? `O texto colado passou do limite de ${MAX_CARACTERES.toLocaleString("pt-BR")} caracteres e foi cortado.`
        : null,
    );
  };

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
        onDragOver={(e) => {
          if (e.dataTransfer.types.includes("Files")) e.preventDefault();
        }}
        onDrop={(e) => {
          if (!e.dataTransfer.files.length) return;
          e.preventDefault();
          if (!ocupado) anexarArquivo(e.dataTransfer.files[0]);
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
              <button
                type="button"
                role="menuitem"
                disabled={ocupado}
                onClick={() => {
                  setMenu(false);
                  seletor.current?.click();
                }}
                className="flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left text-sm hover:bg-accent focus-visible:outline-2 focus-visible:outline-marca disabled:cursor-not-allowed disabled:opacity-50"
              >
                <FileCode2 className="mt-0.5 size-4 shrink-0" aria-hidden />
                <span>
                  XML de NF-e / NFC-e
                  <span className="block text-xs text-muted-foreground">
                    Valida e explica aqui no chat. Também dá para colar ou arrastar o XML
                  </span>
                </span>
              </button>
              <Link
                href="/xml"
                role="menuitem"
                className="flex items-start gap-2.5 rounded-xl px-3 py-2 text-sm hover:bg-accent focus-visible:outline-2 focus-visible:outline-marca"
              >
                <TableProperties className="mt-0.5 size-4 shrink-0" aria-hidden />
                <span>
                  Análise de XML completa
                  <span className="block text-xs text-muted-foreground">Tabela com todos os achados e o recálculo</span>
                </span>
              </Link>
            </div>
          )}
        </span>
        <input
          ref={seletor}
          type="file"
          accept=".xml,application/xml,text/xml"
          className="hidden"
          aria-label="Escolher o XML da NF-e ou NFC-e"
          onChange={(e) => {
            anexarArquivo(e.target.files?.[0]);
            e.target.value = ""; // o mesmo arquivo pode ser escolhido de novo
          }}
        />
        <label htmlFor="pergunta" className="sr-only">
          Sua pergunta
        </label>
        <textarea
          ref={area}
          id="pergunta"
          rows={1}
          maxLength={MAX_CARACTERES}
          value={valor}
          onChange={(e) => aoMudar(e.target.value)}
          onPaste={aoColar}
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
            disabled={!valor.trim() || analisandoXml}
            aria-label="Enviar pergunta"
            className="flex size-10 shrink-0 items-center justify-center rounded-full bg-marca text-marca-foreground transition-opacity duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-marca disabled:cursor-not-allowed disabled:bg-accent disabled:text-muted-foreground"
          >
            <ArrowUp className="size-5" aria-hidden />
          </button>
        )}
      </form>
      {analisandoXml && (
        <p role="status" className="flex items-center gap-2 px-3 text-xs text-muted-foreground">
          <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> Validando o XML (leiaute, regras da NT e recálculo)…
        </p>
      )}
      {aviso && !analisandoXml && (
        <p role="alert" className="px-3 text-xs text-destructive">
          {aviso}
        </p>
      )}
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
