<#
.SYNOPSIS
  Instala o ChatRT do zero, sem Docker, numa pasta do usuário (padrão: %LOCALAPPDATA%\ChatRT).

.DESCRIPTION
  Baixa e configura: Python (uv), Node, PostgreSQL com pgvector, o modelo de embeddings (int8) e o
  corpus já indexado. Pede a credencial do Claude. Cria atalhos "ChatRT" e "ChatRT - Parar".
  Pode ser rodado de novo: pula o que já está pronto (e retoma downloads interrompidos).

  Uso normal (uma linha, no PowerShell; baixa o bootstrap.ps1, publicado na release como instalar.ps1):
    irm https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download/instalar.ps1 | iex

.PARAMETER Raiz       Pasta de instalação.
.PARAMETER Fonte      Pasta local com os arquivos da release (chatrt-*.zip, chatrt-corpus.dump,
                      SHA256SUMS.txt) no lugar do GitHub. Usada em testes e instalação offline.
.PARAMETER Atualizar  Só atualiza o código e o site (mantém banco, modelo e credenciais).
.PARAMETER Credencial 'assinatura' | 'api' | 'depois'. Sem isto, a credencial é configurada depois, na tela Configurações.
#>
[CmdletBinding()]
param(
    [string]$Raiz = (Join-Path $env:LOCALAPPDATA 'ChatRT'),
    [string]$Fonte = '',
    [switch]$Atualizar,
    [ValidateSet('', 'assinatura', 'api', 'depois')][string]$Credencial = '',
    [string]$Segredo = '',
    [switch]$SemAtalhos
)

Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

$RepoGh = 'RafaelVitorSantos/assistente-reforma-tributaria'
$BaseRelease = "https://github.com/$RepoGh/releases/latest/download"
$Baixados = Join-Path $Raiz 'download'

# ---------------------------------------------------------------- bootstrap
# O instalador pode vir sozinho (irm | iex). Os demais scripts estão no chatrt-app.zip da release.
function Test-Hash([string]$Arquivo, [string]$Esperado) {
    return (Test-Path $Arquivo) -and ((Get-FileHash -LiteralPath $Arquivo -Algorithm SHA256).Hash -eq $Esperado.ToUpper())
}

function Invoke-Curl([string]$Nome, [string]$Dest, [bool]$Retomar) {
    $a = @('-L', '--fail', '--retry', '4', '--retry-delay', '3', '--progress-bar', '-o', $Dest)
    if ($Retomar) { $a += @('-C', '-') }
    $ea = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & curl.exe @a "$BaseRelease/$Nome"
    $rc = $LASTEXITCODE; $ErrorActionPreference = $ea
    if ($rc -ne 0) { throw "Falha ao baixar $Nome da release ($BaseRelease)." }
}

# Com o hash esperado: reaproveita o arquivo já baixado se ele confere, e retoma um download
# interrompido (.part). Uma sobra de outra versão não confere: apaga e baixa de novo do zero.
# Sem hash (o SHA256SUMS.txt): sempre baixa de novo.
function Get-Arquivo([string]$Nome, [string]$Hash = '') {
    $dest = Join-Path $Baixados $Nome
    if (-not (Test-Path $Baixados)) { New-Item -ItemType Directory -Force $Baixados | Out-Null }
    if ($Fonte) {
        $origem = Join-Path $Fonte $Nome
        if (-not (Test-Path $origem)) { throw "Não achei $Nome em $Fonte." }
        Copy-Item $origem $dest -Force
        return $dest
    }
    if ($Hash -and (Test-Hash $dest $Hash)) { return $dest }
    Remove-Item $dest -Force -ErrorAction SilentlyContinue
    if (-not $Hash) { Invoke-Curl $Nome $dest $false; return $dest }
    $parte = "$dest.part"
    Invoke-Curl $Nome $parte $true
    if (-not (Test-Hash $parte $Hash)) {
        Remove-Item $parte -Force
        Invoke-Curl $Nome $parte $false
    }
    Move-Item $parte $dest -Force
    return $dest
}

