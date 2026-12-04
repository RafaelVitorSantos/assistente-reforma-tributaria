/** Datas e rótulos em pt-BR. Datas ISO (AAAA-MM-DD) são tratadas como texto: sem fuso horário. */

export function dataBr(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return d && m && a ? `${d}/${m}/${a}` : iso;
}

export function vigenciaBr(inicio: string | null | undefined, fim: string | null | undefined): string {
  if (!inicio) return "—";
  return fim ? `${dataBr(inicio)} a ${dataBr(fim)} (exclusive)` : `desde ${dataBr(inicio)}`;
}

/** Hoje em Brasília (UTC−3), no formato do <input type="date">. */
export function hojeBrasilia(agora: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(agora);
}

export const SITUACAO_REGRA: Record<string, string> = {
  definida: "Definida",
  implementacao_futura: "Implementação futura",
  nao_aplicavel: "Não aplicável",
  incerta: "Incerta",
  sem_efeitos: "Sem efeitos",
};

export const SITUACAO_VERSAO: Record<string, string> = {
  vigente: "Vigente",
  futura: "Futura",
  encerrada: "Encerrada",
  substituida: "Coleta anterior",
  revogada: "Revogada",
  somente_metadados: "Só metadados",
};

export const TIPO_DOCUMENTO: Record<string, string> = {
  ec: "Emenda Constitucional",
  lc: "Lei Complementar",
  lei: "Lei",
  decreto: "Decreto",
  ato: "Ato Conjunto",
  nt: "Nota Técnica",
  tabela: "Tabela",
  ajuste_sinief: "Ajuste SINIEF",
  convenio: "Convênio",
};

export const CRT: Record<number, string> = {
  1: "1 – Simples Nacional",
  2: "2 – Simples, excesso de sublimite",
  3: "3 – Regime normal",
  4: "4 – MEI",
};
