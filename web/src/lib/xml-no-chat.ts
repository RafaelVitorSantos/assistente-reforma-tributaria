/** XML de NF-e/NFC-e colado ou anexado no chat: detecção e pergunta enviada depois da análise. */

/** Limite do validador (POST /xml/analisar). */
export const MAX_BYTES_XML = 5 * 1024 * 1024;

/** Texto que é um XML de NF-e ou NFC-e (com ou sem nfeProc): começa com "<" e tem o grupo infNFe. */
export function pareceNfe(texto: string): boolean {
  const t = texto.replace(/^\uFEFF/, "").trimStart();
  return t.startsWith("<") && /<(?:\w+:)?infNFe[\s>]/.test(t);
}

/** Arquivo que vale tentar analisar: extensão .xml ou tipo XML. */
export function ehArquivoXml(f: File): boolean {
  return /\.xml$/i.test(f.name) || /\bxml\b/.test(f.type);
}

type ResumoAnalise = {
  id: string;
  documento: { modelo: number; itens: number };
  contagem: { erro: number; aviso: number; info: number };
};

function plural(n: number, um: string, varios: string): string {
  return `${n} ${n === 1 ? um : varios}`;
}

/**
 * Pergunta enviada ao chat depois da análise. O modelo lê o resultado pela ferramenta analisar_xml
 * (id da análise); o XML não vai para o modelo. O id fica fora do balão (ver `textoVisivel`).
 */
export function perguntaDaAnalise(a: ResumoAnalise): string {
  const doc = a.documento.modelo === 65 ? "NFC-e" : "NF-e";
  const c = a.contagem;
  const resumo = `${plural(c.erro, "rejeição", "rejeições")}, ${plural(c.aviso, "atenção", "atenções")}, ${plural(c.info, "informação", "informações")}`;
  return (
    `📎 XML de ${doc} anexado (${plural(a.documento.itens, "item", "itens")}): ${resumo}.\n` +
    `Explique o resultado da análise de XML ${a.id}: para cada achado, o que a regra da NT exige, ` +
    `por que o documento falhou e como corrigir.`
  );
}

const ID_ANALISE = /(análise de XML) [0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g;

/** Texto do balão do usuário: sem o UUID da análise (o modelo precisa dele; a pessoa, não). */
export function textoVisivel(texto: string): string {
  return texto.replace(ID_ANALISE, "$1");
}
