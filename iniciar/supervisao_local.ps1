# Explicit local opt-in. No credentials or session values are stored in Git.
[CmdletBinding()]
param(
    [switch]$Configurar,
    [switch]$Desativar,
    [switch]$PermitirReinicio,
    [switch]$PermitirCursor,
    [string]$AprovarVersao,
    [switch]$RevogarVersao,
    [switch]$AtualizacaoAutomatica,
    [switch]$DesativarAtualizacaoAutomatica,
    [switch]$GerenciarServicos,
    [string]$Python
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Dir = Join-Path $env:LOCALAPPDATA 'BRAINNET\Supervisao'
$ConfigPath = Join-Path $Dir 'channel.clixml'
$ApprovalPath = Join-Path $Dir 'approved-sha.txt'
$AutoUpdatePath = Join-Path $Dir 'automatic-update.txt'

if ($AtualizacaoAutomatica -or $DesativarAtualizacaoAutomatica) {
    if ($Configurar -or $Desativar -or $AprovarVersao -or $RevogarVersao -or
        ($AtualizacaoAutomatica -and $DesativarAtualizacaoAutomatica)) {
        throw 'Escolha somente uma operacao.'
    }
    if ($DesativarAtualizacaoAutomatica) {
        Remove-Item -LiteralPath $AutoUpdatePath -ErrorAction SilentlyContinue
        Write-Host 'Atualizacao automatica desativada.'
        return
    }
    if (-not (Test-Path -LiteralPath $ConfigPath)) { throw 'Configure primeiro o perfil local.' }
    $Profile = Import-Clixml -LiteralPath $ConfigPath
    if ($Profile.AllowRestart -ne $true) { throw 'O perfil precisa permitir reinicio.' }
    [IO.File]::WriteAllText($AutoUpdatePath, 'allyfranch84-blip/BRAINNET:review/moac-integracao-cotidiana:v1', [Text.Encoding]::ASCII)
    Write-Host 'Atualizacao automatica da branch de desenvolvimento habilitada. Novos commits podem executar codigo local.'
    return
}

if ($AprovarVersao -or $RevogarVersao) {
    if ($Configurar -or $Desativar -or ($AprovarVersao -and $RevogarVersao)) {
        throw 'Escolha somente uma operacao.'
    }
    if ($RevogarVersao) {
        Remove-Item -LiteralPath $ApprovalPath -ErrorAction SilentlyContinue
        Write-Host 'Aprovacao local revogada.'
        return
    }
    if (-not (Test-Path -LiteralPath $ConfigPath)) {
        throw 'Configure primeiro o perfil local.'
    }
    if ($AprovarVersao -cnotmatch '^[a-f0-9]{40}$') {
        throw 'Informe o SHA integral revisado.'
    }
    $Branch = 'refs/heads/review/moac-integracao-cotidiana'
    $Origin = git -C $Root remote get-url origin
    if ($LASTEXITCODE -ne 0 -or $Origin -notin @('https://github.com/allyfranch84-blip/BRAINNET','https://github.com/allyfranch84-blip/BRAINNET.git')) {
        throw 'Origem inesperada.'
    }
    $Remote = git -C $Root ls-remote --exit-code origin $Branch
    if ($LASTEXITCODE -ne 0 -or (($Remote -split '\s+')[0] -cne $AprovarVersao)) {
        throw 'A versao aprovada deve ser o HEAD remoto atual.'
    }
    [IO.File]::WriteAllText($ApprovalPath, $AprovarVersao, [Text.Encoding]::ASCII)
    Write-Host 'SHA aprovado localmente. O supervisor atualizado podera aplica-lo antes de iniciar o Kernel.'
    return
}

if ($Configurar -and $Desativar) {
    throw 'Escolha Configurar ou Desativar.'
}

if ($Configurar) {
    $Session = Read-Host 'Identificador da sessao autorizada'
    $Author = Read-Host 'ID numerico do autor GitHub autorizado'
    $Issue = Read-Host 'Numero da issue privada (padrao 1)'
    if ([string]::IsNullOrWhiteSpace($Issue)) { $Issue = '1' }
    if ($Session -cnotmatch '^[a-zA-Z0-9_-]{16,64}$' -or
        $Author -notmatch '^[1-9][0-9]{0,19}$' -or
        $Issue -notmatch '^[1-9][0-9]{0,9}$') {
        throw 'Identidade ou sessao invalida.'
    }
    $Token = Read-Host 'Token dedicado ao repositorio privado de controle' -AsSecureString
    if ($Token.Length -lt 1) { throw 'Credencial ausente.' }
    New-Item -Path $Dir -ItemType Directory -Force | Out-Null
    [pscustomobject]@{
        Version = 1
        Session = $Session
        Author = $Author
        Issue = $Issue
        Token = $Token
        AllowRestart = [bool]$PermitirReinicio
        AllowCursor = [bool]$PermitirCursor
    } | Export-Clixml -LiteralPath $ConfigPath
    Write-Host 'Perfil experimental habilitado para as proximas inicializacoes da BRAINNET.'
    Write-Host 'A credencial usa protecao DPAPI do usuario Windows atual.'
    return
}

if ($Desativar) {
    if (Test-Path -LiteralPath $ConfigPath) {
        Remove-Item -LiteralPath $ConfigPath
    }
    Remove-Item -LiteralPath $ApprovalPath -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $AutoUpdatePath -ErrorAction SilentlyContinue
    Write-Host 'Perfil desativado para futuras inicializacoes. Encerre o supervisor atual no seu terminal.'
    return
}

$Cfg = $null
if (Test-Path -LiteralPath $ConfigPath) {
    try {
        $Cfg = Import-Clixml -LiteralPath $ConfigPath
        if ($Cfg.Version -ne 1 -or
            $Cfg.Token -isnot [System.Security.SecureString] -or $Cfg.Token.Length -lt 1 -or
            $Cfg.Session -cnotmatch '^[a-zA-Z0-9_-]{16,64}$' -or
            $Cfg.Author -notmatch '^[1-9][0-9]{0,19}$' -or
            $Cfg.Issue -notmatch '^[1-9][0-9]{0,9}$' -or
            $Cfg.AllowRestart -isnot [bool] -or $Cfg.AllowCursor -isnot [bool]) {
            $Cfg = $null
        }
    } catch {
        $Cfg = $null
    }
}
if ($null -eq $Cfg) {
    if (-not $GerenciarServicos) { throw 'Configure o canal privado ou use iniciar_independente.bat.' }
    Write-Host 'Canal privado indisponivel. Modo local sem controle remoto.'
    $env:BRAINNET_CONTROL_ENABLED = '0'
    $env:BRAINNET_CONTROL_ALLOW_RESTART = '0'
    $env:BRAINNET_CONTROL_ALLOW_CURSOR_TEST = '0'
    Remove-Item Env:BRAINNET_CONTROL_TOKEN -ErrorAction SilentlyContinue
}
if (-not $Python) { $Python = Join-Path $Root 'VENV\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw 'Ambiente Python da BRAINNET nao encontrado.'
}
$env:BRAINNET_CONTROL_MANAGE_SERVICES = if ($GerenciarServicos) { '1' } else { '0' }
if ($GerenciarServicos) {
    $env:OLLAMA_HOST = '127.0.0.1:11435'
    $env:BRAINNET_INFERENCE_BACKEND = 'ollama'
}
if ($null -ne $Cfg) {
    $env:BRAINNET_CONTROL_ENABLED = '1'
    $env:BRAINNET_CONTROL_SESSION = $Cfg.Session
    $env:BRAINNET_CONTROL_AUTHOR_ID = $Cfg.Author
    $env:BRAINNET_CONTROL_ISSUE = $Cfg.Issue
    $env:BRAINNET_CONTROL_INTERVAL = '10'
    $env:BRAINNET_CONTROL_ALLOW_RESTART = if ($Cfg.AllowRestart) { '1' } else { '0' }
    $env:BRAINNET_CONTROL_ALLOW_CURSOR_TEST = if ($Cfg.AllowCursor) { '1' } else { '0' }
}
# Experimental profile must not inherit the regular launcher's physical-input switches.
$env:BRAINNET_P4_PHYSICAL_PROPOSALS = '0'
$env:BRAINNET_P4_DIRECT_MOVE = '0'
$env:BRAINNET_SUPERVISOR_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$Ptr = [IntPtr]::Zero
try {
    if ($null -ne $Cfg) {
        $Ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Cfg.Token)
        $env:BRAINNET_CONTROL_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Ptr)
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Ptr)
        $Ptr = [IntPtr]::Zero
    }
    # Exit 75: receipt-confirmed reload after applying the exact approved SHA.
    $env:BRAINNET_CONTROL_RELOAD_PROTOCOL = '1'
    do {
        & $Python (Join-Path $Root 'BRAIN\experimental_lifecycle.py') --serve
        $Result = $LASTEXITCODE
        if ($Result -eq 75) { Write-Host 'Recarregando supervisor na versao aprovada.' }
    } while ($Result -eq 75)
} finally {
    if ($Ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Ptr) }
    Remove-Item -LiteralPath @('Env:BRAINNET_CONTROL_TOKEN', 'Env:BRAINNET_SUPERVISOR_TOKEN') -ErrorAction SilentlyContinue
}
exit $Result
