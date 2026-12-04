import { Suspense } from "react";

import { Chat } from "@/components/chat/chat";
import { ListaConversas } from "@/components/chat/lista-conversas";

export default function Home() {
  return (
    <div className="flex flex-1 flex-col md:flex-row">
      <Suspense fallback={<div className="md:w-64 md:shrink-0" />}>
        <ListaConversas />
      </Suspense>
      <div className="flex min-w-0 flex-1 flex-col">
        <Suspense
          fallback={
            <p role="status" className="mx-auto max-w-3xl px-4 py-10 text-sm text-muted-foreground">
              Carregando o chat…
            </p>
          }
        >
          <Chat />
        </Suspense>
      </div>
    </div>
  );
}
