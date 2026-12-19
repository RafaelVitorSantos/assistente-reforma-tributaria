from dataclasses import dataclass, field
from typing import Any

import pytest
from pydantic import SecretStr

from app.config import Settings
from app.embeddings import EmbeddingProvider, ErroEmbedding, criar_provider
from app.embeddings.base import lotes
from app.embeddings.bge_m3_local import BgeM3LocalProvider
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
        criar_provider(
            Settings(embedding_provider="voyage", voyage_api_key=None, embedding_model=None)
        )


def test_factory_cria_voyage_com_chave_e_modelo_padrao() -> None:
    p = criar_provider(
        Settings(
            embedding_provider="voyage", voyage_api_key=SecretStr("pa-teste"), embedding_model=None
        )
    )
    assert p.identificador == "voyage/voyage-4@1024"


# ---- BGE-M3 (padrão) ----


class ModeloFalso:
    def __init__(self) -> None:
        self.chamadas: list[dict[str, Any]] = []

    def encode(self, textos: list[str], **kw: Any) -> list[list[float]]:
        self.chamadas.append({"textos": textos, **kw})
        return [[0.5] * 1024 for _ in textos]


def test_padrao_e_bge_m3_sem_chave_e_sem_carregar_o_modelo() -> None:
    p = criar_provider(Settings(embedding_provider="bge_m3", embedding_model=None))
    assert p.identificador == "bge_m3/BAAI/bge-m3@1024"
    assert Settings(_env_file=None).embedding_provider == "bge_m3_onnx"  # type: ignore[call-arg]
    assert p._st is None  # type: ignore[attr-defined]  # carregamento preguiçoso


def test_bge_m3_normaliza_e_mascara_consulta() -> None:
    modelo = ModeloFalso()
    carregados: list[str] = []

    def carregar(nome: str) -> ModeloFalso:
        carregados.append(nome)
        return modelo

    p = BgeM3LocalProvider(carregar=carregar)
    assert len(p.embutir_documentos(["art. 346", "CBS"])) == 2
    p.embutir_consulta("nota do CPF 123.456.789-09")
    assert carregados == ["BAAI/bge-m3"]  # carrega uma vez só
    assert modelo.chamadas[0]["normalize_embeddings"] is True
    assert modelo.chamadas[1]["textos"] == ["nota do CPF [CPF]"]


def test_bge_m3_rejeita_outra_dimensao() -> None:
    with pytest.raises(ErroEmbedding, match="1024"):
        BgeM3LocalProvider(dimensao=768)


def test_bge_m3_carga_concorrente_carrega_uma_vez() -> None:
    import threading
    import time

    carregados: list[str] = []

    def carregar(nome: str) -> ModeloFalso:
        carregados.append(nome)
        time.sleep(0.05)  # janela em que outra thread poderia carregar de novo
        return ModeloFalso()

    p = BgeM3LocalProvider(carregar=carregar)
    threads = [threading.Thread(target=p.embutir_consulta, args=("x",)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert carregados == ["BAAI/bge-m3"]


# ---- BGE-M3 ONNX int8 (provedor leve, ADR 0025) ----


class SessaoFalsa:
    def __init__(self) -> None:
        self.lotes: list[list[str]] = []

    def vetores(self, textos: list[str]) -> list[list[float]]:
        self.lotes.append(list(textos))
        return [[float(len(t))] + [0.0] * 1023 for t in textos]


def _onnx(**kw: Any) -> tuple[Any, list[SessaoFalsa]]:
    from pathlib import Path

    from app.embeddings.bge_m3_onnx import BgeM3OnnxProvider

    criadas: list[SessaoFalsa] = []

    def carregar(_dir: Path, _repo: str, _threads: int) -> SessaoFalsa:
        criadas.append(SessaoFalsa())
        return criadas[-1]

    p = BgeM3OnnxProvider(diretorio=Path("x"), carregar=carregar, ocioso_s=0, **kw)
    return p, criadas


def test_onnx_mesmo_identificador_do_torch_e_carga_preguicosa() -> None:
    p = criar_provider(Settings(embedding_provider="bge_m3_onnx", embedding_model=None))
    assert p.identificador == criar_provider(Settings(embedding_provider="bge_m3")).identificador
    assert p._st is None  # type: ignore[attr-defined]


def test_onnx_preserva_a_ordem_mesmo_ordenando_por_tamanho() -> None:
    p, criadas = _onnx(lote=2)
    textos = ["ccc", "a", "bbbbb", "dd"]
    vetores = p.embutir_documentos(textos)
    assert [v[0] for v in vetores] == [3.0, 1.0, 5.0, 2.0]
    assert [t for lote in criadas[0].lotes for t in lote] == ["a", "dd", "ccc", "bbbbb"]


def test_onnx_descarrega_o_modelo_e_recarrega_quando_preciso() -> None:
    p, criadas = _onnx()
    p.embutir_consulta("um")
    assert p.carregado and len(criadas) == 1
    p.descarregar()
    assert not p.carregado
    p.embutir_consulta("dois")
    assert len(criadas) == 2


def test_onnx_nao_descarrega_com_uso_em_andamento() -> None:
    p, _ = _onnx()
    p._usar()  # type: ignore[attr-defined]
    p.descarregar()
    assert p.carregado
    p._soltar()  # type: ignore[attr-defined]


def test_onnx_dimensao_errada_e_recusada() -> None:
    import pytest

    from app.embeddings import ErroEmbedding
    from app.embeddings.bge_m3_onnx import BgeM3OnnxProvider

    with pytest.raises(ErroEmbedding):
        BgeM3OnnxProvider(dimensao=768, diretorio=__import__("pathlib").Path("x"))
