"use client";

import { LoaderCircle, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { dataBr } from "@/lib/formatos";

export type LinhaLog = {
  id: number;
  iniciado_em: string;
  finalizado_em: string | null;
  origem: "agendada" | "manual";
  fonte: string;
  status: "em_andamento" | "sucesso" | "sem_novidade" | "falha";
  mensagem: string | null;
  documentos_novos: string | null;
  saida: string | null;
};

export type Ingestao = {
  agenda: { hora_brasilia: number; proxima: string };
  pedido: { id: number; status: string; pedido_em: string } | null;
  /** Algum passo do coletor rodando agora (agendado ou manual). */
  coleta_em_andamento?: boolean;
  curadoria_pendente: { passo: string; desde: string; itens: string[] }[];
  /** Itens resolvidos sozinhos: duas leituras do Claude + conferência no texto oficial (ADR 0026). */
  curadoria_automatica?: ItemCuradoria[];
  log: LinhaLog[];
};

export type ItemCuradoria = {
  id: number;
  tipo: "nt" | "aviso";
  chave: string;
  criada_em: string;
  veredito: "aceita" | "incerta" | "fora_do_escopo";
  motivo: string | null;
  aplicado: {
    crts?: number[];
    incerta?: boolean;
    efeitos?: { nt: string; versao: string; efeito: string; de: string | null; para: string | null }[];
  };
  desfeita_em: string | null;
};

const VEREDITO: Record<ItemCuradoria["veredito"], { rotulo: string; variante: "secondary" | "outline" | "destructive" }> = {
  aceita: { rotulo: "aceita", variante: "secondary" },
  incerta: { rotulo: "incerta (atenção)", variante: "outline" },
  fora_do_escopo: { rotulo: "fora do escopo", variante: "outline" },
};

/** O que a curadoria automática aplicou, numa linha. */
export function resumoCuradoria(c: ItemCuradoria): string {
  if (c.tipo === "nt") {
    if (c.veredito === "fora_do_escopo") return `NT ${c.chave}: não trata da reforma na NF-e/NFC-e; não ingerida`;
    const crts = c.aplicado.crts?.length === 4 ? "todos os CRTs" : `CRT ${c.aplicado.crts?.join(", ")}`;
    return `NT ${c.chave}: ingerida para ${crts}${c.aplicado.incerta ? ", regras em atenção" : ""}`;
  }
  const efeitos = c.aplicado.efeitos ?? [];
  if (efeitos.length === 0) return `Aviso ${c.chave}: sem efeito em NTs da NF-e/NFC-e`;
  const partes = efeitos.map((e) =>
    e.efeito === "adia" ? `${e.nt} v${e.versao} adiada para ${e.para}` : `${e.nt} v${e.versao} em atenção`,
  );
  return `Aviso ${c.chave}: ${partes.join("; ")}`;
}

const STATUS: Record<LinhaLog["status"], { rotulo: string; variante: "secondary" | "outline" | "destructive" }> = {
  sucesso: { rotulo: "novidade ingerida", variante: "secondary" },
  sem_novidade: { rotulo: "sem novidade", variante: "outline" },
  falha: { rotulo: "falha", variante: "destructive" },
  em_andamento: { rotulo: "em andamento", variante: "outline" },
};

const PASSOS: Record<string, string> = {
  leis: "Leis (Planalto)",
  nts: "NTs (Portal NF-e)",
  tabelas: "Tabelas (IT 2025.002)",
  avisos: "Avisos (Portal DF-e)",
  embeddings: "Embeddings",
};

/** Por padrão, só os passos do coletor; sem nenhum (base antiga), mostra tudo. */
export function linhasVisiveis(log: LinhaLog[], todas: boolean): LinhaLog[] {
  const doColetor = log.filter((l) => l.fonte.startsWith("coletor:"));
  return todas || doColetor.length === 0 ? log : doColetor;
}

/** Data e hora em Brasília (o banco guarda em UTC: a data também tem de sair do fuso certo). */
export function hora(iso: string | null): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Sao_Paulo",
  })
    .format(new Date(iso))
    .replace(", ", " ");
}