function Get-Sums {
    $f = Get-Arquivo 'SHA256SUMS.txt'
    $h = @{}
    foreach ($l in Get-Content $f) { if ($l -match '^([0-9a-fA-F]{64})\s+\*?(.+)$') { $h[$Matches[2].Trim()] = $Matches[1] } }
    return $h
}

if (-not (Test-Path $Raiz)) { New-Item -ItemType Directory -Force $Raiz | Out-Null }
Write-Host "ChatRT — instalação em $Raiz" -ForegroundColor Cyan

$comum = Join-Path $PSScriptRoot 'comum.ps1'
. $comum
Initialize-Caminhos $Raiz
$Sums = Get-Sums

function Get-Texto([string]$Url) {
    $ea = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $t = (& curl.exe -sSL --fail --retry 3 $Url) -join "`n"
    $rc = $LASTEXITCODE; $ErrorActionPreference = $ea
    if ($rc -ne 0) { throw "Falha ao baixar $Url" }
    return $t
}

function Get-ArquivoVerificado([string]$Nome) {
    if (-not $Sums.ContainsKey($Nome)) { throw "SHA256SUMS.txt não lista $Nome." }
    $f = Get-Arquivo $Nome $Sums[$Nome]
    Write-Host "    verificando $Nome ..."
    Test-Sha256 $f $Sums[$Nome]
    return $f
}

# ---------------------------------------------------------------- verificações
Write-Passo 'Verificando o computador'
if ([Environment]::OSVersion.Version.Major -lt 10) { throw 'Precisa do Windows 10 ou mais novo.' }
if (-not [Environment]::Is64BitOperatingSystem) { throw 'Precisa de Windows de 64 bits.' }
$disco = Get-PSDrive -Name ((Split-Path $Raiz -Qualifier).TrimEnd(':'))
$livreGb = [math]::Round($disco.Free / 1GB, 1)
Write-Ok "espaço livre: $livreGb GB (precisa de ~6 GB)"
if ($livreGb -lt 6 -and -not $Atualizar) { throw 'Espaço em disco insuficiente (mínimo 6 GB livres).' }
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Write-Ok "memória: $ramGb GB"
if ($ramGb -lt 4) { Write-Aviso 'Menos de 4 GB de RAM: vai funcionar, mas a primeira pergunta de cada sessão demora mais.' }

$chatrt = Join-Path $P.App 'instalador\chatrt.ps1'
if (Test-Path $P.Estado) {
    try { & $chatrt parar -Raiz $Raiz 2>$null | Out-Null } catch { }
}

# ---------------------------------------------------------------- código e site
Write-Passo 'Código do aplicativo e interface web'
$daPropriaPasta = (Test-Path $P.App) -and ((Resolve-Path (Join-Path $PSScriptRoot '..')).Path -eq (Resolve-Path $P.App).Path)
if ($daPropriaPasta) { Write-Ok 'código já extraído' } elseif (Test-Path (Join-Path $P.App '.git')) { Write-Ok 'pasta de desenvolvimento: código mantido' } else {
    $zipApp = Get-ArquivoVerificado 'chatrt-app.zip'
    $tmp = Join-Path $Raiz 'app.novo'
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Zip $zipApp $tmp
    if (Test-Path $P.App) {
        Remove-Item $P.App -Recurse -Force
    }
    Move-Item $tmp $P.App
}
$zipWeb = Get-ArquivoVerificado 'chatrt-web.zip'
$webDir = Join-Path $P.App 'web'
if (Test-Path $webDir) { Remove-Item $webDir -Recurse -Force }
Expand-Zip $zipWeb $webDir
Write-Ok 'ok'

function Copy-CacheNt {
    # leitura já feita dos PDFs das NTs (vem no chatrt-app.zip): a primeira coleta não relê tudo.
    # O nome é o hash do PDF + versão do parser: copiar por cima nunca troca um conteúdo por outro.
    $origem = Join-Path $P.App 'cache\nt'
    if (-not (Test-Path $origem)) { return }
    $destino = Join-Path $P.Coletor 'data\cache\nt'
    New-Item -ItemType Directory -Force $destino | Out-Null
    Copy-Item (Join-Path $origem '*.json') $destino -Force
}

