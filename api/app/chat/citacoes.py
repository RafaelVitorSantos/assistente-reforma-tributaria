"""Validação de citações `[[fonte:ID]]` no streaming (PROMPT.md, regras de segurança).

O texto do modelo chega em pedaços; um marcador pode vir partido ("[[fon" + "te:12]]"). O filtro
segura só o sufixo que ainda pode virar marcador e, quando o marcador fecha, decide na hora:

- ID recuperado nesta interação (`validar(id)` verdadeiro naquele instante) -> o marcador segue
  normalizado (`[[fonte:ID]]`), e a UI o transforma em chip;
- qualquer outro caso (ID não recuperado, inexistente ou não numérico) -> o marcador sai do texto e
  a citação fica registrada como inválida (falha grave no eval).

Validar no instante da emissão, e não no fim da resposta, impede que um ID citado antes de ser
recuperado passe por coincidência.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_MARCADOR = 200
# Tolerante a espaços e a vários IDs no mesmo marcador ("[[fonte: 12, 13]]").
_RX_MARCADOR = re.compile(r"\[\[\s*fonte\s*:([^\[\]]{0,200})\]\]", re.IGNORECASE)
# Prefixo que ainda pode virar marcador: "[", "[[", "[[ fo", "[[fonte:12", "[[fonte:12]".
_RX_PARCIAL = re.compile(
    r"\[(?:\[\s*(?:f(?:o(?:n(?:t(?:e\s*(?::[^\[\]]*\]?)?)?)?)?)?)?)?", re.IGNORECASE
)
_RX_SEPARADOR = re.compile(r"[\s,;]+")


@dataclass(frozen=True)
class CitacaoAvaliada:
    marcador: str  # normalizado: "fonte:<conteúdo>"
    trecho_id: int | None  # None quando o conteúdo não é um ID numérico
    valida: bool


@dataclass
class FiltroCitacoes:
    validar: Callable[[int], bool]
    _buffer: str = ""
    avaliadas: dict[str, CitacaoAvaliada] = field(default_factory=dict)  # por marcador, em ordem
    invalidas: int = 0  # ocorrências removidas do texto (conta repetições)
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
                saida.append(self._resolver(m.group(1), novas))
                buf = resto[m.end() :]
                continue
            if not final and len(resto) <= MAX_MARCADOR and _RX_PARCIAL.fullmatch(resto):
                buf = resto  # pode virar marcador: espera o próximo pedaço
                break
            if final and re.match(r"\[\[\s*fonte\s*:", resto, re.IGNORECASE):
                # marcador aberto e nunca fechado: não vira texto que pareça citação
                self._registrar("fonte:" + resto.split(":", 1)[1].strip(), None, False)
                buf = ""
                break
            saida.append("[")
            buf = resto[1:]
        self._buffer = buf
        return "".join(saida), novas

    def _resolver(self, conteudo: str, novas: list[CitacaoAvaliada]) -> str:
        partes = [p for p in _RX_SEPARADOR.split(conteudo.strip()) if p]
        if not partes:
            self._registrar("fonte:", None, False)
            return ""
        texto = []
        for p in partes:
            tid = int(p) if p.isdigit() else None
            valida = tid is not None and self.validar(tid)
            nova = self._registrar(f"fonte:{p}", tid, valida)
            if valida:
                texto.append(f"[[fonte:{tid}]]")
                if nova:
                    novas.append(self.avaliadas[f"fonte:{p}"])
        return "".join(texto)

    def _registrar(self, marcador: str, tid: int | None, valida: bool) -> bool:
        """Registra a ocorrência; devolve True se o marcador é novo e válido.

        O mesmo marcador pode aparecer mais de uma vez; se alguma ocorrência for inválida, a
        citação fica inválida (a falha prevalece na auditoria).
        """
        if not marcador.startswith("fonte:"):
            marcador = f"fonte:{marcador}"
        if not valida:
            self.invalidas += 1
        anterior = self.avaliadas.get(marcador)
        if anterior is None:
            self.avaliadas[marcador] = CitacaoAvaliada(marcador, tid, valida)
            return valida
        if anterior.valida and not valida:
            self.avaliadas[marcador] = CitacaoAvaliada(marcador, tid, False)
        return False
