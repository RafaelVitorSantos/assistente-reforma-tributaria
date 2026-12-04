"""Validação ao vivo da ingestão: o que as fontes oficiais servem AGORA x o que está no banco.

Diferente de `cobertura` (que lê o último arquivo bruto guardado), aqui cada fonte é baixada de
novo. Códigos de saída: 0 = tudo conferido, 1 = alguma divergência.

- Leis (Planalto): cada dispositivo do HTML ao vivo existe no banco com a mesma chave e o mesmo
  texto. Dispositivo revogado tem texto vazio no HTML; vale se a redação anterior está no banco
  (com a vigência encerrada). Mais: todo "Art. N" do HTML tem trecho.
- NTs (Portal NF-e): a versão mais nova de cada NT publicada desde 2025 é a ativa no banco; as
  fora do escopo (`NTS_FORA_DO_ESCOPO`) não foram ingeridas.
- Avisos (Portal DF-e): todo aviso do portal está no banco.
- Derivados: versões ativas com embedding; regras, vigência, tabelas e efeitos carregados.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import Engine, text

from chatrt_ingest.avisos.parser import parse_avisos
from chatrt_ingest.avisos.pipeline import identificador as identificador_aviso
from chatrt_ingest.cobertura import _artigos_no_html
from chatrt_ingest.coletor import DESDE, NTS_FORA_DO_ESCOPO
from chatrt_ingest.fontes.catalogo import CATALOGO, ORDEM_CORPUS
from chatrt_ingest.fontes.planalto import baixar
from chatrt_ingest.fontes.portal_nfe import ItemPortal, PortalNFe, chave_versao
from chatrt_ingest.parsers import parse_planalto

URL_AVISOS = "https://dfe-portal.svrs.rs.gov.br/Nfe/Avisos"
# Tolerância para dispositivos que a fonte traz e o banco não guarda (ex.: alínea revogada de uma
# lista transitória). Acima disso é perda de dados.
TOLERANCIA_LEIS = 0.001


@dataclass
class Relatorio:
    linhas: list[tuple[bool, str]] = field(default_factory=list)

    def ok(self, condicao: bool, mensagem: str) -> None:
        self.linhas.append((condicao, mensagem))

    @property
    def falhas(self) -> list[str]:
        return [m for c, m in self.linhas if not c]

    def texto(self) -> str:
        corpo = "\n".join(f"{'OK   ' if c else 'FALHA'} {m}" for c, m in self.linhas)
        return (
            f"{corpo}\n\n{'TUDO CONFERIDO' if not self.falhas else f'{len(self.falhas)} FALHA(S)'}"
        )


def validar_leis(engine: Engine, rel: Relatorio) -> None:
    for slug in ORDEM_CORPUS:
        f = CATALOGO[slug]
        vivo = baixar(f.url)
        norma = parse_planalto(vivo)
        with engine.connect() as c:
            doc = c.execute(
                text(
                    "SELECT id, versao FROM documento_fonte "
                    "WHERE identificador = :i AND status = 'ativo'"
                ),
                {"i": f.identificador},
            ).first()
            if doc is None:
                rel.ok(False, f"{f.identificador}: sem versão ativa no banco")
                continue
            banco: dict[str, set[str]] = {}
            for chave, texto in c.execute(
                text("SELECT chave_dispositivo, texto FROM trecho WHERE documento_id = :d"),
                {"d": doc.id},
            ):
                banco.setdefault(chave, set()).add(texto)
        faltam = [
            d
            for d in norma.dispositivos
            if d.texto not in banco.get(d.chave, set())
            and not (
                d.revogado and any(r in banco.get(d.chave, set()) for r in d.redacoes_anteriores)
            )
        ]
        rel.ok(
            len(faltam) <= TOLERANCIA_LEIS * len(norma.dispositivos),
            f"{f.identificador} ({doc.versao}): {len(norma.dispositivos)} dispositivos ao vivo, "
            f"{len(faltam)} sem correspondência no banco {[d.chave for d in faltam[:3]]}",
        )
        chaves = " ".join(banco)
        no_banco = set(
            re.findall(r"(?:^|\.cit\.)art([0-9]+(?:-[a-z])?)", chaves.replace(" ", "\n"), re.M)
        )
        no_html = _artigos_no_html(vivo)
        rel.ok(
            not (no_html - no_banco),
            f"{f.identificador}: {len(no_html)} artigos no HTML, "
            f"{len(no_html - no_banco)} sem trecho {sorted(no_html - no_banco)[:5]}",
        )


def validar_nts(engine: Engine, rel: Relatorio) -> None:
    itens = PortalNFe().listar()
    por_nt: dict[str, list[ItemPortal]] = {}
    for i in itens:
        if i.vigente and i.publicacao and i.publicacao >= DESDE:
            por_nt.setdefault(i.numero, []).append(i)
    with engine.connect() as c:
        ativas = {
            r.identificador.split()[-1]: r.versao
            for r in c.execute(
                text(
                    "SELECT identificador, versao FROM documento_fonte "
                    "WHERE tipo = 'nt' AND status = 'ativo'"
                )
            )
        }
    for numero, lista in sorted(por_nt.items()):
        topo = max(lista, key=lambda i: chave_versao(i.versao))
        if numero in NTS_FORA_DO_ESCOPO:
            rel.ok(numero not in ativas, f"NT {numero}: fora do escopo, não ingerida")
        else:
            rel.ok(
                ativas.get(numero) == topo.versao,
                f"NT {numero}: portal v{topo.versao} ({topo.publicacao}) "
                f"x banco v{ativas.get(numero)}",
            )


def validar_avisos(engine: Engine, rel: Relatorio) -> None:
    avisos = parse_avisos(baixar(URL_AVISOS))
    with engine.connect() as c:
        no_banco = {
            r[0]
            for r in c.execute(
                text("SELECT identificador FROM documento_fonte WHERE tipo = 'aviso'")
            )
        }
    faltam = [a.id for a in avisos if identificador_aviso(a.id) not in no_banco]
    rel.ok(
        not faltam,
        f"avisos do Portal DF-e: {len(avisos)} no portal, {len(faltam)} fora do banco {faltam[:5]}",
    )


def validar_derivados(engine: Engine, rel: Relatorio) -> None:
    with engine.connect() as c:

        def n(sql: str) -> int:
            return int(c.execute(text(sql)).scalar_one())

        sem_vetor = n(
            "SELECT count(*) FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id "
            "WHERE d.status = 'ativo' AND t.busca_padrao AND t.embedding IS NULL"
        )
        rel.ok(sem_vetor == 0, f"versões ativas sem embedding: {sem_vetor}")
        for sql, rotulo in [
            ("SELECT count(*) FROM regra_validacao", "regras de validação"),
            ("SELECT count(*) FROM regra_vigencia", "vigência por regra/CRT/modelo"),
            ("SELECT count(*) FROM tabela_codigo", "linhas das tabelas do IT 2025.002"),
            ("SELECT count(*) FROM aviso_efeito", "efeitos de avisos"),
        ]:
            total = n(sql)
            rel.ok(total > 0, f"{rotulo}: {total}")
        duplicadas = n(
            "SELECT count(*) FROM (SELECT identificador FROM documento_fonte "
            "WHERE status = 'ativo' AND tipo <> 'aviso' GROUP BY 1 HAVING count(*) > 1) x"
        )
        rel.ok(duplicadas == 0, f"identificadores com mais de uma versão ativa: {duplicadas}")


def validar(engine: Engine) -> Relatorio:
    rel = Relatorio()
    for passo in (validar_leis, validar_nts, validar_avisos, validar_derivados):
        try:
            passo(engine, rel)
        except Exception as exc:  # fonte fora do ar etc.: é falha da validação, não crash
            rel.ok(False, f"{passo.__name__}: {type(exc).__name__}: {exc}")
    return rel
