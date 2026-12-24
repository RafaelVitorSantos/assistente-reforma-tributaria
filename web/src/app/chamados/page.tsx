import { Suspense } from "react";

import { Chamados } from "@/components/suporte/chamados";

export const metadata = { title: "Chamados — ChatRT" };

export default function PaginaChamados() {
  return (
    <Suspense
      fallback={
        <p role="status" className="mx-auto max-w-5xl px-4 py-10 text-sm text-muted-foreground">
          Carregando…
        </p>
      }
    >
      <Chamados />
    </Suspense>
  );
}
