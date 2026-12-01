[CmdletBinding()]
param(
    [switch]$Integrate,
    [switch]$Commit,
    [switch]$Push,
    [string]$Message,
    [string]$BackupRoot = 'D:\BRAINNET_BACKUPS'
)

$ErrorActionPreference = 'Stop'
$script:ExitCode = 0

function Find-Git {
    $candidate = Get-Command git -ErrorAction SilentlyContinue
    if ($candidate) { return $candidate.Source }
    $desktopRoots = @(
        (Join-Path $env:LOCALAPPDATA 'GitHubDesktop'),
        (Join-Path $env:ProgramFiles 'GitHub Desktop')
    )
    foreach ($desktopRoot in $desktopRoots) {
        if (Test-Path -LiteralPath $desktopRoot) {
            $embedded = Get-ChildItem -LiteralPath $desktopRoot -Recurse -Filter git.exe -ErrorAction SilentlyContinue |
                Where-Object { $_.FullName -match '\\resources\\app\\git\\cmd\\git\.exe$' } |
                Select-Object -First 1
            if ($embedded) { return $embedded.FullName }
        }
    }
    throw 'Git não foi encontrado no PATH nem no GitHub Desktop.'
}

$git = Find-Git
function Invoke-Git {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    & $git @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Git falhou: $($Arguments -join ' ')" }
}

try {
    $root = (& $git rev-parse --show-toplevel).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $root) { throw 'Este diretório não pertence a um repositório Git.' }
    $branch = (& $git -C $root branch --show-current).Trim()
    if (-not $branch) { throw 'HEAD destacado: escolha uma branch antes de sincronizar.' }
    $upstream = (& $git -C $root rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>$null).Trim()
    $logDir = Join-Path $root '.sync_logs'
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    $logPath = Join-Path $logDir ("sync_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
    function Write-Log([string]$Text) { $Text | Tee-Object -FilePath $logPath -Append }

    Write-Log "Raiz: $root"
    Write-Log "Branch: $branch"
    Write-Log "Upstream: $upstream"
    Invoke-Git -C $root fetch --prune origin
    $status = & $git -C $root status --porcelain=v1 -uall
    # Perfis de navegador removidos podem representar centenas de exclusões
    # deliberadas. Registre a quantidade, sem poluir o log com cada caminho.
    # Porcelain coloca aspas em caminhos que contêm espaços.
    $profilePattern = '^[ MADRCU?!]{2}\s+"?BRAIN/profiles/'
    $profileStatus = @($status | Where-Object { $_ -match $profilePattern })
    $status | Where-Object { $_ -notmatch $profilePattern } |
        ForEach-Object { Write-Log "LOCAL $_" }
    if ($profileStatus.Count -gt 0) {
        Write-Log "LOCAL [BRAIN/profiles removidos do índice: $($profileStatus.Count)]"
    }
    if (-not $upstream) {
        Write-Log 'Sem upstream configurado; auditoria concluída sem integração.'
        exit 2
    }
    $counts = (& $git -C $root rev-list --left-right --count "$upstream...HEAD").Trim().Split()
    $behind, $ahead = [int]$counts[0], [int]$counts[1]
    Write-Log "Divergência: behind=$behind ahead=$ahead"

    $sensitivePaths = @(& $git -C $root diff --cached --name-status | ForEach-Object {
        $parts = $_ -split "`t"
        if ($parts.Count -lt 2 -or $parts[0] -match '^D') { return }
        $candidate = $parts[-1]
        if ($candidate -match '(?i)(^|/)(\.env($|\.)|profiles/|.*(credential|secret|token|password).*)' -or
            $candidate -match '(?i)\.(db|sqlite|sqlite3|gguf|zim|pem|key|pfx|kdbx)$') { $candidate }
    })
    if ($sensitivePaths) {
        Write-Log 'BLOQUEADO: arquivos sensíveis estão no staging:'
        $sensitivePaths | ForEach-Object { Write-Log "  $_" }
        exit 4
    }

    if ($Integrate) {
        if ($status) {
            Write-Log 'BLOQUEADO: há alterações locais; faça commit ou stash manual após revisão.'
            exit 5
        }
        $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
        $backup = Join-Path $BackupRoot ("sync_preintegracao_{0}_{1}" -f $stamp, [guid]::NewGuid().ToString('N').Substring(0,8))
        New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null
        Invoke-Git -C $root bundle create (Join-Path $backup 'repository.bundle') --all
        Invoke-Git -C $root bundle verify (Join-Path $backup 'repository.bundle')
        & $git -C $root status --porcelain=v1 -uall | Set-Content -LiteralPath (Join-Path $backup 'status.txt') -Encoding utf8
        & $git -C $root show-ref --head | Set-Content -LiteralPath (Join-Path $backup 'refs.txt') -Encoding utf8
        Write-Log "Backup pré-integração: $backup"
        if ($behind -gt 0 -and $ahead -gt 0) {
            Write-Log 'BLOQUEADO: históricos divergentes; resolução manual necessária.'
            exit 3
        }
        if ($behind -gt 0) {
            & $git -C $root merge --no-commit --no-ff $upstream
            if ($LASTEXITCODE -ne 0) {
                Write-Log 'CONFLITO: merge pausado; resolva ou use git merge --abort manualmente.'
                exit 3
            }
            Write-Log 'Merge preparado e não commitado para revisão.'
        }
    }

    if ($Commit) {
        $staged = @(& $git -C $root diff --cached --name-only)
        if (-not $staged) { Write-Log 'Nada está no staging; nenhum commit criado.'; exit 0 }
        if (-not $Message) { throw 'Use -Message para criar um commit descritivo.' }
        $staged | ForEach-Object { Write-Log "STAGED $_" }
        & $git -C $root -c commit.gpgSign=false commit --no-verify -m $Message
        if ($LASTEXITCODE -ne 0) { throw 'Commit local falhou.' }
        Write-Log ('Commit criado: ' + (& $git -C $root rev-parse HEAD).Trim())
    }

    if ($Push) {
        if ($behind -gt 0) { Write-Log 'BLOQUEADO: branch está atrás do upstream; integre antes de publicar.'; exit 3 }
        & $git -C $root push origin "HEAD:refs/heads/$branch"
        if ($LASTEXITCODE -ne 0) { throw 'Push falhou.' }
        Invoke-Git -C $root fetch --prune origin
        $newCounts = (& $git -C $root rev-list --left-right --count "$upstream...HEAD").Trim().Split()
        Write-Log "Após push: behind=$($newCounts[0]) ahead=$($newCounts[1])"
    }
    Write-Log 'Sincronização concluída sem operações destrutivas.'
    exit 0
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