if ($Atualizar -and (Test-Path $P.Python)) {
    Copy-CacheNt
    Write-Passo 'Dependências Python'
    & $P.Uv pip install --python $P.Python -e (Join-Path $P.App 'api') -e (Join-Path $P.App 'ingest') --quiet
    if ($LASTEXITCODE) { throw 'Falha ao atualizar as dependências Python.' }
    Import-EnvFile $P.Env | Out-Null
    Start-Postgres
    Push-Location (Join-Path $P.App 'api'); try { & $P.Python -m alembic upgrade head } finally { Pop-Location }
    if ($LASTEXITCODE) { throw 'alembic falhou.' }
    # instalações antigas ganham os atalhos novos (ex.: "ChatRT - Atualizar")
    if (-not $SemAtalhos) { & $chatrt atalhos -Raiz $Raiz }
    $estado = Get-Content $P.Estado -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json
    # [string]: no PowerShell 5.1 o Get-Content anexa propriedades (PSPath...) que o ConvertTo-Json grava
    $versao = [string](Get-Content (Join-Path $P.App 'VERSAO') -ErrorAction SilentlyContinue | Select-Object -First 1)
    @{ versao = $versao; instalado_em = $(if ($estado) { $estado.instalado_em } else { $null }); atualizado_em = (Get-Date).ToString('s') } |
        ConvertTo-Json | Set-Content $P.Estado -Encoding UTF8
    Write-Passo "Atualizado ($versao)"
    exit 0
}

# ---------------------------------------------------------------- Python (uv)
Write-Passo 'Python 3.12 (via uv)'
if (-not (Test-Path $P.Uv)) {
    $zipUv = Join-Path $Baixados "uv-$UV_VERSAO.zip"
    $urlUv = "https://github.com/astral-sh/uv/releases/download/$UV_VERSAO/uv-x86_64-pc-windows-msvc.zip"
    Save-Download $urlUv $zipUv
    $shaUv = ((Get-Texto "$urlUv.sha256") -split '\s+')[0]
    Test-Sha256 $zipUv $shaUv
    Expand-Zip $zipUv (Split-Path $P.Uv)
    if (-not (Test-Path $P.Uv)) { # o zip do uv traz uv.exe numa subpasta em algumas versões
        $achado = Get-ChildItem (Split-Path $P.Uv) -Recurse -Filter uv.exe | Select-Object -First 1
        Move-Item $achado.FullName $P.Uv
    }
}
$env:UV_PYTHON_INSTALL_DIR = Join-Path $P.Runtime 'python'
$env:UV_CACHE_DIR = Join-Path $P.Runtime 'uv-cache'
$env:UV_PYTHON_PREFERENCE = 'only-managed'
if (-not (Test-Path $P.Python)) {
    & $P.Uv venv $P.Venv --python 3.12 --quiet
    if ($LASTEXITCODE) { throw 'Falha ao criar o ambiente Python.' }
}
Write-Host '    instalando dependências (alguns minutos na primeira vez)...'
& $P.Uv pip install --python $P.Python -e (Join-Path $P.App 'api') -e (Join-Path $P.App 'ingest') --quiet
if ($LASTEXITCODE) { throw 'Falha ao instalar as dependências Python.' }
Write-Ok 'ok'

# ---------------------------------------------------------------- Node
Write-Passo 'Node.js (só para a interface web)'
if (-not (Test-Path $P.Node)) {
    $nome = "node-v$NODE_VERSAO-win-x64"
    $zipNode = Join-Path $Baixados "$nome.zip"
    Save-Download "https://nodejs.org/dist/v$NODE_VERSAO/$nome.zip" $zipNode
    $sumsNode = Get-Texto "https://nodejs.org/dist/v$NODE_VERSAO/SHASUMS256.txt"
    $linha = ($sumsNode -split "`n" | Where-Object { $_ -match "$nome.zip" } | Select-Object -First 1)
    if (-not $linha) { throw 'SHASUMS256 do Node não lista o zip.' }
    Test-Sha256 $zipNode ($linha -split '\s+')[0]
    $tmpNode = Join-Path $P.Runtime 'node.tmp'
    if (Test-Path $tmpNode) { Remove-Item $tmpNode -Recurse -Force }
    Expand-Zip $zipNode $tmpNode
    Move-Item (Join-Path $tmpNode $nome) (Join-Path $P.Runtime 'node')
    Remove-Item $tmpNode -Recurse -Force
}
Write-Ok 'ok'

