import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Link from "next/link";

import { AvisoLegal } from "@/components/aviso-legal";
import { ThemeProvider } from "@/components/theme-provider";
import { ThemeToggle } from "@/components/theme-toggle";
import "./globals.css";

const geistSans = Geist({ variable: "--font-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "ChatRT — Assistente Fiscal & Reforma Tributária",
  description:
    "Dúvidas sobre a Reforma Tributária do Consumo e documentos fiscais eletrônicos, com fonte e vigência.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="pt-BR"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col bg-background text-foreground">
        <ThemeProvider>
          <a
            href="#conteudo"
            className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
          >
            Pular para o conteúdo
          </a>
          <header className="flex items-center justify-between border-b px-4 py-3">
            <nav aria-label="Principal" className="flex items-center gap-4 text-sm">
              <Link href="/" className="font-semibold">
                ChatRT
              </Link>
              <Link href="/" className="text-muted-foreground hover:text-foreground">
                Chat
              </Link>
              <Link href="/xml" className="text-muted-foreground hover:text-foreground">
                Análise de XML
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
          <main id="conteudo" className="flex flex-1 flex-col">
            {children}
          </main>
          <AvisoLegal />
        </ThemeProvider>
      </body>
    </html>
  );
}
