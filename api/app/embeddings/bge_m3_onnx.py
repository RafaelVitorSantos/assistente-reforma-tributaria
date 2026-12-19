"""BGE-M3 via ONNX Runtime (int8), sem torch: o provedor leve (ADR 0025).

- Mesmo modelo e mesmo espaço vetorial do `bge_m3` (CLS + normalização L2); só a execução muda. Por
  isso o `identificador` é o mesmo do provedor torch e os vetores já gravados continuam valendo.
- Sem torch: o ambiente cai de ~2 GB de bibliotecas para algumas dezenas de MB, e a API não paga
  o import do torch (centenas de MB de RAM).
- Descarrega o modelo depois de `ocioso_s` segundos sem uso. Uma pergunta por vez, em um notebook:
  o modelo só ocupa memória enquanto alguém está conversando.
- O modelo (~560 MB) é baixado do Hugging Face no 1º uso para `diretorio`.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from app.embeddings.base import ErroEmbedding, validar_dimensao
from app.logging_config import mascarar

log = logging.getLogger(__name__)

DIMENSAO_BGE_M3 = 1024
MODELO_PADRAO = "BAAI/bge-m3"
# Repositório com o BGE-M3 já quantizado em int8 (ONNX). Sobrescrevível por EMBEDDING_ONNX_REPO.
REPO_ONNX_PADRAO = "libryo-ai/BAAI-bge-m3-int8"
ARQUIVOS = ("model.onnx", "tokenizer.json")
MAX_SEQ = 2048


class _Sessao:
    """Sessão ONNX + tokenizador. Fica numa classe própria para ser descartada de uma vez."""

    def __init__(self, diretorio: Path, threads: int) -> None:
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ErroEmbedding("faltam onnxruntime/tokenizers: pip install -e ./api") from exc
        opcoes = ort.SessionOptions()
        opcoes.intra_op_num_threads = threads
        opcoes.inter_op_num_threads = 1
        # Arena desligada: devolve a memória dos tensores temporários ao sistema a cada lote.
        opcoes.enable_cpu_mem_arena = False
        opcoes.enable_mem_pattern = False
        self.sessao = ort.InferenceSession(
            str(diretorio / "model.onnx"), opcoes, providers=["CPUExecutionProvider"]
        )
        self.entradas = {i.name for i in self.sessao.get_inputs()}
        self.tok = Tokenizer.from_file(str(diretorio / "tokenizer.json"))
        self.tok.enable_padding()
        self.tok.enable_truncation(MAX_SEQ)

    def vetores(self, textos: Sequence[str]) -> list[list[float]]:
        import numpy as np

        enc = self.tok.encode_batch(list(textos))
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mascara = np.array([e.attention_mask for e in enc], dtype=np.int64)
        entrada: dict[str, Any] = {"input_ids": ids, "attention_mask": mascara}
        if "token_type_ids" in self.entradas:
            entrada["token_type_ids"] = np.zeros_like(ids)
        oculto = self.sessao.run(["last_hidden_state"], entrada)[0]
        cls = oculto[:, 0, :].astype(np.float32)  # pooling do BGE-M3: token [CLS]
        cls /= np.maximum(np.linalg.norm(cls, axis=1, keepdims=True), 1e-12)
        return [list(map(float, v)) for v in cls]


def baixar_modelo(repo: str, destino: Path) -> None:
    """Baixa model.onnx e tokenizer.json do Hugging Face (só os dois: ~560 MB)."""
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise ErroEmbedding("falta huggingface_hub: pip install -e ./api") from exc
    destino.mkdir(parents=True, exist_ok=True)
    for nome in ARQUIVOS:
        log.info("baixando %s/%s", repo, nome)
        hf_hub_download(repo, nome, local_dir=destino)


def _carregar_padrao(diretorio: Path, repo: str, threads: int) -> _Sessao:
    if not all((diretorio / a).exists() for a in ARQUIVOS):
        baixar_modelo(repo, diretorio)
    return _Sessao(diretorio, threads)


class BgeM3OnnxProvider:
    def __init__(
        self,
        modelo: str = MODELO_PADRAO,
        dimensao: int = DIMENSAO_BGE_M3,
        *,
        diretorio: Path,
        repo: str = REPO_ONNX_PADRAO,
        threads: int = 0,
        lote: int = 8,
        ocioso_s: float = 300,
        carregar: Callable[[Path, str, int], Any] = _carregar_padrao,
    ) -> None:
        if dimensao != DIMENSAO_BGE_M3:
            raise ErroEmbedding(f"BGE-M3 gera {DIMENSAO_BGE_M3} dimensões, não {dimensao}")
        self._nome = modelo
        self._dir = diretorio
        self._repo = repo
        # notebook fraco: metade dos núcleos lógicos (mín. 1, máx. 4) deixa o resto para o sistema
        self._threads = threads or max(1, min(4, (os.cpu_count() or 2) // 2))
        self._lote = lote
        self._ocioso_s = ocioso_s
        self._carregar = carregar
        self._st: Any = None
        self._trava = threading.Lock()
        self._usos = 0  # encodes em andamento: o descarregamento espera todos terminarem
        self._timer: threading.Timer | None = None

    @property
    def identificador(self) -> str:
        # Igual ao do provedor torch (mesmo modelo, mesmo espaço vetorial): ADR 0025.
        return f"bge_m3/{self._nome}@{DIMENSAO_BGE_M3}"

    @property
    def dimensao(self) -> int:
        return DIMENSAO_BGE_M3

    @property
    def carregado(self) -> bool:
        return self._st is not None

    def descarregar(self) -> None:
        """Libera o modelo da memória (se ninguém o estiver usando)."""
        with self._trava:
            if self._usos == 0 and self._st is not None:
                self._st = None
                log.info("modelo de embeddings descarregado (ocioso)")

    def _agendar_descarga(self) -> None:
        if self._ocioso_s <= 0:
            return
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._ocioso_s, self.descarregar)
        self._timer.daemon = True
        self._timer.start()

    def _usar(self) -> Any:
        with self._trava:
            if self._st is None:
                self._st = self._carregar(self._dir, self._repo, self._threads)
            self._usos += 1
            if self._timer is not None:
                self._timer.cancel()
            return self._st

    def _soltar(self) -> None:
        with self._trava:
            self._usos -= 1
            if self._usos == 0:
                self._agendar_descarga()

    def embutir_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        if not textos:
            return []
        modelo = self._usar()
        try:
            vetores: list[list[float]] = []
            # ordena por tamanho: menos padding por lote (e menos memória)
            ordem = sorted(range(len(textos)), key=lambda i: len(textos[i]))
            saida: dict[int, list[float]] = {}
            for ini in range(0, len(ordem), self._lote):
                idx = ordem[ini : ini + self._lote]
                for i, v in zip(idx, modelo.vetores([textos[j] for j in idx]), strict=True):
                    saida[i] = v
            vetores = [saida[i] for i in range(len(textos))]
        finally:
            self._soltar()
        validar_dimensao(vetores, DIMENSAO_BGE_M3, len(textos))
        return vetores

    def embutir_consulta(self, texto: str) -> list[float]:
        return self.embutir_documentos([mascarar(texto)])[0]


if (
    __name__ == "__main__"
):  # python -m app.embeddings.bge_m3_onnx <pasta>: baixa o modelo (instalador)
    import sys

    logging.basicConfig(level=logging.INFO, format="    %(message)s")
    pasta = Path(sys.argv[1] if len(sys.argv) > 1 else "models/bge-m3-int8")
    if all((pasta / a).exists() for a in ARQUIVOS):
        log.info("modelo já presente em %s", pasta)
    else:
        baixar_modelo(REPO_ONNX_PADRAO, pasta)
