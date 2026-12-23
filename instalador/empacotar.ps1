<#
.SYNOPSIS
  (Mantenedor) Gera os arquivos da release que o instalador baixa, em .\dist.

.DESCRIPTION
  chatrt-app.zip          código (api, ingest, prompts, instalador) — dos arquivos versionados + novos
  chatrt-web.zip          interface web já compilada (Next standalone) — o usuário não precisa de npm
  chatrt-pgsql-win-x64.zip PostgreSQL + pgvector (gerado pelo workflow runtime-windows.yml; passe -PgZip)
  chatrt-corpus.dump      corpus indexado, SEM conversas, análises de XML, logs nem cache de embeddings
  SHA256SUMS.txt, instalar.ps1, Instalar-ChatRT.bat, Instalar-ChatRT.exe

  Publicar: gh release create vX.Y --title ... dist/*   (confira o conteúdo antes: o repositório é público)

.PARAMETER PgZip     chatrt-pgsql-win-x64.zip (artefato do workflow).
.PARAMETER BancoUrl  Banco de origem do corpus. Padrão: o do .env de desenvolvimento (localhost:5433).
.PARAMETER Versao   Texto gravado em VERSAO (padrão: git describe). Use o nome da tag, p. ex. v0.3.0.
.PARAMETER PgBin     Pasta bin do PostgreSQL 16 que tem pg_dump (padrão: dentro do -PgZip).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PgZip,
    [string]$Saida = 'dist',
    [string]$BancoUrl = 'postgresql://chatrt:chatrt@127.0.0.1:5433/chatrt',
    [string]$PgBin = '',
    [string]$Versao = '',
    [switch]$SemWeb,
    [switch]$SemCorpus
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $repo
$dist = if ([IO.Path]::IsPathRooted($Saida)) { $Saida } else { Join-Path $repo $Saida }
New-Item -ItemType Directory -Force $dist | Out-Null

function Write-Passo($t) { Write-Host "==> $t" -ForegroundColor Cyan }

# ---------------- código
Write-Passo 'chatrt-app.zip'
$stage = Join-Path $dist '_app'
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force $stage | Out-Null
$arquivos = git ls-files --cached --others --exclude-standard -- api ingest prompts instalador eval docs/adr
$arquivos = $arquivos | Where-Object { Test-Path $_ -PathType Leaf } |
    Where-Object { $_ -notmatch '^(api|ingest)/tests/' -and $_ -notmatch '(^|/)(__pycache__|\.venv|node_modules)/' }
foreach ($a in $arquivos) {
    $d = Join-Path $stage $a
    New-Item -ItemType Directory -Force (Split-Path $d) | Out-Null
    Copy-Item $a $d
}
# cache da leitura dos PDFs das NTs (chave: hash do PDF + versão do parser): sem ele, a primeira
# coleta de uma instalação nova relê todas as versões de todas as NTs, o que leva muito tempo
$cacheNt = Join-Path $repo 'data\cache\nt'
if (Test-Path $cacheNt) {
    New-Item -ItemType Directory -Force (Join-Path $stage 'cache\nt') | Out-Null
    Copy-Item (Join-Path $cacheNt '*.json') (Join-Path $stage 'cache\nt')
    Write-Host "    cache das NTs: $((Get-ChildItem $cacheNt -Filter *.json).Count) arquivos"
} else { Write-Warning 'data\cache\nt não existe: a primeira coleta das instalações vai reler todos os PDFs das NTs' }
$versao = if ($Versao) { $Versao } else { (git describe --tags --always --dirty 2>$null) }
Set-Content (Join-Path $stage 'VERSAO') $versao
# Windows PowerShell 5.1 lê .ps1 sem BOM como ANSI e estraga os acentos: grava os scripts com BOM
foreach ($ps1 in Get-ChildItem (Join-Path $stage 'instalador') -Filter *.ps1) {
    $txt = [IO.File]::ReadAllText($ps1.FullName, [Text.Encoding]::UTF8)
    [IO.File]::WriteAllText($ps1.FullName, $txt, (New-Object Text.UTF8Encoding($true)))
}
$zipApp = Join-Path $dist 'chatrt-app.zip'
Remove-Item $zipApp -ErrorAction SilentlyContinue
tar.exe -a -cf $zipApp -C $stage .
Remove-Item $stage -Recurse -Force

# ---------------- web
if (-not $SemWeb) {
    Write-Passo 'chatrt-web.zip (npm ci + next build)'
    Push-Location (Join-Path $repo 'web')
    try {
        npm ci --no-audit --no-fund
        if ($LASTEXITCODE) { throw 'npm ci falhou' }
        $env:NEXT_TELEMETRY_DISABLED = '1'
        npm run build
        if ($LASTEXITCODE) { throw 'next build falhou' }
        $w = Join-Path $dist '_web'
        if (Test-Path $w) { Remove-Item $w -Recurse -Force }
        Copy-Item '.next\standalone' $w -Recurse
        New-Item -ItemType Directory -Force (Join-Path $w '.next') | Out-Null
        Copy-Item '.next\static' (Join-Path $w '.next\static') -Recurse
        if (Test-Path 'public') { Copy-Item 'public' (Join-Path $w 'public') -Recurse }
        if (-not (Test-Path (Join-Path $w 'server.js'))) { throw 'standalone sem server.js na raiz (outputFileTracingRoot?)' }
        $zipWeb = Join-Path $dist 'chatrt-web.zip'
        Remove-Item $zipWeb -ErrorAction SilentlyContinue
        tar.exe -a -cf $zipWeb -C $w .
        Remove-Item $w -Recurse -Force
    } finally { Pop-Location }
}

# ---------------- postgres
Write-Passo 'chatrt-pgsql-win-x64.zip'
Copy-Item $PgZip (Join-Path $dist 'chatrt-pgsql-win-x64.zip') -Force

# ---------------- corpus
if (-not $SemCorpus) {
    Write-Passo 'chatrt-corpus.dump'
    if (-not $PgBin) {
        $tmp = Join-Path $dist '_pg'
        if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
        New-Item -ItemType Directory -Force $tmp | Out-Null
        tar.exe -xf $PgZip -C $tmp
        $PgBin = Join-Path $tmp 'pgsql\bin'
    }
    # nada de dado pessoal: conversas, mensagens, citações e recuperações do chat, análises de XML
    # enviados, pedidos e log da coleta. O cache de embeddings é recriado a partir dos trechos.
    $excluir = 'conversa', 'mensagem', 'citacao', 'recuperacao', 'analise_xml', 'coleta_pedido', 'ingestao_log', 'embedding_cache'
    $dumpArgs = @('-Fc', '-Z', '9', '-f', (Join-Path $dist 'chatrt-corpus.dump'), '--no-owner')
    foreach ($t in $excluir) { $dumpArgs += "--exclude-table-data=$t" }
    & (Join-Path $PgBin 'pg_dump.exe') @dumpArgs $BancoUrl
    if ($LASTEXITCODE) { throw 'pg_dump falhou' }
    if (Test-Path (Join-Path $dist '_pg')) { Remove-Item (Join-Path $dist '_pg') -Recurse -Force }
}

# ---------------- instalador avulso e somas
# o que se baixa com `irm | iex` é o bootstrap (só ASCII: o irm não preserva a codificação)
$boot = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'bootstrap.ps1'))
if ($boot -match '[^\x00-\x7F]') { throw 'bootstrap.ps1 precisa ser só ASCII' }
[IO.File]::WriteAllText((Join-Path $dist 'instalar.ps1'), $boot, (New-Object Text.UTF8Encoding($false)))
$bat = @'
@echo off
title Instalar ChatRT
echo Instalando o ChatRT. Isto baixa cerca de 1 GB e leva alguns minutos.
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download/instalar.ps1 | iex"
pause
'@
Set-Content (Join-Path $dist 'Instalar-ChatRT.bat') $bat -Encoding ASCII
# executável: um lançador pequeno que baixa e roda o instalar.ps1 (autor nas propriedades do arquivo)
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (Test-Path $csc) {
    Write-Passo 'Instalar-ChatRT.exe'
    & $csc /nologo /target:exe /optimize /codepage:65001 "/out:$(Join-Path $dist 'Instalar-ChatRT.exe')" (Join-Path $PSScriptRoot 'exe\Instalador.cs')
    if ($LASTEXITCODE) { throw 'csc falhou' }
    Write-Passo 'Atualizar-ChatRT.exe'
    & $csc /nologo /target:exe /optimize /codepage:65001 /define:ATUALIZADOR "/out:$(Join-Path $dist 'Atualizar-ChatRT.exe')" (Join-Path $PSScriptRoot 'exe\Instalador.cs')
    if ($LASTEXITCODE) { throw 'csc falhou (atualizador)' }
} else { Write-Warning 'csc.exe não encontrado: Instalar-ChatRT.exe e Atualizar-ChatRT.exe não foram gerados' }
Write-Passo 'SHA256SUMS.txt'
$linhas = Get-ChildItem $dist -File | Where-Object { $_.Name -ne 'SHA256SUMS.txt' } |
    ForEach-Object { '{0}  {1}' -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name }
Set-Content (Join-Path $dist 'SHA256SUMS.txt') $linhas -Encoding ASCII
Get-ChildItem $dist -File | Select-Object Name, @{ n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } } | Format-Table -AutoSize
