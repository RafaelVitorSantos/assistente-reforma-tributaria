/** Seções "## Título" de uma resposta (mesma regra do backend: app/chat/secoes.py). */

export function normalizarTitulo(titulo: string): string {
  return titulo
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

/** Corpo da seção cujo título normalizado é `chave` (ex.: "mensagem_para_o_cliente"), ou null. */
export function secaoDoTexto(texto: string, chave: string): string | null {
  const linhas = texto.split(/\r?\n/);
  let dentro = false;
  let emCodigo = false;
  const corpo: string[] = [];
  for (const linha of linhas) {
    if (linha.trimStart().startsWith("```")) emCodigo = !emCodigo;
    const m = emCodigo ? null : /^\s{0,3}#{2,3}\s+(.+?)\s*#*\s*$/.exec(linha);
    if (m) {
      if (dentro) break;
      dentro = normalizarTitulo(m[1]) === chave;
      continue;
    }
    if (dentro) corpo.push(linha);
  }
  const t = corpo.join("\n").trim();
  return dentro || t ? t || null : null;
}

/** Texto sem os marcadores de citação [[fonte:ID]] / [[doc:ID]]. */
export function semMarcadores(texto: string): string {
  return texto.replace(/\s*\[\[\s*(?:fonte|doc)\s*:[^[\]]*\]\]/g, "").trim();
}
