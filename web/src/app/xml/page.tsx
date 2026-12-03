import { Suspense } from "react";

import { AnaliseXml } from "@/components/xml/analise-xml";

export const metadata = { title: "Análise de XML — ChatRT" };

export default function PaginaXml() {
  return (
    <Suspense
      fallback={
        <p role="status" className="mx-auto max-w-5xl px-4 py-10 text-sm text-muted-foreground">
          Carregando…
        </p>
      }
    >
      <AnaliseXml />
    </Suspense>
  );
}
