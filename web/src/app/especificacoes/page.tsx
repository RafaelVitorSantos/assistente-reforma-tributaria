import { Suspense } from "react";

import { Especificacoes } from "@/components/desenvolvimento/especificacoes";

export const metadata = { title: "Especificações — ChatRT" };

export default function PaginaEspecificacoes() {
  return (
    <Suspense
      fallback={
        <p role="status" className="mx-auto max-w-5xl px-4 py-10 text-sm text-muted-foreground">
          Carregando…
        </p>
      }
    >
      <Especificacoes />
    </Suspense>
  );
}
