import { Suspense } from "react";

import { AppShell } from "@/components/chat/app-shell";
import { Chat } from "@/components/chat/chat";

export default function Home() {
  return (
    <Suspense
      fallback={
        <p role="status" className="px-4 py-10 text-center text-sm text-muted-foreground">
          Carregando o chat…
        </p>
      }
    >
      <AppShell>
        <Chat />
      </AppShell>
    </Suspense>
  );
}
