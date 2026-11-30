/** Marcadores `[[fonte:ID]]` -> links internos que o Markdown renderiza como chips clicáveis. */

const MARCADOR = /\[\[fonte:(\d+)\]\]/g;
export const PREFIXO_FONTE = "#fonte-";

/** O backend só libera marcadores completos e já validados (ADR 0017). */
export function marcarCitacoes(texto: string): string {
  return texto.replace(MARCADOR, (_m, id: string) => `[${id}](${PREFIXO_FONTE}${id})`);
}

export function idDaCitacao(href: string | undefined): number | null {
  if (!href?.startsWith(PREFIXO_FONTE)) return null;
  const id = Number(href.slice(PREFIXO_FONTE.length));
  return Number.isInteger(id) && id > 0 ? id : null;
}

/** IDs citados, na ordem da primeira aparição (o número do chip). */
export function ordemDasCitacoes(texto: string): number[] {
  const ids: number[] = [];
  for (const m of texto.matchAll(MARCADOR)) {
    const id = Number(m[1]);
    if (!ids.includes(id)) ids.push(id);
  }
  return ids;
}

/** Rótulo curto do chip: último nível do caminho + norma ("art. 346 · LC 214/2025"). */
export function rotuloCitacao(meta: { norma: string; caminho: string } | undefined): string | null {
  if (!meta) return null;
  const partes = meta.caminho.split(">").map((p) => p.trim()).filter(Boolean);
  let ultimo = partes.at(-1) ?? meta.caminho;
  if (ultimo.startsWith(meta.norma)) ultimo = ultimo.slice(meta.norma.length).trim();
  if (ultimo.length > 28) ultimo = `${ultimo.slice(0, 27)}…`;
  return ultimo ? `${ultimo} · ${meta.norma}` : meta.norma;
}
