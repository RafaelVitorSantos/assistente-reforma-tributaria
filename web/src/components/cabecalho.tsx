"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { ThemeToggle } from "@/components/theme-toggle";

/** Cabeçalho das páginas de apoio. O chat (/) tem navegação própria na barra lateral. */
export function Cabecalho() {
  if (usePathname() === "/") return null;
  return (
    <header className="flex items-center justify-between border-b px-4 py-3">
      <nav aria-label="Principal" className="flex items-center gap-4 text-sm">
        <Link href="/" className="font-semibold">
          Assistente Fiscal
        </Link>
        <Link href="/" className="text-muted-foreground hover:text-foreground">
          Chat
        </Link>
        <Link href="/xml" className="text-muted-foreground hover:text-foreground">
          Análise de XML
        </Link>
        <Link href="/chamados" className="text-muted-foreground hover:text-foreground">
          Chamados
        </Link>
        <Link href="/especificacoes" className="text-muted-foreground hover:text-foreground">
          Especificações
        </Link>
        <Link href="/aprovacoes" className="text-muted-foreground hover:text-foreground">
          Aprovações
        </Link>
        <Link href="/fontes" className="text-muted-foreground hover:text-foreground">
          Fontes
        </Link>
        <Link href="/admin/ingestao" className="text-muted-foreground hover:text-foreground">
          Ingestão
        </Link>
      </nav>
      <ThemeToggle />
    </header>
  );
}
