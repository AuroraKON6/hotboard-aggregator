param(
    [string]$OutputDirectory = "dist"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$distRoot = [System.IO.Path]::GetFullPath((Join-Path $repoRoot $OutputDirectory))
$expectedParent = [System.IO.Path]::GetFullPath($repoRoot).TrimEnd('\') + '\'

if (-not $distRoot.StartsWith($expectedParent, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Output directory must remain inside the repository."
}

$stageRoot = Join-Path $distRoot "scf-package"
$zipPath = Join-Path $distRoot "adp-hotboard-scf.zip"

if (Test-Path -LiteralPath $distRoot) {
    Remove-Item -LiteralPath $distRoot -Recurse -Force
}
New-Item -ItemType Directory -Path $stageRoot -Force | Out-Null

python -m pip install `
    --requirement (Join-Path $repoRoot "requirements-scf-linux.txt") `
    --target $stageRoot `
    --platform manylinux2014_x86_64 `
    --implementation cp `
    --python-version 310 `
    --abi cp310 `
    --only-binary=:all: `
    --no-deps `
    --no-compile `
    --disable-pip-version-check
if ($LASTEXITCODE -ne 0) {
    throw "Linux dependency installation failed."
}

# crcmod has no published Linux wheel. Its pure-Python fallback is sufficient
# for the COS SDK and is portable to the SCF runtime.
python -m pip install `
    "crcmod==1.7" `
    --target $stageRoot `
    --no-deps `
    --no-compile `
    --disable-pip-version-check
if ($LASTEXITCODE -ne 0) {
    throw "crcmod installation failed."
}

Copy-Item -LiteralPath (Join-Path $repoRoot "src\hotboard") -Destination $stageRoot -Recurse
Copy-Item -LiteralPath (Join-Path $repoRoot "index.py") -Destination $stageRoot

Get-ChildItem -LiteralPath $stageRoot -Directory -Recurse -Filter "__pycache__" |
    Remove-Item -Recurse -Force

$windowsBinaries = Get-ChildItem -LiteralPath $stageRoot -File -Recurse -Filter "*.pyd"
if ($windowsBinaries) {
    throw "Windows binaries were found in the Linux SCF package."
}

Compress-Archive -Path (Join-Path $stageRoot "*") -DestinationPath $zipPath -CompressionLevel Optimal
$hash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
$hashLine = "$hash  adp-hotboard-scf.zip"
Set-Content -LiteralPath (Join-Path $distRoot "adp-hotboard-scf.zip.sha256") -Value $hashLine -Encoding ASCII

Write-Host "Created $zipPath"
Write-Host "SHA256 $hash"
