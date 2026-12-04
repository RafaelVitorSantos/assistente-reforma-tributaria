import { Suspense } from "react";

import { PainelIngestao } from "@/components/admin/painel-ingestao";

export const metadata = { title: "Ingestão — ChatRT" };

export default function PaginaIngestao() {
  return (
    <Suspense
      fallback={
        <p role="status" className="mx-auto max-w-5xl px-4 py-10 text-sm text-muted-foreground">
          Carregando…
        </p>
      }
    >
      <PainelIngestao />
    </Suspense>
  );
}
