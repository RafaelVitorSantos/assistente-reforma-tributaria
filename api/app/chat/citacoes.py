"""Validação de citações no streaming (PROMPT.md, regras de segurança; ADR 0017 e 0021).

Dois marcadores de citação, e dois sinais do atendimento retirados do texto
(`[[encaminhar: motivo]]` e `[[esclarecimento]]`):
- `[[fonte:ID]]`: um trecho (o texto sustenta a afirmação);
- `[[doc:ID]]`: um documento, para dados de metadados (data da norma, publicação, início da
  vigência de uma versão), que não estão no texto de nenhum trecho.

O texto do modelo chega em pedaços; um marcador pode vir partido ("[[fon" + "te:12]]"). O filtro
segura só o sufixo que ainda pode virar marcador e, quando o marcador fecha, decide na hora:

- ID devolvido por ferramenta nesta interação (trecho em `validar`, documento em `validar_doc`,
  verdadeiro naquele instante) -> o marcador segue normalizado e a UI o transforma em chip;
- qualquer outro caso (não devolvido, inexistente ou não numérico) -> o marcador sai do texto e a
  citação fica registrada como inválida (falha grave no eval).

Validar no instante da emissão, e não no fim da resposta, impede que um ID citado antes de ser
recuperado passe por coincidência.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_MARCADOR = 200


def _prefixo(palavra: str, sufixo: str) -> str:
    """Regex dos prefixos de `palavra` + sufixo: "doc" -> d(?:o(?:c(?:<sufixo>)?)?)?"""
    r = sufixo
    for c in reversed(palavra):
        r = f"{re.escape(c)}(?:{r})?"
    return r


_SUF_CITACAO = r"\s*(?::[^\[\]]*\]?)?"
_SUF_SINAL = r"\s*(?::[^\[\]]*)?\]?"
# Citações (com conteúdo obrigatório) e sinais do modelo para o atendimento (conteúdo opcional):
# [[encaminhar: motivo]] pede revisão de uma pessoa; [[esclarecimento]] marca uma resposta que só
# pede um dado ao usuário (sem afirmação fiscal, não precisa de fonte).
_RX_MARCADOR = re.compile(
    r"\[\[\s*(?:(fonte|doc)\s*:([^\[\]]{0,200})"
    r"|(encaminhar|esclarecimento)\s*(?::([^\[\]]{0,200}))?)\]\]",
    re.IGNORECASE,
)
# Prefixo que ainda pode virar marcador: "[", "[[", "[[ fo", "[[fonte:12", "[[doc:3]", "[[enc".
_RX_PARCIAL = re.compile(
    r"\[(?:\[\s*(?:"
    + "|".join(
        [_prefixo(w, _SUF_CITACAO) for w in ("fonte", "doc")]
        + [_prefixo(w, _SUF_SINAL) for w in ("encaminhar", "esclarecimento")]
    )
    + r")?)?",
    re.IGNORECASE,
)
_RX_ABERTO = re.compile(r"\[\[\s*(fonte|doc)\s*:", re.IGNORECASE)
_RX_SINAL_ABERTO = re.compile(r"\[\[\s*(encaminhar|esclarecimento)\b\s*:?(.*)", re.I | re.S)
_RX_SEPARADOR = re.compile(r"[\s,;]+")


@dataclass(frozen=True)
class CitacaoAvaliada:
    marcador: str  # normalizado: "fonte:<conteúdo>" ou "doc:<conteúdo>"
    id: int | None  # None quando o conteúdo não é um ID numérico
    valida: bool

    @property
    def tipo(self) -> str:
        return self.marcador.split(":", 1)[0]

    @property
    def trecho_id(self) -> int | None:
        return self.id if self.tipo == "fonte" else None

    @property
    def documento_id(self) -> int | None:
        return self.id if self.tipo == "doc" else None


def _nunca(_id: int) -> bool:
    return False


@dataclass
class FiltroCitacoes:
    validar: Callable[[int], bool]  # trecho devolvido nesta interação?
    validar_doc: Callable[[int], bool] = _nunca  # documento devolvido nesta interação?
    _buffer: str = ""
    avaliadas: dict[str, CitacaoAvaliada] = field(default_factory=dict)  # por marcador, em ordem
    invalidas: int = 0  # ocorrências removidas do texto (conta repetições)
    encaminhar: list[str] = field(default_factory=list)  # motivos de [[encaminhar: …]]
    esclarecimento: bool = False  # [[esclarecimento]]: a resposta só pede um dado
    _avisadas: set[str] = field(default_factory=set)

    def alimentar(self, pedaco: str) -> tuple[str, list[CitacaoAvaliada]]:
        """Recebe um pedaço do modelo; devolve o texto liberado e as citações válidas novas."""
        self._buffer += pedaco
        return self._processar(final=False)

    def finalizar(self) -> tuple[str, list[CitacaoAvaliada]]:
        return self._processar(final=True)

    def removidas_novas(self) -> list[str]:
        """Marcadores inválidos ainda não informados (cada um uma vez)."""
        novas = [m for m, c in self.avaliadas.items() if not c.valida and m not in self._avisadas]
        self._avisadas.update(novas)
        return novas

    def _processar(self, *, final: bool) -> tuple[str, list[CitacaoAvaliada]]:
        saida: list[str] = []
        novas: list[CitacaoAvaliada] = []
        buf = self._buffer
        while buf:
            i = buf.find("[")
            if i == -1:
                saida.append(buf)
                buf = ""
                break
            saida.append(buf[:i])
            resto = buf[i:]
            m = _RX_MARCADOR.match(resto)
            if m:
                if m.group(1):
                    saida.append(self._resolver(m.group(1).lower(), m.group(2), novas))
                else:
                    self._sinal(m.group(3).lower(), m.group(4))
                buf = resto[m.end() :]
                continue
            if not final and len(resto) <= MAX_MARCADOR and _RX_PARCIAL.fullmatch(resto):
                buf = resto  # pode virar marcador: espera o próximo pedaço
                break
            if final and (sa := _RX_SINAL_ABERTO.match(resto)):
                self._sinal(sa.group(1).lower(), sa.group(2))  # sinal sem "]]" no fim
                buf = ""
                break
            if final and (a := _RX_ABERTO.match(resto)):
                # marcador aberto e nunca fechado: não vira texto que pareça citação
                tipo = a.group(1).lower()
                self._registrar(f"{tipo}:" + resto.split(":", 1)[1].strip(), None, False)
                buf = ""
                break
            saida.append("[")
            buf = resto[1:]
        self._buffer = buf
        return "".join(saida), novas

    def _sinal(self, tipo: str, conteudo: str | None) -> None:
        if tipo == "esclarecimento":
            self.esclarecimento = True
            return
        motivo = " ".join((conteudo or "").split())[:200] or "o modelo pediu revisão de uma pessoa"
        if motivo not in self.encaminhar:
            self.encaminhar.append(motivo)

    def _resolver(self, tipo: str, conteudo: str, novas: list[CitacaoAvaliada]) -> str:
        partes = [p for p in _RX_SEPARADOR.split(conteudo.strip()) if p]
        if not partes:
            self._registrar(f"{tipo}:", None, False)
            return ""
        validar = self.validar if tipo == "fonte" else self.validar_doc
        texto = []
        for p in partes:
            ident = int(p) if p.isdigit() else None
            valida = ident is not None and validar(ident)
            marcador = f"{tipo}:{p}"
            nova = self._registrar(marcador, ident, valida)
            if valida:
                texto.append(f"[[{tipo}:{ident}]]")
                if nova:
                    novas.append(self.avaliadas[marcador])
        return "".join(texto)

    def _registrar(self, marcador: str, ident: int | None, valida: bool) -> bool:
        """Registra a ocorrência; devolve True se o marcador é novo e válido.

        O mesmo marcador pode aparecer mais de uma vez; se alguma ocorrência for inválida, a
        citação fica inválida (a falha prevalece na auditoria).
        """
        if not valida:
            self.invalidas += 1
        anterior = self.avaliadas.get(marcador)
        if anterior is None:
            self.avaliadas[marcador] = CitacaoAvaliada(marcador, ident, valida)
            return valida
        if anterior.valida and not valida:
            self.avaliadas[marcador] = CitacaoAvaliada(marcador, ident, False)
        return False
