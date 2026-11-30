import { Suspense } from "react";

import { Chat } from "@/components/chat/chat";

export default function Home() {
  return (
    <Suspense
      fallback={
        <p role="status" className="mx-auto max-w-3xl px-4 py-10 text-sm text-muted-foreground">
          Carregando o chat…
        </p>
      }
    >
      <Chat />
    </Suspense>
  );
}
