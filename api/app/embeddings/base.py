"""Interface de embeddings. Decisão: docs/adr/0005-provedor-de-embeddings.md."""

from collections.abc import Iterator, Sequence
from typing import Protocol, runtime_checkable


class ErroEmbedding(RuntimeError):
    """Falha de configuração ou de resposta do provedor (ex.: dimensão diferente da esperada)."""


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Gera vetores para trechos (documentos) e para perguntas (consultas).

    Os dois métodos são separados porque modelos como os da Voyage usam `input_type`
    distinto para documento e consulta, e isso melhora a recuperação.

    Síncrono de propósito: a ingestão é um CLI. Na API async, chame via `asyncio.to_thread`.
    """

    @property
    def identificador(self) -> str:
        """Gravado em `trecho.embedding_modelo`. Ex.: "voyage/voyage-4@1024".

        A busca só compara vetores com o mesmo identificador do provedor ativo.
        """
        ...

    @property
    def dimensao(self) -> int: ...

    def embutir_documentos(self, textos: Sequence[str]) -> list[list[float]]: ...

    def embutir_consulta(self, texto: str) -> list[float]:
        """Embute uma pergunta do usuário. CPF/CNPJ são mascarados ANTES de sair do processo."""
        ...


def lotes(textos: Sequence[str], max_itens: int, max_chars: int) -> Iterator[Sequence[str]]:
    """Divide em lotes respeitando o limite de itens e um teto de caracteres por requisição."""
    inicio, chars = 0, 0
    for i, t in enumerate(textos):
        if i > inicio and (i - inicio >= max_itens or chars + len(t) > max_chars):
            yield textos[inicio:i]
            inicio, chars = i, 0
        chars += len(t)
    if inicio < len(textos):
        yield textos[inicio:]


def validar_dimensao(vetores: Sequence[Sequence[float]], esperada: int, quantidade: int) -> None:
    if len(vetores) != quantidade:
        raise ErroEmbedding(f"provedor devolveu {len(vetores)} vetores para {quantidade} textos")
    for v in vetores:
        if len(v) != esperada:
            raise ErroEmbedding(
                f"vetor com dimensão {len(v)}; a coluna trecho.embedding espera {esperada}"
            )
