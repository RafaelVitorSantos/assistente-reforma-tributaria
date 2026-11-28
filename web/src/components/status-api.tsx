import { connection } from "next/server";

import { Badge } from "@/components/ui/badge";
import { buscarStatusApi } from "@/lib/api";

export async function StatusApi() {
  await connection(); // status é por requisição, nunca pré-renderizado
  const status = await buscarStatusApi();

  return (
    <section aria-labelledby="status-titulo" className="rounded-lg border p-4">
      <h2 id="status-titulo" className="mb-2 text-sm font-medium">
        Status da API{" "}
        <Badge variant={status.ok ? "secondary" : "destructive"}>
          {status.ok ? "pronta" : "indisponível"}
        </Badge>
      </h2>
      {!status.ok && <p className="text-sm text-muted-foreground">Motivo: {status.motivo}</p>}
      {status.checks && (
        <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
          {Object.entries(status.checks).map(([nome, valor]) => (
            <div key={nome} className="contents">
              <dt className="text-muted-foreground">{nome}</dt>
              <dd className="font-mono">{valor}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
