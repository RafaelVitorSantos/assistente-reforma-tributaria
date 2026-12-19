# Funções comuns do instalador e do controle (chatrt.ps1). Windows PowerShell 5.1+.
# ADR 0025: sem Docker; Python (uv), Node, PostgreSQL e o modelo ficam numa pasta só, por usuário.

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

# Versões fixas dos componentes de terceiros baixados pelo instalador.
$script:UV_VERSAO = '0.9.0'
$script:NODE_VERSAO = '24.11.1'
$script:PG_PORTA_PADRAO = 54333
$script:API_PORTA_PADRAO = 8000
$script:WEB_PORTA_PADRAO = 3001
$script:REPO = 'RafaelVitorSantos/assistente-reforma-tributaria'

function Initialize-Caminhos([string]$Raiz) {
    $script:P = @{
        Raiz     = $Raiz
        App      = Join-Path $Raiz 'app'
        Runtime  = Join-Path $Raiz 'runtime'
        Venv     = Join-Path $Raiz 'runtime\venv'
        Uv       = Join-Path $Raiz 'runtime\uv\uv.exe'
        Node     = Join-Path $Raiz 'runtime\node\node.exe'
        PgBin    = Join-Path $Raiz 'runtime\pgsql\bin'
        PgDados  = Join-Path $Raiz 'dados\pg'
        Modelo   = Join-Path $Raiz 'dados\modelo'
        Coletor  = Join-Path $Raiz 'dados\coletor'
        Backups  = Join-Path $Raiz 'backups'
        Logs     = Join-Path $Raiz 'logs'
        Run      = Join-Path $Raiz 'run'
        Env      = Join-Path $Raiz '.env'
        Estado   = Join-Path $Raiz 'instalado.json'
    }
    $script:P.Python = Join-Path $script:P.Venv 'Scripts\python.exe'
}

function Write-Passo([string]$Texto) { Write-Host ''; Write-Host "==> $Texto" -ForegroundColor Cyan }
function Write-Ok([string]$Texto) { Write-Host "    $Texto" -ForegroundColor Green }
function Write-Aviso([string]$Texto) { Write-Host "    AVISO: $Texto" -ForegroundColor Yellow }

# ---------- .env ----------
function Read-EnvFile([string]$Caminho) {
    $h = [ordered]@{}
    if (-not (Test-Path $Caminho)) { return $h }
    foreach ($linha in Get-Content -LiteralPath $Caminho -Encoding UTF8) {
        if ($linha -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') { $h[$Matches[1]] = $Matches[2].Trim() }
    }
    return $h
}

function Set-EnvValor([string]$Caminho, [string]$Chave, [string]$Valor) {
    $linhas = @()
    if (Test-Path $Caminho) { $linhas = @(Get-Content -LiteralPath $Caminho -Encoding UTF8) }
    $achou = $false
    $novas = foreach ($l in $linhas) {
        if ($l -match "^\s*$([regex]::Escape($Chave))\s*=") { $achou = $true; "$Chave=$Valor" } else { $l }
    }
    if (-not $achou) { $novas = @($novas) + "$Chave=$Valor" }
    [IO.File]::WriteAllLines($Caminho, [string[]]@($novas), (New-Object Text.UTF8Encoding($false)))
}

function Import-EnvFile([string]$Caminho) {
    $h = Read-EnvFile $Caminho
    foreach ($k in $h.Keys) { Set-Item -Path "Env:$k" -Value $h[$k] }
    return $h
}

function Protect-Arquivo([string]$Caminho) {
    # só o próprio usuário lê (o .env guarda o token do Claude e a senha do banco)
    & icacls.exe $Caminho /inheritance:r /grant:r "$($env:USERNAME):(F)" | Out-Null
}

function New-Segredo([int]$Bytes = 18) {
    $b = New-Object byte[] $Bytes
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($b)
    return ([Convert]::ToBase64String($b)).Replace('+', 'A').Replace('/', 'B').Replace('=', '')
}

# ---------- rede ----------
function Test-PortaLivre([int]$Porta) {
    # Qualquer escuta na porta (inclusive 0.0.0.0, como a do Docker) torna a porta ocupada: o Windows
    # deixa um segundo programa escutar em 127.0.0.1 na mesma porta, e a conexão iria para o errado.
    $ocupadas = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    foreach ($e in $ocupadas) { if ($e.Port -eq $Porta) { return $false } }
    return $true
}

function Find-PortaLivre([int]$Inicial) {
    for ($p = $Inicial; $p -lt $Inicial + 50; $p++) { if (Test-PortaLivre $p) { return $p } }
    throw "Nenhuma porta livre a partir de $Inicial."
}

function Wait-Http([string]$Url, [int]$TimeoutS = 90) {
    $fim = (Get-Date).AddSeconds($TimeoutS)
    while ((Get-Date) -lt $fim) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -lt 400) { return $true }
        } catch { Start-Sleep -Milliseconds 700 }
    }
    return $false
}

function Save-Download([string]$Url, [string]$Destino) {
    # curl.exe (vem no Windows 10+): retoma download interrompido (-C -) e mostra o progresso
    $dir = Split-Path $Destino
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
    # a barra de progresso sai no stderr: com 'Stop' viraria erro; só o código de saída vale
    $ea = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & curl.exe -L --fail --retry 4 --retry-delay 3 -C - --progress-bar -o $Destino $Url
    $rc = $LASTEXITCODE; $ErrorActionPreference = $ea
    if ($rc -ne 0) { throw "Falha ao baixar $Url (curl código $rc)." }
}

