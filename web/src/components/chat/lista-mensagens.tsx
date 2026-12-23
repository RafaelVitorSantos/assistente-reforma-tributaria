"use client";

import { useEffect, useRef } from "react";

import type { MensagemUI } from "@/components/chat/chat";
import type { Modo } from "@/lib/chat";
import { Mensagem } from "@/components/chat/mensagem";
import type { RefCitacao } from "@/lib/citacoes";

type Props = {
  mensagens: MensagemUI[];
  modo: Modo;
  gerando: boolean;
  aoAbrirFonte: (ref: RefCitacao & { data: string }) => void;
  aoRegenerar: () => void;
};

/** Coluna central (máx. ~768px) que rola sozinha; o campo de mensagem fica fora dela, no rodapé. */
export function ListaMensagens({ mensagens, modo, gerando, aoAbrirFonte, aoRegenerar }: Props) {
  const fim = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    fim.current?.scrollIntoView?.({ block: "end" });
  }, [mensagens]);
  const ultima = mensagens.length - 1;
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6" aria-live="polite" aria-busy={gerando}>
        {mensagens.map((m, i) => (
          <Mensagem
            key={m.chave}
            mensagem={m}
            modo={modo}
            ultimaResposta={i === ultima}
            podeRegenerar={!gerando && i > 0}
            aoAbrirFonte={aoAbrirFonte}
            aoRegenerar={aoRegenerar}
          />
        ))}
        <div ref={fim} />
      </div>
    </div>
  );
}