# ---------------------------------------------------------------- PostgreSQL
Write-Passo 'PostgreSQL com pgvector'
if (-not (Test-Path (Join-Path $P.PgBin 'postgres.exe'))) {
    $zipPg = Get-ArquivoVerificado 'chatrt-pgsql-win-x64.zip'
    Expand-Zip $zipPg $P.Runtime
}
$senhaBanco = ''
$portas = @{}
if (Test-Path $P.Env) { $envAtual = Read-EnvFile $P.Env } else { $envAtual = [ordered]@{} }
if ($envAtual.Contains('PG_SENHA')) {
    $senhaBanco = $envAtual['PG_SENHA']
    $portas.pg = [int]$envAtual['PG_PORTA']; $portas.api = [int]$envAtual['API_PORTA']; $portas.web = [int]$envAtual['WEB_PORTA']
} else {
    $senhaBanco = New-Segredo 18
    $portas.pg = Find-PortaLivre $PG_PORTA_PADRAO
    $portas.api = Find-PortaLivre $API_PORTA_PADRAO
    $portas.web = Find-PortaLivre $WEB_PORTA_PADRAO
}
foreach ($d in $P.Run, $P.Logs, $P.Backups, $P.Modelo, $P.Coletor, (Join-Path $P.Coletor 'docs\relatorios')) {
    New-Item -ItemType Directory -Force $d | Out-Null
}
Copy-CacheNt
$primeiraVez = -not (Test-Path (Join-Path $P.PgDados 'PG_VERSION'))
if ($primeiraVez) {
    $pw = Join-Path $P.Runtime 'pg.pw'
    [IO.File]::WriteAllText($pw, $senhaBanco)
    New-Item -ItemType Directory -Force (Split-Path $P.PgDados) | Out-Null
    Invoke-Pg 'initdb' @('-D', $P.PgDados, '-U', 'chatrt', '--pwfile', $pw, '--auth=scram-sha-256', '-E', 'UTF8', '--locale=C')
    Remove-Item $pw -Force
    Add-Content -LiteralPath (Join-Path $P.PgDados 'postgresql.conf') -Value $PG_CONF -Encoding UTF8
    Add-Content -LiteralPath (Join-Path $P.PgDados 'postgresql.conf') -Value "port = $($portas.pg)" -Encoding UTF8
}
Start-Postgres
$env:PGPASSWORD = $senhaBanco
$env:PGHOST = '127.0.0.1'; $env:PGPORT = "$($portas.pg)"; $env:PGUSER = 'chatrt'
Write-Ok "no ar na porta $($portas.pg)"

# ---------------------------------------------------------------- configuração (.env)
Write-Passo 'Configuração'
$urlBanco = "postgresql+psycopg://chatrt:$senhaBanco@127.0.0.1:$($portas.pg)/chatrt"
$padroes = [ordered]@{
    APP_ENV = 'prod'; LOG_LEVEL = 'INFO'
    PG_SENHA = $senhaBanco; PG_PORTA = "$($portas.pg)"; API_PORTA = "$($portas.api)"; WEB_PORTA = "$($portas.web)"
    DATABASE_URL = $urlBanco
    LLM_PROVIDER = 'agent_sdk'; LLM_MODEL = 'claude-sonnet-5-5'; LLM_EFFORT = 'medium'
    EMBEDDING_PROVIDER = 'bge_m3_onnx'; EMBEDDING_ONNX_DIR = $P.Modelo; EMBEDDING_OCIOSO_S = '300'
    CHAT_PRE_CARREGAR_EMBEDDINGS = 'true'
    PROMPTS_DIR = (Join-Path $P.App 'prompts')
    COLETOR_HORA = '4'
    CORS_ORIGINS = "[`"http://localhost:$($portas.web)`"]"
}
foreach ($k in $padroes.Keys) {
    if (-not (Test-Path $P.Env) -or -not (Read-EnvFile $P.Env).Contains($k) -or $k -in 'DATABASE_URL', 'EMBEDDING_ONNX_DIR', 'PROMPTS_DIR') {
        Set-EnvValor $P.Env $k $padroes[$k]
    }
}
Protect-Arquivo $P.Env
Write-Ok "$($P.Env)"

