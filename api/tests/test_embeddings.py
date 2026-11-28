from dataclasses import dataclass, field
from typing import Any

import pytest
from pydantic import SecretStr

from app.config import Settings
from app.embeddings import EmbeddingProvider, ErroEmbedding, criar_provider
from app.embeddings.base import lotes
from app.embeddings.voyage import MAX_ITENS_POR_LOTE, VoyageEmbeddingProvider


@dataclass
class _Resp:
    embeddings: list[list[float]]
    total_tokens: int = 0


@dataclass
class ClienteFalso:
    """Imita voyageai.Client.embed e registra as chamadas."""

    dimensao: int = 4
    chamadas: list[dict[str, Any]] = field(default_factory=list)

    def embed(self, texts: list[str], **kwargs: Any) -> _Resp:
        self.chamadas.append({"texts": texts, **kwargs})
        return _Resp([[float(len(t))] * self.dimensao for t in texts])


def _provider(cliente: ClienteFalso, dimensao: int = 4) -> VoyageEmbeddingProvider:
    return VoyageEmbeddingProvider("voyage-4", dimensao, cliente=cliente)


def test_implementa_a_interface() -> None:
    assert isinstance(_provider(ClienteFalso()), EmbeddingProvider)


def test_documentos_usam_input_type_document_e_dimensao_configurada() -> None:
    cliente = ClienteFalso()
    vetores = _provider(cliente).embutir_documentos(["art. 346", "CBS 0,9%"])
    assert len(vetores) == 2
    chamada = cliente.chamadas[0]
    assert chamada["input_type"] == "document"
    assert chamada["model"] == "voyage-4"
    assert chamada["output_dimension"] == 4
    assert chamada["truncation"] is False


def test_lotes_respeitam_limite_de_itens_e_mantem_ordem() -> None:
    cliente = ClienteFalso()
    textos = [f"t{i}" for i in range(300)]
    vetores = _provider(cliente).embutir_documentos(textos)
    assert [len(c["texts"]) for c in cliente.chamadas] == [128, 128, 44]
    assert all(len(c["texts"]) <= MAX_ITENS_POR_LOTE for c in cliente.chamadas)
    assert vetores[299][0] == float(len("t299"))


def test_lotes_respeitam_teto_de_caracteres() -> None:
    assert [len(lote) for lote in lotes(["a" * 60, "b" * 60, "c" * 60], 10, 100)] == [1, 1, 1]
    assert [len(lote) for lote in lotes(["a" * 1000], 10, 100)] == [1]  # item gigante vai sozinho


def test_consulta_mascara_cpf_cnpj_antes_de_enviar() -> None:
    cliente = ClienteFalso()
    _provider(cliente).embutir_consulta("NF do CNPJ 12.345.678/0001-95 para o CPF 123.456.789-09")
    enviado = cliente.chamadas[0]["texts"][0]
    assert "12.345.678" not in enviado and "123.456.789" not in enviado
    assert "[CNPJ]" in enviado and "[CPF]" in enviado
    assert cliente.chamadas[0]["input_type"] == "query"


def test_dimensao_divergente_e_erro() -> None:
    with pytest.raises(ErroEmbedding, match="dimensão 4"):
        _provider(ClienteFalso(dimensao=4), dimensao=1024).embutir_documentos(["x"])


def test_lista_vazia_nao_chama_api() -> None:
    cliente = ClienteFalso()
    assert _provider(cliente).embutir_documentos([]) == []
    assert cliente.chamadas == []


def test_identificador_inclui_provedor_modelo_e_dimensao() -> None:
    assert _provider(ClienteFalso(), 1024).identificador == "voyage/voyage-4@1024"


def test_factory_exige_chave_da_voyage() -> None:
    with pytest.raises(ErroEmbedding, match="VOYAGE_API_KEY"):
        criar_provider(Settings(embedding_provider="voyage", voyage_api_key=None))


def test_factory_cria_voyage_com_chave() -> None:
    p = criar_provider(Settings(embedding_provider="voyage", voyage_api_key=SecretStr("pa-teste")))
    assert p.identificador == "voyage/voyage-4@1024"


def test_local_sem_sentence_transformers_explica_como_instalar() -> None:
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        with pytest.raises(ErroEmbedding, match=r"\[local\]"):
            criar_provider(Settings(embedding_provider="local", embedding_model="BAAI/bge-m3"))
    else:
        pytest.skip("sentence-transformers instalado; erro de extra ausente não se aplica")
