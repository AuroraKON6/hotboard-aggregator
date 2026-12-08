param(
    [Parameter(Mandatory = $true)]
    [string]$DailyHotRoot,
    [string]$OutputDirectory = "dist",
    [string]$ArchiveName = "hotboard-complete-share-package-$(Get-Date -Format 'yyyyMMdd').zip"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$dailyRoot = (Resolve-Path $DailyHotRoot).Path
$distRoot = [System.IO.Path]::GetFullPath((Join-Path $repoRoot $OutputDirectory))
$repoPrefix = [System.IO.Path]::GetFullPath($repoRoot).TrimEnd('\') + '\'

if (-not $distRoot.StartsWith($repoPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Output directory must remain inside the hotspot-board repository."
}
if (-not (Test-Path -LiteralPath (Join-Path $dailyRoot "package.json") -PathType Leaf)) {
    throw "DailyHotApi package.json was not found under: $dailyRoot"
}
if (-not (Test-Path -LiteralPath (Join-Path $dailyRoot "LICENSE") -PathType Leaf)) {
    throw "DailyHotApi LICENSE was not found under: $dailyRoot"
}

$scfZip = Join-Path $distRoot "adp-hotboard-scf.zip"
$scfChecksum = Join-Path $distRoot "adp-hotboard-scf.zip.sha256"
if (-not (Test-Path -LiteralPath $scfZip -PathType Leaf)) {
    throw "Build the SCF package first: scripts\build_scf.ps1"
}
if (-not (Test-Path -LiteralPath $scfChecksum -PathType Leaf)) {
    throw "SCF checksum file is missing: $scfChecksum"
}

$actualScfHash = (Get-FileHash -LiteralPath $scfZip -Algorithm SHA256).Hash.ToLowerInvariant()
$expectedScfHash = ((Get-Content -LiteralPath $scfChecksum -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
if ($actualScfHash -ne $expectedScfHash) {
    throw "SCF package checksum does not match its checksum file."
}

New-Item -ItemType Directory -Path $distRoot -Force | Out-Null
$stageRoot = Join-Path $distRoot "share-package-stage"
$stagePrefix = [System.IO.Path]::GetFullPath($distRoot).TrimEnd('\') + '\'
$resolvedStage = [System.IO.Path]::GetFullPath($stageRoot)
if (
    -not $resolvedStage.StartsWith($stagePrefix, [System.StringComparison]::OrdinalIgnoreCase) -or
    (Split-Path -Leaf $resolvedStage) -ne "share-package-stage"
) {
    throw "Unexpected staging path: $resolvedStage"
}

$archivePath = [System.IO.Path]::GetFullPath((Join-Path $distRoot $ArchiveName))
if (-not $archivePath.StartsWith($stagePrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Archive must remain inside the output directory."
}
if ([System.IO.Path]::GetExtension($archivePath) -ne ".zip") {
    throw "Archive name must end with .zip"
}
$archiveChecksumPath = "$archivePath.sha256"

if (Test-Path -LiteralPath $resolvedStage) {
    Remove-Item -LiteralPath $resolvedStage -Recurse -Force
}
if (Test-Path -LiteralPath $archivePath) {
    Remove-Item -LiteralPath $archivePath -Force
}
if (Test-Path -LiteralPath $archiveChecksumPath) {
    Remove-Item -LiteralPath $archiveChecksumPath -Force
}

$packageRoot = Join-Path $resolvedStage "Hotboard-Share-Package"
$hotboardDestination = Join-Path $packageRoot "adp-hotboard"
$dailyDestination = Join-Path $packageRoot "DailyHotApi"
New-Item -ItemType Directory -Path $hotboardDestination -Force | Out-Null
New-Item -ItemType Directory -Path $dailyDestination -Force | Out-Null

function Copy-ProjectTree {
    param(
        [Parameter(Mandatory = $true)][string]$Source,
        [Parameter(Mandatory = $true)][string]$Destination,
        [Parameter(Mandatory = $true)][string[]]$ExcludedDirectories,
        [Parameter(Mandatory = $true)][string[]]$ExcludedFiles
    )

    $arguments = @(
        $Source,
        $Destination,
        "/E",
        "/COPY:DAT",
        "/DCOPY:DAT",
        "/R:1",
        "/W:1",
        "/NFL",
        "/NDL",
        "/NJH",
        "/NJS",
        "/NP",
        "/XD"
    ) + $ExcludedDirectories + @("/XF") + $ExcludedFiles

    & robocopy @arguments | Out-Null
    $robocopyCode = $LASTEXITCODE
    if ($robocopyCode -gt 7) {
        throw "robocopy failed with exit code $robocopyCode while copying $Source"
    }
}

$sharedExcludedFiles = @(
    ".env",
    ".env.local",
    ".env.development",
    ".env.production",
    "*.log",
    "*.pyc",
    "*.pyo",
    "*.pem",
    "*.key",
    "credentials*.json",
    "secrets*.json"
)

Copy-ProjectTree `
    -Source $repoRoot `
    -Destination $hotboardDestination `
    -ExcludedDirectories @(
        ".git", ".data", ".pytest_cache", "__pycache__", ".venv",
        "build", "dist", "*.egg-info", ".playwright-cli", "output", "soak-results"
    ) `
    -ExcludedFiles $sharedExcludedFiles

Copy-ProjectTree `
    -Source $dailyRoot `
    -Destination $dailyDestination `
    -ExcludedDirectories @(
        ".git", "node_modules", "logs", "dist", "build", ".cache", ".turbo"
    ) `
    -ExcludedFiles $sharedExcludedFiles

Copy-Item -LiteralPath (Join-Path $repoRoot "SHARE_PACKAGE_README.md") -Destination (Join-Path $packageRoot "START_HERE.md")
New-Item -ItemType Directory -Path (Join-Path $hotboardDestination "dist") -Force | Out-Null
Copy-Item -LiteralPath $scfZip -Destination (Join-Path $hotboardDestination "dist\adp-hotboard-scf.zip")
Copy-Item -LiteralPath $scfChecksum -Destination (Join-Path $hotboardDestination "dist\adp-hotboard-scf.zip.sha256")

$forbiddenFiles = Get-ChildItem -LiteralPath $packageRoot -Recurse -Force -File | Where-Object {
    $_.Name -ne ".env.example" -and (
        $_.Name -eq ".env" -or
        $_.Name -like ".env.*" -or
        $_.Extension -in @(".pem", ".key", ".pyc", ".pyo")
    )
}
if ($forbiddenFiles) {
    throw "Sensitive or generated files remained in the staging directory."
}

$forbiddenDirectories = @(
    ".git", ".data", ".pytest_cache", "__pycache__", ".venv",
    "node_modules", "logs", ".playwright-cli", "output", "soak-results"
)
$unexpectedDirectories = Get-ChildItem -LiteralPath $packageRoot -Recurse -Force -Directory | Where-Object {
    $_.Name -in $forbiddenDirectories
}
if ($unexpectedDirectories) {
    throw "Generated, cache, or dependency directories remained in the staging directory."
}

$textExtensions = @(".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".py", ".ps1", ".ts", ".js", ".jsx", ".cjs")
$credentialPattern = "AKID[A-Za-z0-9]{12,}"
$credentialHit = $false
Get-ChildItem -LiteralPath $packageRoot -Recurse -Force -File | Where-Object {
    $_.Extension -in $textExtensions -or $_.Name -eq ".env.example"
} | ForEach-Object {
    if (Select-String -LiteralPath $_.FullName -Pattern $credentialPattern -Quiet) {
        $credentialHit = $true
    }
}
if ($credentialHit) {
    throw "A Tencent-style access key identifier was detected in the staged files."
}

Compress-Archive -LiteralPath $packageRoot -DestinationPath $archivePath -CompressionLevel Optimal

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead($archivePath)
try {
    $entryNames = @($zip.Entries | ForEach-Object { $_.FullName.Replace('\', '/') })
    $requiredEntries = @(
        "Hotboard-Share-Package/START_HERE.md",
        "Hotboard-Share-Package/adp-hotboard/README.md",
        "Hotboard-Share-Package/adp-hotboard/src/hotboard/sources.py",
        "Hotboard-Share-Package/adp-hotboard/adp/widget/template.jsx",
        "Hotboard-Share-Package/adp-hotboard/dist/adp-hotboard-scf.zip",
        "Hotboard-Share-Package/DailyHotApi/package.json",
        "Hotboard-Share-Package/DailyHotApi/LICENSE",
        "Hotboard-Share-Package/DailyHotApi/src/routes/douyin.ts",
        "Hotboard-Share-Package/DailyHotApi/src/routes/bilibili.ts",
        "Hotboard-Share-Package/DailyHotApi/src/routes/thepaper.ts",
        "Hotboard-Share-Package/DailyHotApi/src/routes/netease-news.ts",
        "Hotboard-Share-Package/DailyHotApi/src/routes/qq-news.ts"
    )
    foreach ($requiredEntry in $requiredEntries) {
        if ($entryNames -notcontains $requiredEntry) {
            throw "Required archive entry is missing: $requiredEntry"
        }
    }

    $forbiddenEntryPattern = "(^|/)(\.git|\.data|\.pytest_cache|__pycache__|\.venv|node_modules|logs|\.playwright-cli|output|soak-results)(/|$)"
    if ($entryNames | Where-Object { $_ -match $forbiddenEntryPattern }) {
        throw "The ZIP contains an excluded directory."
    }
    if ($entryNames | Where-Object { $_ -match "(^|/)\.env($|\.)" -and $_ -notmatch "/\.env\.example$" }) {
        throw "The ZIP contains an environment file."
    }
}
finally {
    $zip.Dispose()
}

$archiveHash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath $archiveChecksumPath -Value "$archiveHash  $(Split-Path -Leaf $archivePath)" -Encoding ASCII

Remove-Item -LiteralPath $resolvedStage -Recurse -Force

Write-Host "Created $archivePath"
Write-Host "SHA256 $archiveHash"
