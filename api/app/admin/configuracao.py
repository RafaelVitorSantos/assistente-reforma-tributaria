"""Tela Configurações: credencial do Claude, hora da coleta e atualização, sem PowerShell.

Só grava quando o ChatRT foi instalado pelo instalador do Windows (o chatrt.ps1 passa o caminho do
`.env` em CHATRT_ENV_FILE). A credencial nunca volta para o navegador: o GET mostra só os 4 últimos
caracteres. Antes de gravar, a credencial nova é testada com uma pergunta curta ao Claude. A API e
o coletor releem o `.env`, e por isso a troca vale sem reiniciar.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr

from app.admin.rotas import _exigir_token
from app.config import Settings, arquivo_env, get_settings, gravar_env, recarregar_do_arquivo
from app.llm import ErroLLM, Fim, Mensagem, Recusa, TextoDelta, criar_llm
from app.logging_config import mascarar

router = APIRouter(prefix="/admin/configuracao")

TEMPO_TESTE_S = 120
_MODOS = {"api": "api", "agent_sdk": "assinatura"}
_NOVA_JANELA = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)


class PedidoCredencial(BaseModel):
    modo: Literal["assinatura", "api"]
    valor: SecretStr = Field(min_length=20, max_length=500)


class PedidoColeta(BaseModel):
    hora: int = Field(ge=0, le=23)


def _raiz() -> Path | None:
    caminho = arquivo_env()
    return caminho.parent if caminho is not None and caminho.exists() else None


def _credencial(settings: Settings) -> SecretStr | None:
    if settings.llm_provider == "api":
        return settings.anthropic_api_key
    return settings.claude_code_oauth_token


def _cli_claude() -> Path | None:
    try:
        import claude_agent_sdk
    except ImportError:
        return None
    cli = Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude.exe"
    return cli if cli.exists() else None


def _script_chatrt(raiz: Path) -> Path | None:
    script = raiz / "app" / "instalador" / "chatrt.ps1"
    return script if script.exists() else None


def _versao(raiz: Path | None) -> str | None:
    if raiz is None:
        return None
    try:
        return str(json.loads((raiz / "instalado.json").read_text(encoding="utf-8-sig"))["versao"])
    except (OSError, ValueError, KeyError):
        return None


def _estado() -> dict[str, Any]:
    recarregar_do_arquivo()
    settings = get_settings()
    raiz = _raiz()
    cred = _credencial(settings)
    windows = sys.platform == "win32"
    return {
        "editavel": raiz is not None,
        "modo": None
        if cred is None
        else ("api" if settings.llm_provider == "api" else "assinatura"),
        "credencial_final": None if cred is None else cred.get_secret_value()[-4:],
        "modelo": settings.llm_model,
        "coletor_hora": settings.coletor_hora,
        "versao": _versao(raiz),
        "pode_abrir_login": windows and raiz is not None and _cli_claude() is not None,
        "pode_atualizar": windows and raiz is not None and _script_chatrt(raiz) is not None,
    }


def _exigir_editavel() -> Path:
    caminho = arquivo_env()
    if caminho is None or not caminho.exists():
        raise HTTPException(
            409,
            "esta instalação não permite configurar pela tela (só a instalada pelo instalador do "
            "Windows); edite o arquivo .env",
        )
    return caminho


async def testar_llm(settings: Settings) -> None:
    """Uma pergunta curta. Levanta ErroLLM com o motivo se o Claude não responder."""

    async def perguntar() -> bool:
        llm = criar_llm(settings)
        respondeu = False
        async for ev in llm.responder(
            "Teste de conexão do ChatRT. Responda apenas: OK",
            [Mensagem("user", "Teste")],
            [],
        ):
            if isinstance(ev, Recusa):
                raise ErroLLM("o modelo recusou a pergunta de teste")
            respondeu = respondeu or isinstance(ev, TextoDelta | Fim)
        return respondeu

    try:
        respondeu = await asyncio.wait_for(perguntar(), TEMPO_TESTE_S)
    except ErroLLM:
        raise
    except TimeoutError as exc:
        raise ErroLLM(f"o Claude não respondeu em {TEMPO_TESTE_S} s") from exc
    except Exception as exc:
        raise ErroLLM(mascarar(f"{type(exc).__name__}: {exc}")[:400]) from exc
    if not respondeu:
        raise ErroLLM("o Claude não devolveu resposta")


@router.get("")
def obter() -> dict[str, Any]:
    return _estado()


@router.post("/credencial")
async def salvar_credencial(
    pedido: PedidoCredencial,
    request: Request,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    caminho = _exigir_editavel()
    valor = pedido.valor.get_secret_value().strip()
    if not valor.startswith("sk-ant-") or any(c.isspace() for c in valor):
        raise HTTPException(422, "isso não parece um token do Claude (começa com sk-ant-)")
    if pedido.modo == "api" and not valor.startswith("sk-ant-api"):
        raise HTTPException(
            422,
            "a chave da API começa com sk-ant-api; o token da assinatura vai em Assinatura",
        )
    if pedido.modo == "assinatura" and valor.startswith("sk-ant-api"):
        raise HTTPException(422, "isso é uma chave da API; escolha Chave da API")
    assinatura = pedido.modo == "assinatura"
    candidata = get_settings().model_copy(
        update={
            "llm_provider": "agent_sdk" if assinatura else "api",
            "claude_code_oauth_token": SecretStr(valor) if assinatura else None,
            "anthropic_api_key": None if assinatura else SecretStr(valor),
        }
    )
    try:
        await testar_llm(candidata)
    except ErroLLM as exc:
        raise HTTPException(422, f"o Claude não aceitou a credencial: {exc}") from exc
    gravar_env(
        caminho,
        {
            "LLM_PROVIDER": "agent_sdk" if assinatura else "api",
            "CLAUDE_CODE_OAUTH_TOKEN": valor if assinatura else "",
            "ANTHROPIC_API_KEY": "" if assinatura else valor,
        },
    )
    recarregar_do_arquivo()
    chat = getattr(request.app.state, "chat", None)
    if chat is not None:
        chat.trocar_llm()
    return _estado()


@router.post("/testar")
async def testar(x_admin_token: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    recarregar_do_arquivo()
    settings = get_settings()
    if _credencial(settings) is None:
        raise HTTPException(409, "nenhuma credencial do Claude configurada")
    try:
        await testar_llm(settings)
    except ErroLLM as exc:
        raise HTTPException(422, f"o Claude não respondeu: {exc}") from exc
    return {"ok": True}


@router.post("/coleta")
def salvar_coleta(
    pedido: PedidoColeta, x_admin_token: Annotated[str | None, Header()] = None
) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    gravar_env(_exigir_editavel(), {"COLETOR_HORA": str(pedido.hora)})
    return _estado()


@router.post("/abrir-login")
def abrir_login(x_admin_token: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    """Abre, numa janela do Windows, o login do Claude que gera o token da assinatura."""
    _exigir_token(x_admin_token)
    _exigir_editavel()
    cli = _cli_claude()
    if sys.platform != "win32" or cli is None:
        raise HTTPException(409, "o login do Claude só abre no ChatRT instalado no Windows")
    # cmd /k: a janela fica aberta depois do login, com o token na tela para copiar
    subprocess.Popen(f'cmd.exe /k ""{cli}" setup-token"', creationflags=_NOVA_JANELA)  # noqa: S603
    return {"ok": True}


@router.post("/atualizar")
def atualizar(x_admin_token: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    """Abre o atualizador numa janela própria. Ele desliga o ChatRT, troca o código e religa."""
    _exigir_token(x_admin_token)
    raiz = _exigir_editavel().parent
    script = _script_chatrt(raiz)
    if sys.platform != "win32" or script is None:
        raise HTTPException(409, "o atualizador só existe no ChatRT instalado no Windows")
    # `start` desliga a janela nova da API: o atualizador encerra a API (taskkill /T) e precisa
    # sobreviver a isso
    subprocess.Popen(  # noqa: S603
        f'cmd.exe /c start "ChatRT - Atualizar" powershell.exe -NoProfile -ExecutionPolicy Bypass '
        f'-File "{script}" atualizar -Pausar -Religar',
        creationflags=_NOVA_JANELA,
        cwd=raiz,  # fora da pasta app: o atualizador a apaga, e uma janela aberta nela a trava
    )
    return {"ok": True}
