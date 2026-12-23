<#
.SYNOPSIS
  Controle do ChatRT instalado: iniciar, abrir, parar, status, backup, coletar, atualizar, configurar.

.EXAMPLE
  chatrt.ps1 abrir        # sobe tudo e abre o navegador (é o que o atalho "ChatRT" faz)
  chatrt.ps1 parar        # desliga tudo e libera a memória
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('iniciar', 'abrir', 'parar', 'status', 'backup', 'coletar', 'atualizar', 'configurar', 'atalhos', 'desinstalar')]
    [string]$Comando = 'abrir',
    [string]$Raiz = '',
    [ValidateSet('', 'assinatura', 'api', 'depois')][string]$Modo = '',
    [string]$Segredo = '',
    [switch]$SemNavegador,
    [switch]$Sim,
    [string]$Fonte = '',   # atualizar: pasta local com os arquivos da release (testes), no lugar do GitHub
    [switch]$Pausar,       # espera Enter no fim (atalho "ChatRT - Atualizar", que abre uma janela)
    [switch]$Religar       # atualizar: liga o ChatRT de novo no fim (botão da tela Configurações)
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comum.ps1')
if (-not $Raiz) { $Raiz = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }
Initialize-Caminhos $Raiz

function Show-Erro([string]$Msg) {
    Write-Host $Msg -ForegroundColor Red
    try { Add-Type -AssemblyName PresentationFramework; [void][Windows.MessageBox]::Show($Msg, 'ChatRT', 'OK', 'Error') } catch { }
}

function Get-Config {
    if (-not (Test-Path $P.Env)) { throw "ChatRT não instalado em $Raiz (falta o .env). Rode o instalador." }
    return (Import-EnvFile $P.Env)
}

function Invoke-Iniciar([bool]$AbrirNavegador) {
    $cfg = Get-Config
    $apiPorta = $cfg['API_PORTA']; $webPorta = $cfg['WEB_PORTA']
    $semCredencial = (-not $cfg.Contains('CLAUDE_CODE_OAUTH_TOKEN') -or -not $cfg['CLAUDE_CODE_OAUTH_TOKEN']) -and
        (-not $cfg.Contains('ANTHROPIC_API_KEY') -or -not $cfg['ANTHROPIC_API_KEY'])
    if ($semCredencial) {
        Write-Aviso 'Sem credencial do Claude: o chat não vai responder. Configure na tela Configurações do ChatRT.'
    }
    Write-Host 'Iniciando o ChatRT...'
    Start-Postgres

    $env:PYTHONUTF8 = '1'
    $env:CHATRT_ENV_FILE = $P.Env   # a tela Configurações grava a credencial e a hora da coleta aqui
    $env:API_URL = "http://127.0.0.1:$apiPorta"
    Start-Servico 'api' $P.Python @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', $apiPorta, '--log-level', 'warning', '--no-access-log') (Join-Path $P.App 'api')
    Start-Servico 'coletor' $P.Python @('-m', 'chatrt_ingest', 'agendador', '--hora', $cfg['COLETOR_HORA']) $P.Coletor
    $env:PORT = $webPorta; $env:HOSTNAME = '127.0.0.1'; $env:NODE_ENV = 'production'; $env:NEXT_TELEMETRY_DISABLED = '1'
    Start-Servico 'web' $P.Node @('server.js') (Join-Path $P.App 'web')

    if (-not (Wait-Http "http://127.0.0.1:$apiPorta/health/ready" 90)) {
        throw "A API não ficou pronta. Veja $($P.Logs)\api.log.err"
    }
    if (-not (Wait-Http "http://127.0.0.1:$webPorta/" 60)) {
        throw "A interface web não subiu. Veja $($P.Logs)\web.log.err"
    }
    $url = "http://localhost:$webPorta"
    Write-Host "ChatRT no ar: $url" -ForegroundColor Green
    # sem credencial, abre direto na tela Configurações (o chat não responde sem ela)
    if ($AbrirNavegador) { Start-Process $(if ($semCredencial) { "$url/configuracoes" } else { $url }) }
}

function Invoke-Backup {
    $cfg = Get-Config
    if (-not (Test-PostgresNoAr)) { return }
    $env:PGPASSWORD = $cfg['PG_SENHA']; $env:PGHOST = '127.0.0.1'; $env:PGPORT = $cfg['PG_PORTA']; $env:PGUSER = 'chatrt'
    New-Item -ItemType Directory -Force $P.Backups | Out-Null
    $arq = Join-Path $P.Backups ("chatrt-{0:yyyyMMdd-HHmm}.dump" -f (Get-Date))
    Invoke-Pg 'pg_dump' @('-Fc', '-f', "$arq.tmp", 'chatrt')
    Move-Item "$arq.tmp" $arq
    Get-ChildItem $P.Backups -Filter 'chatrt-*.dump' | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-7) } | Remove-Item -Force
    Write-Host ("backup: {0} ({1:N0} MB)" -f $arq, ((Get-Item $arq).Length / 1MB))
}

