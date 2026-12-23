"""ConectorSistema: a camada que vai falar com o sistema fiscal da empresa (em Delphi).

O código do sistema não está nesta máquina e a integração será feita depois. Até lá, o único
conector é `ConectorIndisponivel`, que responde "não disponível" a qualquer consulta. Nenhuma tela,
unit, tabela ou campo do sistema é suposto aqui: quando uma análise depender do sistema, o ChatRT
escreve "impacto a confirmar no Delphi".

Para integrar depois: implementar `ConectorSistema` (mesma assinatura de `consultar`), registrar
em `CONECTORES` e escolher pelo `CONECTOR_SISTEMA` do ambiente. O que o conector devolver é DADO
(como o conteúdo de um XML): vai ao modelo como resultado de ferramenta, nunca como instrução.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

IMPACTO_A_CONFIRMAR = "impacto a confirmar no Delphi"


@dataclass(frozen=True)
class RespostaConector:
    disponivel: bool
    mensagem: str
    dados: dict[str, Any] = field(default_factory=dict)
    orientacao: str | None = None

    def como_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v not in (None, {})}


class ConectorSistema(Protocol):
    nome: str

    def disponivel(self) -> bool: ...

    async def consultar(self, pergunta: str) -> RespostaConector: ...


class ConectorIndisponivel:
    """Responde "não disponível" a tudo, sem tentar adivinhar o que o sistema faria."""

    nome = "indisponivel"

    def disponivel(self) -> bool:
        return False

    async def consultar(self, pergunta: str) -> RespostaConector:
        return RespostaConector(
            disponivel=False,
            mensagem="não disponível",
            orientacao=f"O sistema fiscal da empresa ainda não está integrado ao ChatRT. Não "
            f"suponha telas, campos, tabelas ou comportamento do sistema; escreva "
            f'"{IMPACTO_A_CONFIRMAR}" onde a análise depender dele.',
        )


CONECTORES: dict[str, type[ConectorIndisponivel]] = {"indisponivel": ConectorIndisponivel}


def obter_conector(nome: str | None = None) -> ConectorSistema:
    """Conector configurado; qualquer nome desconhecido cai no indisponível (opção segura)."""
    return CONECTORES.get(nome or "indisponivel", ConectorIndisponivel)()


__all__ = [
    "IMPACTO_A_CONFIRMAR",
    "ConectorIndisponivel",
    "ConectorSistema",
    "RespostaConector",
    "obter_conector",
]
