/** Diff por palavras (LCS) para comparar redações de uma regra entre versões de NT. */

export type Pedaco = { tipo: "igual" | "removido" | "inserido"; texto: string };

const LIMITE_CELULAS = 2_000_000; // acima disso, mostra os dois textos sem destaque

export function diffPalavras(antes: string, depois: string): Pedaco[] | null {
  const a = antes.split(/(\s+)/).filter(Boolean);
  const b = depois.split(/(\s+)/).filter(Boolean);
  if (a.length * b.length > LIMITE_CELULAS) return null;
  // tabela LCS de sufixos
  const n = a.length;
  const m = b.length;
  const lcs: Uint32Array[] = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const saida: Pedaco[] = [];
  const empurrar = (tipo: Pedaco["tipo"], texto: string) => {
    const ultimo = saida.at(-1);
    if (ultimo?.tipo === tipo) ultimo.texto += texto;
    else saida.push({ tipo, texto });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      empurrar("igual", a[i]);
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      empurrar("removido", a[i++]);
    } else {
      empurrar("inserido", b[j++]);
    }
  }
  while (i < n) empurrar("removido", a[i++]);
  while (j < m) empurrar("inserido", b[j++]);
  return saida;
}