function nomeDaFonte(f: string): string {
  return f.startsWith("coletor:") ? `Coleta · ${PASSOS[f.slice(8)] ?? f.slice(8)}` : f;
}

/** Log de ingestão, agenda, curadoria pendente e pedido de coleta manual (RF5). */
export function PainelIngestao() {
  const [dados, setDados] = useState<Ingestao | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [pedindo, setPedindo] = useState(false);
  const [aberta, setAberta] = useState<number | null>(null);
  const [todasAsFontes, setTodasAsFontes] = useState(false);

  const carregar = useCallback(async () => {
    try {
      const r = await fetch("/api/admin/ingestao");
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      setDados((await r.json()) as Ingestao);
      setErro(null);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "falha de rede");
    }
  }, []);

  useEffect(() => {
    // carga inicial e atualização a cada 10 s (o pedido muda de estado no coletor)
    const inicial = setTimeout(() => void carregar(), 0);
    const ciclo = setInterval(() => void carregar(), 10_000);
    return () => {
      clearTimeout(inicial);
      clearInterval(ciclo);
    };
  }, [carregar]);

  const pedidoAberto = !!dados?.pedido && ["pendente", "em_andamento"].includes(dados.pedido.status);
  const rodando = !!dados?.coleta_em_andamento;
  const emAberto = pedidoAberto || rodando;
  // pedido pendente com coleta rodando: a coleta atual o atende (o coletor não roda um segundo ciclo)
  const situacao = rodando
    ? dados?.pedido?.status === "pendente"
      ? "Coleta em andamento; seu pedido será atendido por ela…"
      : "Coleta em andamento…"
    : dados?.pedido?.status === "pendente"
      ? "Coleta pedida, aguardando o coletor…"
      : "Coleta em andamento…";

  const [desfazendo, setDesfazendo] = useState<number | null>(null);

  async function desfazer(c: ItemCuradoria) {
    if (!window.confirm(`Desfazer "${resumoCuradoria(c)}"? O item volta para a curadoria manual.`)) return;
    setDesfazendo(c.id);
    setErro(null);
    try {
      const r = await fetch(`/api/admin/curadoria/${c.id}/desfazer`, { method: "POST" });
      if (!r.ok) {
        const corpo = (await r.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(corpo?.detail ?? `HTTP ${r.status}`);
      }
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "falha de rede");
    } finally {
      setDesfazendo(null);
    }
  }

  async function pedir() {
    setPedindo(true);
    setErro(null);
    try {
      const r = await fetch("/api/admin/coleta", { method: "POST" });
      if (!r.ok) {
        const c = (await r.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(c?.detail ?? `HTTP ${r.status}`);
      }
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "falha de rede");
    } finally {
      setPedindo(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-5 px-4 py-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Ingestão das fontes</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          O coletor consulta as fontes oficiais todo dia e cria versão nova só quando o conteúdo muda (hash). Nada é
          sobrescrito.
        </p>
      </div>

      <section aria-label="Agenda e coleta manual" className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4">
        <p className="text-sm">
          Próxima coleta agendada: <strong>{dados ? dataBr(dados.agenda.proxima) : "—"}</strong>
          {dados && ` às ${String(dados.agenda.hora_brasilia).padStart(2, "0")}:00 (Brasília)`}
        </p>
        <div className="flex items-center gap-3">
          {emAberto && (
            <span role="status" className="flex items-center gap-1 text-sm text-muted-foreground">
              <LoaderCircle className="size-4 animate-spin" aria-hidden />
              {situacao}
            </span>
          )}
          <Button onClick={() => void pedir()} disabled={pedindo || !!emAberto}>
            <RefreshCw aria-hidden /> Atualizar agora
          </Button>
        </div>
      </section>

      {erro && (
        <p role="alert" className="text-sm text-destructive">
          {erro}
        </p>
      )}

      {dados && dados.curadoria_pendente.length > 0 && (
        <section aria-label="Curadoria pendente" className="rounded-lg border border-amber-500/50 p-4">
          <h2 className="mb-2 font-medium">Curadoria pendente</h2>
          <p className="mb-2 text-xs text-muted-foreground">
            Itens que a coleta encontrou e que precisam de uma decisão antes de entrar (efeito de aviso na vigência,
            NT nova sem configuração).
          </p>
          <ul className="list-disc pl-5 text-sm">
            {dados.curadoria_pendente.flatMap((c) =>
              c.itens.map((i) => (
                <li key={`${c.passo}-${i}`}>
                  <span className="text-muted-foreground">{PASSOS[c.passo] ?? c.passo}:</span> {i}
                </li>
              )),
            )}
          </ul>
        </section>
      )}

      {dados?.curadoria_automatica && dados.curadoria_automatica.length > 0 && (
        <section aria-label="Resolvido automaticamente" className="rounded-lg border p-4">
          <h2 className="mb-1 font-medium">Resolvido automaticamente</h2>
          <p className="mb-2 text-xs text-muted-foreground">
            NTs e avisos novos lidos duas vezes pelo Claude, de forma independente. Aceito quando as duas leituras
            concordam e cada data e versão está no texto oficial; senão, as regras afetadas ficam em atenção.
          </p>
          <ul className="flex flex-col gap-2 text-sm">
            {dados.curadoria_automatica.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-2">
                <Badge variant={VEREDITO[c.veredito].variante}>{VEREDITO[c.veredito].rotulo}</Badge>
                <span className={c.desfeita_em ? "text-muted-foreground line-through" : ""}>{resumoCuradoria(c)}</span>
                <span className="text-xs text-muted-foreground">{hora(c.criada_em)}</span>
                {c.motivo && <span className="w-full pl-1 text-xs text-muted-foreground">{c.motivo}</span>}
                {c.desfeita_em ? (
                  <span className="text-xs text-muted-foreground">desfeito em {hora(c.desfeita_em)}</span>
                ) : (
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={desfazendo === c.id}
                    onClick={() => void desfazer(c)}
                  >
                    Desfazer
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-label="Log de ingestão">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-medium">Log</h2>
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            <input type="checkbox" checked={todasAsFontes} onChange={(e) => setTodasAsFontes(e.target.checked)} />
            Incluir o log de cada fonte
          </label>
        </div>
        {!dados ? (
          <p role="status" className="text-sm text-muted-foreground">Carregando…</p>
        ) : (
          <div className="relative overflow-x-auto rounded-lg border">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="text-left text-xs text-muted-foreground">
                  <th scope="col" className="border-b p-2 font-medium">Início</th>
                  <th scope="col" className="border-b p-2 font-medium">Origem</th>
                  <th scope="col" className="border-b p-2 font-medium">Fonte</th>
                  <th scope="col" className="border-b p-2 font-medium">Resultado</th>
                  <th scope="col" className="border-b p-2 font-medium">Detalhe</th>
                </tr>
              </thead>
              <tbody>
                {linhasVisiveis(dados.log, todasAsFontes).map((l) => (
                  <tr key={l.id} className="align-top">
                    <td className="border-b p-2 whitespace-nowrap">{hora(l.iniciado_em)}</td>
                    <td className="border-b p-2">{l.origem}</td>
                    <td className="border-b p-2">{nomeDaFonte(l.fonte)}</td>
                    <td className="border-b p-2">
                      <Badge variant={STATUS[l.status].variante}>{STATUS[l.status].rotulo}</Badge>
                      {l.documentos_novos && l.documentos_novos !== "0" && (
                        <span className="ml-1 text-xs text-muted-foreground">{l.documentos_novos} novos</span>
                      )}
                    </td>
                    <td className="border-b p-2 text-xs">
                      {l.mensagem && (
                        <span className={l.status === "falha" ? "block text-destructive" : "block text-muted-foreground"}>
                          {l.mensagem}
                        </span>
                      )}
                      {l.saida && (
                        <>
                          <button
                            type="button"
                            className="text-primary underline-offset-4 hover:underline"
                            aria-expanded={aberta === l.id}
                            onClick={() => setAberta(aberta === l.id ? null : l.id)}
                          >
                            {aberta === l.id ? "ocultar saída" : "ver saída"}
                          </button>
                          {aberta === l.id && (
                            <pre className="mt-1 max-h-48 overflow-auto rounded bg-muted p-2 whitespace-pre-wrap">{l.saida}</pre>
                          )}
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