# ---------------------------------------------------------------- banco
Write-Passo 'Base de conhecimento (leis, atos, NTs e regras já indexadas)'
$existe = (& (Join-Path $P.PgBin 'psql.exe') -d postgres -At -c "SELECT 1 FROM pg_database WHERE datname='chatrt'") 2>$null
if (-not $existe) {
    $dump = Get-ArquivoVerificado 'chatrt-corpus.dump'
    Invoke-Pg 'createdb' @('chatrt')
    Write-Host '    restaurando (1 a 3 minutos)...'
    $env:PGOPTIONS = '-c maintenance_work_mem=256MB'
    try {
        # o dump é de um banco com as extensões já criadas; --no-owner evita depender do dono original
        Invoke-Pg 'pg_restore' @('-d', 'chatrt', '--no-owner', '--exit-on-error', '-j', '2', $dump)
    } catch {
        & (Join-Path $P.PgBin 'dropdb.exe') --if-exists chatrt 2>$null
        throw
    } finally { Remove-Item Env:PGOPTIONS -ErrorAction SilentlyContinue }
}
Import-EnvFile $P.Env | Out-Null
Push-Location (Join-Path $P.App 'api')
try { & $P.Python -m alembic upgrade head; if ($LASTEXITCODE) { throw 'alembic falhou.' } } finally { Pop-Location }
$n = (& (Join-Path $P.PgBin 'psql.exe') -d chatrt -At -c 'SELECT count(*) FROM trecho')
Write-Ok "$n trechos no banco"

# ---------------------------------------------------------------- modelo
Write-Passo 'Modelo de busca (BGE-M3 int8, ~560 MB)'
& $P.Python -m app.embeddings.bge_m3_onnx $P.Modelo
if ($LASTEXITCODE) { throw 'Falha ao baixar o modelo de busca.' }
Write-Ok 'ok'

# ---------------------------------------------------------------- credencial do Claude
Write-Passo 'Acesso ao Claude'
$jaTem = $false
$e = Read-EnvFile $P.Env
if (($e.Contains('CLAUDE_CODE_OAUTH_TOKEN') -and $e['CLAUDE_CODE_OAUTH_TOKEN']) -or ($e.Contains('ANTHROPIC_API_KEY') -and $e['ANTHROPIC_API_KEY'])) { $jaTem = $true }
if ($jaTem) { Write-Ok 'credencial já configurada (para trocar: tela Configurações do ChatRT)' }
elseif ($Credencial -and $Credencial -ne 'depois') { & $chatrt configurar -Raiz $Raiz -Modo $Credencial -Segredo $Segredo }
else { Write-Ok 'configure na tela Configurações, que abre junto com o ChatRT' }

# ---------------------------------------------------------------- atalhos
if (-not $SemAtalhos) {
    Write-Passo 'Atalhos'
    & $chatrt atalhos -Raiz $Raiz
}

Write-Host ''
Write-Host 'Instalação concluída.' -ForegroundColor Green
Write-Host 'Abra o atalho "ChatRT" (área de trabalho ou menu Iniciar). Para parar: "ChatRT - Parar".'
Stop-Postgres
@{ versao = [string](Get-Content (Join-Path $P.App 'VERSAO') -ErrorAction SilentlyContinue | Select-Object -First 1); instalado_em = (Get-Date).ToString('s') } | ConvertTo-Json | Set-Content $P.Estado -Encoding UTF8