function Test-Sha256([string]$Arquivo, [string]$Esperado) {
    $real = (Get-FileHash -LiteralPath $Arquivo -Algorithm SHA256).Hash
    if ($real -ne $Esperado.ToUpper()) {
        throw "Arquivo corrompido ou adulterado: $(Split-Path $Arquivo -Leaf) (SHA-256 $real, esperado $Esperado)."
    }
}

function Expand-Zip([string]$Zip, [string]$Destino) {
    if (-not (Test-Path $Destino)) { New-Item -ItemType Directory -Force $Destino | Out-Null }
    & tar.exe -xf $Zip -C $Destino
    if ($LASTEXITCODE -ne 0) { throw "Falha ao extrair $Zip." }
}

# ---------- processos ----------
function Get-PidArquivo([string]$Nome) { Join-Path $script:P.Run "$Nome.pid" }

function Get-ServicoPid([string]$Nome) {
    $f = Get-PidArquivo $Nome
    if (-not (Test-Path $f)) { return $null }
    $id = [int](Get-Content $f -ErrorAction SilentlyContinue | Select-Object -First 1)
    $proc = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($proc) { return $id }
    Remove-Item $f -Force -ErrorAction SilentlyContinue
    return $null
}

function Start-Servico([string]$Nome, [string]$Exe, [string[]]$Argumentos, [string]$Pasta) {
    if (Get-ServicoPid $Nome) { return }
    if (-not (Test-Path $script:P.Run)) { New-Item -ItemType Directory -Force $script:P.Run | Out-Null }
    if (-not (Test-Path $script:P.Logs)) { New-Item -ItemType Directory -Force $script:P.Logs | Out-Null }
    $log = Join-Path $script:P.Logs "$Nome.log"
    if ((Test-Path $log) -and (Get-Item $log).Length -gt 5MB) { Move-Item $log "$log.antigo" -Force }
    $proc = Start-Process -FilePath $Exe -ArgumentList $Argumentos -WorkingDirectory $Pasta -WindowStyle Hidden `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err" -PassThru
    Set-Content -LiteralPath (Get-PidArquivo $Nome) -Value $proc.Id
}

function Stop-Servico([string]$Nome) {
    $id = Get-ServicoPid $Nome
    if ($id) { & taskkill.exe /PID $id /T /F | Out-Null }
    Remove-Item (Get-PidArquivo $Nome) -Force -ErrorAction SilentlyContinue
}

# ---------- PostgreSQL ----------
function Invoke-Pg([string]$Programa, [string[]]$Argumentos) {
    $exe = Join-Path $script:P.PgBin "$Programa.exe"
    & $exe @Argumentos
    if ($LASTEXITCODE -ne 0) { throw "$Programa terminou com código $LASTEXITCODE." }
}

function Test-PostgresNoAr {
    $exe = Join-Path $script:P.PgBin 'pg_ctl.exe'
    & $exe status -D $script:P.PgDados *> $null
    return ($LASTEXITCODE -eq 0)
}

function Start-Postgres {
    if (Test-PostgresNoAr) { return }
    if (-not (Test-Path $script:P.Logs)) { New-Item -ItemType Directory -Force $script:P.Logs | Out-Null }
    $log = Join-Path $script:P.Logs 'postgres.log'
    # Start-Process -Wait esperaria também o servidor (filho do pg_ctl) terminar: espera só o pg_ctl
    $p = Start-Process -FilePath (Join-Path $script:P.PgBin 'pg_ctl.exe') -WindowStyle Hidden -PassThru `
        -ArgumentList @('start', '-D', "`"$($script:P.PgDados)`"", '-w', '-t', '60', '-l', "`"$log`"") `
        -RedirectStandardOutput (Join-Path $script:P.Logs 'pg_ctl.out') -RedirectStandardError (Join-Path $script:P.Logs 'pg_ctl.err')
    $null = $p.Handle  # sem isto o PowerShell 5.1 perde o ExitCode de um -PassThru
    if (-not $p.WaitForExit(90000)) { throw "O PostgreSQL demorou demais para iniciar. Veja $log" }
    if ($p.ExitCode -ne 0) { throw "O PostgreSQL não iniciou. Veja $log" }
}

function Stop-Postgres {
    if (-not (Test-PostgresNoAr)) { return }
    $p = Start-Process -FilePath (Join-Path $script:P.PgBin 'pg_ctl.exe') -WindowStyle Hidden -PassThru `
        -ArgumentList @('stop', '-D', "`"$($script:P.PgDados)`"", '-m', 'fast', '-w', '-t', '60') `
        -RedirectStandardOutput (Join-Path $script:P.Logs 'pg_ctl.out') -RedirectStandardError (Join-Path $script:P.Logs 'pg_ctl.err')
    [void]$p.WaitForExit(90000)
}

# Parâmetros de memória do PostgreSQL para notebook fraco (ADR 0025). O padrão do pacote usa ~400 MB.
$script:PG_CONF = @'

# --- ChatRT: perfil leve ---
listen_addresses = '127.0.0.1'
max_connections = 30
shared_buffers = 96MB
effective_cache_size = 768MB
work_mem = 8MB
maintenance_work_mem = 96MB
wal_buffers = 4MB
max_wal_size = 512MB
min_wal_size = 64MB
checkpoint_timeout = 15min
synchronous_commit = off
jit = off
max_worker_processes = 4
max_parallel_workers = 2
max_parallel_workers_per_gather = 1
autovacuum_max_workers = 2
autovacuum_work_mem = 64MB
log_min_messages = warning
log_timezone = 'America/Sao_Paulo'
timezone = 'America/Sao_Paulo'
'@
