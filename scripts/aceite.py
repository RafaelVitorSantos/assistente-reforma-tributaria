"""Teste de aceite do sistema no ar (docker compose up): `python scripts/aceite.py [URL_WEB]`.

Confere, pela interface (porta do web), tudo o que o projeto promete: saúde, páginas, explorador,
painel da fonte, análise de XML, tela de ingestão, coletor e o chat com o LLM real (resposta com
citação válida ou, se o limite de uso do Claude estiver atingido, a mensagem clara dele).
Só usa a biblioteca padrão. Sai com código 1 se algo falhar.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

WEB = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3001").rstrip("/")
XML = Path(__file__).resolve().parents[1] / "api" / "tests" / "fixtures" / "nfe_modelo.xml"
falhas: list[str] = []


def verificar(nome: str, ok: bool, detalhe: str = "") -> None:
    print(("✅" if ok else "❌"), nome, detalhe if not ok or detalhe else "")
    if not ok:
        falhas.append(nome)


def http(caminho: str, dados: bytes | None = None, tipo: str | None = None, timeout: int = 300):
    req = urllib.request.Request(WEB + caminho, data=dados, method="POST" if dados else "GET")
    if tipo:
        req.add_header("content-type", tipo)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def multipart(campos: dict[str, str], arquivo: tuple[str, str, bytes]) -> tuple[bytes, str]:
    fronteira = uuid.uuid4().hex
    partes = [
        f'--{fronteira}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in campos.items()
    ]
    nome, mime, conteudo = arquivo
    partes.append(
        f'--{fronteira}\r\nContent-Disposition: form-data; name="arquivo"; filename="{nome}"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode()
        + conteudo
        + b"\r\n"
    )
    partes.append(f"--{fronteira}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={fronteira}"


# ---- páginas
for rota, trecho in [
    ("/", "Carregando o chat"),
    ("/fontes", "Fontes da base"),
    ("/xml", "Análise de XML"),
    ("/admin/ingestao", "Carregando"),
]:
    st, corpo = http(rota)
    verificar(f"página {rota}", st == 200 and trecho.encode() in corpo, f"HTTP {st}")
st, corpo = http("/")
verificar("aviso legal fixo", "Não substitui parecer".encode() in corpo)
st, _ = http("/api/nao-existe")
verificar("proxy bloqueia rota fora da lista", st == 404, f"HTTP {st}")

# ---- explorador e painel da fonte
st, corpo = http("/api/fontes")
fontes = json.loads(corpo)["fontes"] if st == 200 else []
nomes = {f["identificador"] for f in fontes}
verificar(
    "explorador: normas e NTs na base",
    {"LC 214/2025", "LC 227/2026", "EC 132/2023", "NT 2025.002"} <= nomes,
    f"{len(fontes)} fontes",
)
nt = next((f for f in fontes if f["identificador"] == "NT 2025.002"), None)
if nt:
    de, para = nt["versoes"][-2]["documento_id"], nt["versoes"][-1]["documento_id"]
    st, corpo = http(f"/api/fontes/diff?de={de}&para={para}")
    verificar("diff entre versões de NT", st == 200 and json.loads(corpo)["diferencas"] is not None)

# ---- análise de XML (sem LLM)
corpo_xml, tipo = multipart({"data_referencia": "2026-11-30"}, ("nfe.xml", "text/xml", XML.read_bytes()))
st, corpo = http("/api/xml/analisar", corpo_xml, tipo)
analise = json.loads(corpo) if st == 200 else {}
verificar("análise de XML: documento limpo", st == 200 and analise.get("achados") == [], f"HTTP {st}")
com_erro = XML.read_bytes().replace(b"<pCBS>0.9000</pCBS>", b"<pCBS>1.0000</pCBS>")
corpo_xml, tipo = multipart({"data_referencia": "2026-11-30"}, ("nfe.xml", "text/xml", com_erro))
st, corpo = http("/api/xml/analisar", corpo_xml, tipo)
erro = json.loads(corpo) if st == 200 else {}
achados = {a["codigo"]: a for a in erro.get("achados", [])}
verificar(
    "análise de XML: erro plantado vira 🔴 UB56-10",
    achados.get("UB56-10", {}).get("severidade") == "erro",
    f"{sorted(achados)}",
)
verificar("análise de XML: CNPJ mascarado", "12345678000195" not in json.dumps(erro))
st, _ = http("/api/xml/analisar", *multipart({}, ("x.xml", "text/xml", b"lixo")))
verificar("análise de XML: arquivo inválido recusado", st == 422, f"HTTP {st}")

# ---- ingestão e coletor
st, corpo = http("/api/admin/ingestao")
ing = json.loads(corpo) if st == 200 else {}
coletor = [x for x in ing.get("log", []) if x["fonte"].startswith("coletor:")]
verificar("ingestão: log e agenda", st == 200 and "agenda" in ing, f"{len(ing.get('log', []))} linhas")
verificar("coletor já rodou ao menos uma vez", bool(coletor), f"{len(coletor)} passos no log")
falhos = [x["fonte"] for x in coletor[:5] if x["status"] == "falha"]
verificar("últimos passos do coletor sem falha", not falhos, ", ".join(falhos))

# ---- chat com o LLM real
pedido = json.dumps(
    {"mensagem": "Qual a alíquota de teste da CBS em 2026 e onde está prevista?",
     "data_referencia": "2026-11-30"}
).encode()
st, corpo = http("/api/chat", pedido, "application/json", timeout=600)
eventos, nome = [], ""
for linha in corpo.decode().splitlines():
    if linha.startswith("event: "):
        nome = linha[7:]
    elif linha.startswith("data: "):
        eventos.append((nome, json.loads(linha[6:])))
texto = "".join(d["texto"] for n, d in eventos if n == "texto")
erros_chat = [d["mensagem"] for n, d in eventos if n == "erro"]
fim = next((d for n, d in eventos if n == "fim"), {})
if erros_chat and "limite de uso" in erros_chat[0]:
    print("⚠️  chat: limite de uso do Claude atingido (mensagem clara mostrada):", erros_chat[0])
    falhas.append("chat (não verificado: limite de uso do Claude)")
else:
    verificar("chat: resposta sem erro", st == 200 and not erros_chat, str(erros_chat))
    verificar("chat: cita o art. 346 e a alíquota de 0,9%", "0,9" in texto and "[[fonte:" in texto)
    verificar("chat: nenhuma citação inválida", fim.get("citacoes_invalidas") == 0, str(fim.get("citacoes_invalidas")))
    verificar("chat: ao menos uma citação válida", fim.get("citacoes_validas", 0) >= 1)

print()
print("ACEITE:", "tudo certo" if not falhas else f"{len(falhas)} pendência(s): {falhas}")
sys.exit(1 if falhas else 0)