function Invoke-Parar {
    foreach ($s in 'web', 'coletor', 'api') { Stop-Servico $s }
    # um backup por dia, ao desligar (restaurar: pg_restore -d chatrt --clean <arquivo>)
    try {
        $ultimo = Get-ChildItem $P.Backups -Filter 'chatrt-*.dump' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
        if (-not $ultimo -or $ultimo.LastWriteTime -lt (Get-Date).AddHours(-24)) { Invoke-Backup }
    } catch { Write-Aviso "backup falhou: $($_.Exception.Message)" }
    Stop-Postgres
    Write-Host 'ChatRT parado.'
}

function Invoke-Status {
    $total = 0
    foreach ($s in 'api', 'web', 'coletor') {
        $id = Get-ServicoPid $s
        if ($id) {
            $mem = (Get-CimInstance Win32_Process -Filter "ParentProcessId=$id" -ErrorAction SilentlyContinue | Measure-Object WorkingSetSize -Sum).Sum
            $mb = [math]::Round(((Get-Process -Id $id).WorkingSet64 + $mem) / 1MB)
            $total += $mb
            "{0,-8} no ar (pid {1}) {2} MB" -f $s, $id, $mb
        } else { "{0,-8} parado" -f $s }
    }
    $pg = Get-Process postgres -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$($P.Runtime)*" }
    if ($pg) { $mb = [math]::Round(($pg | Measure-Object WorkingSet64 -Sum).Sum / 1MB); $total += $mb; "postgres no ar {0} MB" -f $mb } else { 'postgres parado' }
    "total aproximado: $total MB"
}

function Invoke-Configurar {
    $modo = $Modo
    if (-not $modo) {
        Write-Host ''
        Write-Host 'Como o ChatRT acessa o Claude?'
        Write-Host '  1) Assinatura do Claude Code (Pro/Max) — uso pessoal, sem custo por pergunta'
        Write-Host '  2) Chave da API da Anthropic — cobrada por uso; usa menos memória e mostra a resposta aos poucos'
        Write-Host '  3) Configurar depois'
        $r = Read-Host 'Escolha 1, 2 ou 3'
        $modo = switch ($r) { '1' { 'assinatura' } '2' { 'api' } default { 'depois' } }
    }
    if ($modo -eq 'depois') {
        Write-Aviso 'Sem credencial o chat não responde. Configure na tela Configurações do ChatRT.'
        return
    }
    $valor = $Segredo
    if ($modo -eq 'assinatura') {
        if (-not $valor) {
            $cli = Join-Path $P.Venv 'Lib\site-packages\claude_agent_sdk\_bundled\claude.exe'
            Write-Host ''
            Write-Host 'Vai abrir o navegador para você entrar na sua conta do Claude.'
            Write-Host 'No fim aparece um token (começa com sk-ant-). Copie-o e cole aqui.'
            Write-Host ''
            if (Test-Path $cli) { & $cli setup-token } else { Write-Aviso "CLI do Claude não encontrado; rode 'claude setup-token' em outro terminal." }
            $sec = Read-Host 'Cole o token' -AsSecureString
            $valor = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
        }
        $valor = $valor.Trim()
        if (-not $valor) { Write-Aviso 'Nada informado; configure depois.'; return }
        Set-EnvValor $P.Env 'LLM_PROVIDER' 'agent_sdk'
        Set-EnvValor $P.Env 'CLAUDE_CODE_OAUTH_TOKEN' $valor
        Set-EnvValor $P.Env 'ANTHROPIC_API_KEY' ''
    } else {
        if (-not $valor) {
            $sec = Read-Host 'Cole a chave da API (sk-ant-api...)' -AsSecureString
            $valor = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
        }
        $valor = $valor.Trim()
        if (-not $valor) { Write-Aviso 'Nada informado; configure depois.'; return }
        Set-EnvValor $P.Env 'LLM_PROVIDER' 'api'
        Set-EnvValor $P.Env 'ANTHROPIC_API_KEY' $valor
        Set-EnvValor $P.Env 'CLAUDE_CODE_OAUTH_TOKEN' ''
    }
    Protect-Arquivo $P.Env
    Write-Ok 'credencial salva (só o seu usuário do Windows lê o arquivo).'
    if (Get-ServicoPid 'api') { Write-Host 'Reinicie o ChatRT para valer: chatrt.ps1 parar; chatrt.ps1 abrir' }
}

