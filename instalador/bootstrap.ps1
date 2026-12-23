# ChatRT - bootstrap do instalador. SOMENTE ASCII (e o arquivo baixado por "irm | iex").
# Baixa o pacote do aplicativo da release, confere o SHA-256 e entrega para o instalador completo.
#   irm https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download/instalar.ps1 | iex
param(
    [string]$Raiz = (Join-Path $env:LOCALAPPDATA 'ChatRT'),
    [string]$Fonte = '',
    [switch]$Atualizar,
    [string]$Credencial = '',
    [string]$Segredo = '',
    [switch]$SemAtalhos
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$Base = 'https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download'
$Dl = Join-Path $Raiz 'download'
New-Item -ItemType Directory -Force $Dl | Out-Null

function Invoke-Curl([string]$Nome, [string]$Dest) {
    # sem retomar (-C -): uma sobra de outra versao na pasta download estragaria o arquivo
    Remove-Item $Dest -Force -ErrorAction SilentlyContinue
    $ea = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & curl.exe -L --fail --retry 4 --retry-delay 3 --progress-bar -o $Dest "$Base/$Nome"
    $rc = $LASTEXITCODE; $ErrorActionPreference = $ea
    if ($rc -ne 0) { throw "Falha ao baixar $Nome ($Base)." }
}

function Get-Arq([string]$Nome) {
    $dest = Join-Path $Dl $Nome
    if ($Fonte) { Copy-Item (Join-Path $Fonte $Nome) $dest -Force; return $dest }
    Invoke-Curl $Nome $dest
    return $dest
}

$app = Join-Path $Raiz 'app'
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$antes = $null
if ($Atualizar) {
    if (-not (Test-Path (Join-Path $Raiz 'instalado.json'))) {
        throw "O ChatRT nao esta instalado em $Raiz. Use o Instalar-ChatRT.exe."
    }
    $antes = Get-Content (Join-Path $app 'VERSAO') -ErrorAction SilentlyContinue | Select-Object -First 1
    Write-Host 'ChatRT - baixando a atualizacao...' -ForegroundColor Cyan
} else {
    Write-Host 'ChatRT - baixando o instalador...' -ForegroundColor Cyan
}
$sums = Get-Arq 'SHA256SUMS.txt'
$zip = Get-Arq 'chatrt-app.zip'
$esperado = $null
foreach ($l in Get-Content $sums) { if ($l -match '^([0-9a-fA-F]{64})\s+\*?chatrt-app\.zip\s*$') { $esperado = $Matches[1] } }
if (-not $esperado) { throw 'SHA256SUMS.txt nao lista chatrt-app.zip.' }
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $esperado.ToUpper()) { throw 'chatrt-app.zip nao confere com o SHA256SUMS.txt.' }

if (Test-Path (Join-Path $app '.git')) { throw "$app e uma pasta de desenvolvimento; use instalador\instalar.ps1 direto." }
if ($Atualizar -and $antes) {
    # nunca volta para uma versao mais antiga (por exemplo, a release publicada sobre um pacote de teste mais novo)
    $nova = & tar.exe -xOf $zip VERSAO 2>$null | Select-Object -First 1
    $vNova = $null; $vAntes = $null
    if ("$nova" -match '(\d+\.\d+\.\d+)') { $vNova = [version]$Matches[1] }
    if ("$antes" -match '(\d+\.\d+\.\d+)') { $vAntes = [version]$Matches[1] }
    if ($vNova -and $vAntes -and $vNova -lt $vAntes) {
        throw "A versao publicada ($nova) e mais antiga que a instalada ($antes). Nada foi alterado."
    }
}
# o ChatRT ligado prende arquivos da pasta app: desliga antes de trocar
$ctl = Join-Path $app 'instalador\chatrt.ps1'
if (Test-Path $ctl) { & $ps -NoProfile -ExecutionPolicy Bypass -File $ctl parar -Raiz $Raiz | Out-Null }
if (Test-Path $app) { Remove-Item $app -Recurse -Force }
New-Item -ItemType Directory -Force $app | Out-Null
& tar.exe -xf $zip -C $app
if ($LASTEXITCODE -ne 0) { throw 'Falha ao extrair chatrt-app.zip.' }
if ($Atualizar) {
    $depois = Get-Content (Join-Path $app 'VERSAO') -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $antes) { $antes = '?' }
    Write-Host "Versao instalada: $antes -> nova: $depois" -ForegroundColor Cyan
}

# A politica de execucao padrao do Windows bloqueia .ps1 em arquivo: processo novo com Bypass.
$a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $app 'instalador\instalar.ps1'), '-Raiz', $Raiz)
if ($Fonte) { $a += @('-Fonte', $Fonte) }
if ($Atualizar) { $a += '-Atualizar' }
if ($Credencial) { $a += @('-Credencial', $Credencial) }
if ($Segredo) { $a += @('-Segredo', $Segredo) }
if ($SemAtalhos) { $a += '-SemAtalhos' }
& $ps @a
if ($LASTEXITCODE -ne 0) { throw "O instalador terminou com erro (codigo $LASTEXITCODE)." }
