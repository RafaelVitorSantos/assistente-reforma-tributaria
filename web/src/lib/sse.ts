/** Leitor incremental de Server-Sent Events (o corpo chega em pedaços arbitrários). */

export type EventoSse = { evento: string; dados: unknown };

export function criarLeitorSse(): (pedaco: string) => EventoSse[] {
  let buffer = "";
  return (pedaco: string) => {
    buffer += pedaco.replace(/\r\n/g, "\n");
    const eventos: EventoSse[] = [];
    let fim = buffer.indexOf("\n\n");
    while (fim !== -1) {
      const bloco = buffer.slice(0, fim);
      buffer = buffer.slice(fim + 2);
      const evento = interpretarBloco(bloco);
      if (evento) eventos.push(evento);
      fim = buffer.indexOf("\n\n");
    }
    return eventos;
  };
}

function interpretarBloco(bloco: string): EventoSse | null {
  let evento = "message";
  const dados: string[] = [];
  for (const linha of bloco.split("\n")) {
    if (!linha || linha.startsWith(":")) continue; // comentário (`: ping`)
    const i = linha.indexOf(":");
    const campo = i === -1 ? linha : linha.slice(0, i);
    const valor = i === -1 ? "" : linha.slice(i + 1).replace(/^ /, "");
    if (campo === "event") evento = valor;
    else if (campo === "data") dados.push(valor);
  }
  if (!dados.length) return null;
  const bruto = dados.join("\n");
  try {
    return { evento, dados: JSON.parse(bruto) };
  } catch {
    return { evento, dados: bruto };
  }
}
