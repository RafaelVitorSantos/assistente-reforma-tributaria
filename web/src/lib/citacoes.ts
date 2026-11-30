/**
 * Marcadores -> links internos que o Markdown renderiza como chips clicáveis.
 * `[[fonte:ID]]` cita um trecho; `[[doc:ID]]` cita os metadados de um documento (ADR 0021).
 * As chaves dos chips são "fonte:ID" e "doc:ID": IDs de trecho e de documento podem coincidir.
 */

const MARCADOR = /\[\[(fonte|doc):(\d+)\]\]/g;
const PREFIXO = { fonte: "#fonte-", doc: "#doc-" } as const;

export type TipoCitacao = keyof typeof PREFIXO;
export type RefCitacao = { tipo: TipoCitacao; id: number; chave: string };

export function chaveCitacao(tipo: TipoCitacao, id: number): string {
  return `${tipo}:${id}`;
}

/** O backend só libera marcadores completos e já validados (ADR 0017). */
export function marcarCitacoes(texto: string): string {
  return texto.replace(MARCADOR, (_m, tipo: TipoCitacao, id: string) => `[${id}](${PREFIXO[tipo]}${id})`);
}

export function refDaCitacao(href: string | undefined): RefCitacao | null {
  for (const tipo of Object.keys(PREFIXO) as TipoCitacao[]) {
    if (href?.startsWith(PREFIXO[tipo])) {
      const id = Number(href.slice(PREFIXO[tipo].length));
      return Number.isInteger(id) && id > 0 ? { tipo, id, chave: chaveCitacao(tipo, id) } : null;
    }
  }
  return null;
}

/** Chaves citadas, na ordem da primeira aparição (o número do chip). */
export function ordemDasCitacoes(texto: string): string[] {
  const chaves: string[] = [];
  for (const m of texto.matchAll(MARCADOR)) {
    const chave = chaveCitacao(m[1] as TipoCitacao, Number(m[2]));
    if (!chaves.includes(chave)) chaves.push(chave);
  }
  return chaves;
}

/** Rótulo curto do chip: último nível do caminho + norma ("art. 346 · LC 214/2025"). */
export function rotuloCitacao(
  meta: { norma: string; caminho: string; tipo_citacao?: string; versao?: string } | undefined,
): string | null {
  if (!meta) return null;
  if (meta.tipo_citacao === "documento") return `dados · ${meta.norma}`;
  const partes = meta.caminho.split(">").map((p) => p.trim()).filter(Boolean);
  let ultimo = partes.at(-1) ?? meta.caminho;
  if (ultimo.startsWith(meta.norma)) ultimo = ultimo.slice(meta.norma.length).trim();
  if (ultimo.length > 28) ultimo = `${ultimo.slice(0, 27)}…`;
  return ultimo ? `${ultimo} · ${meta.norma}` : meta.norma;
}