function Invoke-Atualizar {
    # O instalar.ps1 desta pasta não troca o próprio código (ele roda de dentro dela). O bootstrap
    # baixa o pacote novo, desliga o ChatRT, troca a pasta app e roda o instalar.ps1 novo com -Atualizar.
    $dl = Join-Path $Raiz 'download'
    New-Item -ItemType Directory -Force $dl | Out-Null
    $boot = Join-Path $dl 'atualizar.ps1'
    $baixou = $false
    if ($Fonte) {
        Copy-Item (Join-Path $Fonte 'instalar.ps1') $boot -Force; $baixou = $true
    } else {
        # o bootstrap mais novo da release; sem internet aqui, o download do pacote também falharia
        & curl.exe -L --fail --silent --retry 3 -o $boot 'https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download/instalar.ps1'
        $baixou = ($LASTEXITCODE -eq 0)
    }
    if (-not $baixou) { Copy-Item (Join-Path $PSScriptRoot 'bootstrap.ps1') $boot -Force }
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $boot, '-Raiz', $Raiz, '-Atualizar')
    if ($Fonte) { $a += @('-Fonte', $Fonte) }
    Push-Location $Raiz  # fora da pasta app, que o bootstrap apaga e recria
    try { & $ps @a; $rc = $LASTEXITCODE } finally { Pop-Location }
    if ($rc -ne 0) { throw "A atualização terminou com erro (código $rc)." }
    Write-Host ''
    Write-Host 'ChatRT atualizado. Abra pelo atalho "ChatRT".' -ForegroundColor Green
}

function Invoke-Atalhos {
    $sh = New-Object -ComObject WScript.Shell
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $script = Join-Path $PSScriptRoot 'chatrt.ps1'
    $pastaMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\ChatRT'
    New-Item -ItemType Directory -Force $pastaMenu | Out-Null
    $defs = @(
        @{ Nome = 'ChatRT'; Cmd = 'abrir'; Desc = 'Abre o ChatRT (liga tudo e abre o navegador)'; Janela = 7 },
        @{ Nome = 'ChatRT - Parar'; Cmd = 'parar'; Desc = 'Desliga o ChatRT e libera a memória'; Janela = 7 },
        @{ Nome = 'ChatRT - Atualizar'; Cmd = 'atualizar -Pausar'; Desc = 'Atualiza o ChatRT para a versão mais nova (mantém os dados)'; Janela = 1 }
    )
    $locais = @($pastaMenu, [Environment]::GetFolderPath('Desktop'))
    foreach ($d in $defs) {
        foreach ($pasta in $locais) {
            if ($d.Cmd -ne 'abrir' -and $pasta -ne $pastaMenu) { continue }  # área de trabalho: só o "ChatRT"
            $lnk = $sh.CreateShortcut((Join-Path $pasta "$($d.Nome).lnk"))
            $lnk.TargetPath = $ps
            $oculta = if ($d.Janela -eq 7) { '-WindowStyle Hidden ' } else { '' }  # atualizar mostra o progresso
            $lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass $oculta-File `"$script`" $($d.Cmd) -Raiz `"$Raiz`""
            $lnk.WorkingDirectory = $Raiz
            $lnk.Description = $d.Desc
            $lnk.WindowStyle = $d.Janela
            $lnk.Save()
        }
    }
    Write-Ok 'atalhos criados (área de trabalho e menu Iniciar)'
}

try {
    switch ($Comando) {
        'iniciar' { Invoke-Iniciar $false }
        'abrir' {
            if ((Get-ServicoPid 'web') -and (Get-ServicoPid 'api')) {
                $cfg = Get-Config; Start-Process "http://localhost:$($cfg['WEB_PORTA'])"
            } else { Invoke-Iniciar (-not $SemNavegador) }
        }
        'parar' { Invoke-Parar }
        'status' { Invoke-Status }
        'backup' { Start-Postgres; Invoke-Backup }
        'coletar' {
            $cfg = Get-Config; Start-Postgres
            Push-Location $P.Coletor
            try { & $P.Python -m chatrt_ingest coletar --origem manual } finally { Pop-Location }
        }
        'atualizar' {
            $ok = $false
            try {
                Invoke-Atualizar
                $ok = $true
                if ($Religar) {
                    # o script novo, que acabou de ser instalado
                    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
                    & $ps -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Raiz 'app\instalador\chatrt.ps1') iniciar
                }
            } finally {
                if ($ok -and $Religar) { Start-Sleep -Seconds 5 }
                elseif ($Pausar) { Read-Host 'Pressione Enter para fechar' | Out-Null }
            }
        }
        'configurar' { Invoke-Configurar }
        'atalhos' { Invoke-Atalhos }
        'desinstalar' {
            if (-not $Sim) {
                $r = Read-Host "Apagar o ChatRT e TODOS os dados (banco, conversas, backups) em $Raiz ? Digite SIM"
                if ($r -ne 'SIM') { Write-Host 'Cancelado.'; return }
            }
            Invoke-Parar
            Remove-Item (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\ChatRT') -Recurse -Force -ErrorAction SilentlyContinue
            Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'ChatRT.lnk') -Force -ErrorAction SilentlyContinue
            # a pasta não pode se apagar enquanto este script roda de dentro dela: adia para um cmd à parte
            Start-Process cmd.exe -WindowStyle Hidden -ArgumentList '/c', "ping 127.0.0.1 -n 4 >nul & rmdir /s /q `"$Raiz`""
            Write-Host 'ChatRT removido.'
        }
    }
} catch {
    if ($Comando -in 'abrir', 'iniciar') { Show-Erro "Não foi possível iniciar o ChatRT:`n$($_.Exception.Message)" } else { throw }
}
