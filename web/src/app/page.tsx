import { Suspense } from "react";

import { StatusApi } from "@/components/status-api";

export default function Home() {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Assistente Fiscal &amp; Reforma Tributária
        </h1>
        <p className="mt-2 text-muted-foreground">
          Fundação (Fase 0). O chat com respostas fundamentadas chega na Fase 2.
        </p>
      </div>
      <Suspense
        fallback={
          <p role="status" className="text-sm text-muted-foreground">
            Verificando a API…
          </p>
        }
      >
        <StatusApi />
      </Suspense>
    </div>
  );
}
