"use client";

import { CircleCheck, CircleAlert, Download, ExternalLink, KeyRound, LoaderCircle, LogIn } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export type Configuracao = {
  /** Instalado pelo instalador do Windows: a tela grava no .env. Fora dele, só leitura. */
  editavel: boolean;
  modo: "assinatura" | "api" | null;
  credencial_final: string | null;
  modelo: string;
  coletor_hora: number;
  versao: string | null;
  pode_abrir_login: boolean;
  pode_atualizar: boolean;
};

type Aviso = { tipo: "ok" | "erro"; texto: string } | null;

async function postar(rota: string, corpo?: unknown): Promise<unknown> {
  const r = await fetch(`/api/admin/configuracao${rota}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const c = (await r.json().catch(() => null)) as { detail?: unknown } | null;
  if (!r.ok) throw new Error(typeof c?.detail === "string" ? c.detail : `HTTP ${r.status}`);
  return c;
}

const msg = (e: unknown) => (e instanceof Error ? e.message : "falha de rede");

function Mensagem({ aviso }: { aviso: Aviso }) {
  if (!aviso) return null;
  return aviso.tipo === "ok" ? (
    <p role="status" className="flex items-center gap-1.5 text-sm text-emerald-700 dark:text-emerald-400">
      <CircleCheck className="size-4" aria-hidden /> {aviso.texto}
    </p>
  ) : (
    <p role="alert" className="flex items-center gap-1.5 text-sm text-destructive">
      <CircleAlert className="size-4" aria-hidden /> {aviso.texto}
    </p>
  );
}

export function PainelConfiguracoes() {
  const [cfg, setCfg] = useState<Configuracao | null>(null);
  const [erroCarga, setErroCarga] = useState<string | null>(null);

  const carregar = useCallback(async (): Promise<Configuracao | null> => {
    try {
      const r = await fetch("/api/admin/configuracao", { cache: "no-store" });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const c = (await r.json()) as Configuracao;
      setCfg(c);
      setErroCarga(null);
      return c;
    } catch (e) {
      setErroCarga(msg(e));
      return null;
    }
  }, []);

  useEffect(() => {
    const t = setTimeout(() => void carregar(), 0);
    return () => clearTimeout(t);
  }, [carregar]);

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 py-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Configurações</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Acesso ao Claude, coleta automática e atualização do ChatRT.
        </p>
      </div>
      {erroCarga && !cfg && (
        <p role="alert" className="text-sm text-destructive">
          Não foi possível ler as configurações: {erroCarga}
        </p>
      )}
      {cfg && !cfg.editavel && (
        <p role="note" className="rounded-lg border border-amber-500/50 p-3 text-sm">
          Esta instalação não foi feita pelo instalador do Windows: as configurações ficam no arquivo{" "}
          <code>.env</code> e aqui aparecem só para consulta.
        </p>
      )}
      {cfg && (
        <>
          <SecaoClaude cfg={cfg} aoMudar={setCfg} />
          <SecaoColeta cfg={cfg} aoMudar={setCfg} />
          <SecaoVersao cfg={cfg} recarregar={carregar} />
        </>
      )}
    </div>
  );
}

function SecaoClaude({ cfg, aoMudar }: { cfg: Configuracao; aoMudar: (c: Configuracao) => void }) {
  const [modo, setModo] = useState<"assinatura" | "api">(cfg.modo ?? "assinatura");
  const [valor, setValor] = useState("");
  const [ocupado, setOcupado] = useState<"salvar" | "testar" | "login" | null>(null);
  const [aviso, setAviso] = useState<Aviso>(null);
  const [trocando, setTrocando] = useState(cfg.modo === null);

  async function executar(tipo: "salvar" | "testar" | "login", acao: () => Promise<string>) {
    setOcupado(tipo);
    setAviso(null);
    try {
      setAviso({ tipo: "ok", texto: await acao() });
    } catch (e) {
      setAviso({ tipo: "erro", texto: msg(e) });
    } finally {
      setOcupado(null);
    }
  }

  const salvar = () =>
    executar("salvar", async () => {
      const c = (await postar("/credencial", { modo, valor: valor.trim() })) as Configuracao;
      aoMudar(c);
      setValor("");
      setTrocando(false);
      return "Conectado. O chat e a curadoria automática já usam esta credencial.";
    });

  return (
    <section aria-labelledby="titulo-claude" className="flex flex-col gap-4 rounded-lg border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="titulo-claude" className="font-medium">
          Acesso ao Claude
        </h2>
        {cfg.modo ? (
          <Badge variant="secondary">
            {cfg.modo === "assinatura" ? "Assinatura" : "Chave da API"} · termina em {cfg.credencial_final}
          </Badge>
        ) : (
          <Badge variant="destructive">Não configurado</Badge>
        )}
      </div>
      {!cfg.modo && (
        <p className="text-sm text-muted-foreground">
          Sem esta configuração o chat não responde e a curadoria automática das NTs fica parada.
        </p>
      )}

      {cfg.modo && !trocando && (
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={ocupado !== null}
            onClick={() =>
              void executar("testar", async () => {
                await postar("/testar");
                return "O Claude respondeu. Está tudo certo.";
              })
            }
          >
            {ocupado === "testar" ? <LoaderCircle className="animate-spin" aria-hidden /> : <CircleCheck aria-hidden />}
            Testar conexão
          </Button>
          {cfg.editavel && (
            <Button variant="ghost" onClick={() => setTrocando(true)}>
              Trocar credencial
            </Button>
          )}
        </div>
      )}

      {cfg.editavel && trocando && (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void salvar();
          }}
        >
          <fieldset className="grid gap-2 sm:grid-cols-2">
            <legend className="mb-2 text-sm">Como o ChatRT acessa o Claude?</legend>
            <Opcao
              marcado={modo === "assinatura"}
              aoMarcar={() => setModo("assinatura")}
              titulo="Assinatura do Claude (Pro ou Max)"
              texto="Sem custo por pergunta. Recomendado para uso pessoal."
            />
            <Opcao
              marcado={modo === "api"}
              aoMarcar={() => setModo("api")}
              titulo="Chave da API da Anthropic"
              texto="Cobrada por uso. Usa menos memória e mostra a resposta aos poucos."
            />
          </fieldset>

          {modo === "assinatura" ? (
            <ol className="flex list-decimal flex-col gap-2 pl-5 text-sm">
              <li>
                {cfg.pode_abrir_login ? (
                  <>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={ocupado !== null}
                      onClick={() =>
                        void executar("login", async () => {
                          await postar("/abrir-login");
                          return "Abrimos uma janela do Claude. Entre na sua conta e copie o token que aparecer no fim.";
                        })
                      }
                    >
                      <LogIn aria-hidden /> Entrar na minha conta do Claude
                    </Button>
                    <span className="mt-1 block text-xs text-muted-foreground">
                      Abre o navegador para o login e uma janela que mostra o token no fim.
                    </span>
                  </>
                ) : (
                  <>
                    Rode <code>claude setup-token</code> num terminal e entre na sua conta.
                  </>
                )}
              </li>
              <li>Copie o token que aparece no fim (começa com sk-ant-oat) e cole abaixo.</li>
            </ol>
          ) : (
            <p className="text-sm">
              Crie uma chave em{" "}
              <a
                href="https://console.anthropic.com/settings/keys"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-0.5 text-primary underline underline-offset-4"
              >
                console.anthropic.com <ExternalLink className="size-3" aria-hidden />
              </a>{" "}
              e cole abaixo (começa com sk-ant-api).
            </p>
          )}

          <label className="flex flex-col gap-1 text-sm">
            {modo === "assinatura" ? "Token da assinatura" : "Chave da API"}
            <input
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={valor}
              onChange={(e) => setValor(e.target.value)}
              placeholder="sk-ant-…"
              className="h-9 rounded-lg border bg-background px-3 font-mono text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" disabled={ocupado !== null || valor.trim().length < 20}>
              {ocupado === "salvar" ? <LoaderCircle className="animate-spin" aria-hidden /> : <KeyRound aria-hidden />}
              {ocupado === "salvar" ? "Testando com o Claude…" : "Salvar e testar"}
            </Button>
            {cfg.modo && (
              <Button type="button" variant="ghost" onClick={() => setTrocando(false)}>
                Cancelar
              </Button>
            )}
            {ocupado === "salvar" && <span className="text-xs text-muted-foreground">pode levar até 1 minuto</span>}
          </div>
        </form>
      )}
      <Mensagem aviso={aviso} />
    </section>
  );
}

function Opcao(props: { marcado: boolean; aoMarcar: () => void; titulo: string; texto: string }) {
  return (
    <label
      className={`flex cursor-pointer gap-2 rounded-lg border p-3 text-sm ${props.marcado ? "border-primary bg-accent" : ""}`}
    >
      <input type="radio" name="modo" checked={props.marcado} onChange={props.aoMarcar} className="mt-0.5" />
      <span>
        <span className="block font-medium">{props.titulo}</span>
        <span className="text-xs text-muted-foreground">{props.texto}</span>
      </span>
    </label>
  );
}

function SecaoColeta({ cfg, aoMudar }: { cfg: Configuracao; aoMudar: (c: Configuracao) => void }) {
  const [hora, setHora] = useState(cfg.coletor_hora);
  const [salvando, setSalvando] = useState(false);
  const [aviso, setAviso] = useState<Aviso>(null);

  async function salvar() {
    setSalvando(true);
    setAviso(null);
    try {
      aoMudar((await postar("/coleta", { hora })) as Configuracao);
      setAviso({ tipo: "ok", texto: `A coleta diária passa a rodar às ${String(hora).padStart(2, "0")}:00.` });
    } catch (e) {
      setAviso({ tipo: "erro", texto: msg(e) });
    } finally {
      setSalvando(false);
    }
  }

  return (
    <section aria-labelledby="titulo-coleta" className="flex flex-col gap-3 rounded-lg border p-4">
      <h2 id="titulo-coleta" className="font-medium">
        Coleta automática
      </h2>
      <p className="text-sm text-muted-foreground">
        Todo dia o ChatRT busca leis, NTs, tabelas e avisos novos nas fontes oficiais. O computador precisa estar ligado
        nesse horário. Se estiver desligado, a coleta roda quando ele ligar.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-sm">
          Horário (Brasília)
          <select
            value={hora}
            disabled={!cfg.editavel}
            onChange={(e) => setHora(Number(e.target.value))}
            className="h-9 rounded-lg border bg-background px-2 text-sm"
          >
            {Array.from({ length: 24 }, (_, h) => (
              <option key={h} value={h}>
                {String(h).padStart(2, "0")}:00
              </option>
            ))}
          </select>
        </label>
        {cfg.editavel && (
          <Button variant="outline" disabled={salvando || hora === cfg.coletor_hora} onClick={() => void salvar()}>
            Salvar
          </Button>
        )}
      </div>
      <Mensagem aviso={aviso} />
    </section>
  );
}

function SecaoVersao({ cfg, recarregar }: { cfg: Configuracao; recarregar: () => Promise<Configuracao | null> }) {
  const [estado, setEstado] = useState<"parado" | "atualizando">("parado");
  const [aviso, setAviso] = useState<Aviso>(null);
  const antes = useRef<string | null>(null);

  useEffect(() => {
    if (estado !== "atualizando") return;
    let ausente = false; // o ChatRT desligou (a troca começou)
    const inicio = Date.now();
    const t = setInterval(() => {
      void (async () => {
        const c = await recarregar();
        if (!c) {
          ausente = true;
          return;
        }
        if (ausente || c.versao !== antes.current) {
          clearInterval(t);
          setEstado("parado");
          setAviso({
            tipo: "ok",
            texto:
              c.versao !== antes.current
                ? `ChatRT atualizado para ${c.versao}.`
                : "O ChatRT voltou. Ele já estava na versão mais nova.",
          });
        } else if (Date.now() - inicio > 15 * 60_000) {
          clearInterval(t);
          setEstado("parado");
          setAviso({ tipo: "erro", texto: "A atualização não terminou. Veja a janela do atualizador." });
        }
      })();
    }, 5000);
    return () => clearInterval(t);
  }, [estado, recarregar]);

  async function atualizar() {
    if (!window.confirm("O ChatRT vai fechar por cerca de 1 minuto, trocar o código e abrir de novo. Continuar?")) return;
    setAviso(null);
    try {
      antes.current = cfg.versao;
      await postar("/atualizar");
      setEstado("atualizando");
    } catch (e) {
      setAviso({ tipo: "erro", texto: msg(e) });
    }
  }

  return (
    <section aria-labelledby="titulo-versao" className="flex flex-col gap-3 rounded-lg border p-4">
      <h2 id="titulo-versao" className="font-medium">
        Versão
      </h2>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm">
          Instalada: <strong>{cfg.versao ?? "desconhecida"}</strong>
          <span className="text-muted-foreground"> · modelo {cfg.modelo}</span>
        </p>
        {cfg.pode_atualizar && (
          <Button variant="outline" disabled={estado === "atualizando"} onClick={() => void atualizar()}>
            {estado === "atualizando" ? <LoaderCircle className="animate-spin" aria-hidden /> : <Download aria-hidden />}
            {estado === "atualizando" ? "Atualizando…" : "Atualizar ChatRT"}
          </Button>
        )}
      </div>
      {estado === "atualizando" && (
        <p role="status" className="text-sm text-muted-foreground">
          Baixando e instalando a versão mais nova. Esta página volta sozinha quando terminar.
        </p>
      )}
      <Mensagem aviso={aviso} />
    </section>
  );
}
