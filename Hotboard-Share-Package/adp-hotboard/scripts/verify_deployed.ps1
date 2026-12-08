param(
    [Parameter(Mandatory = $true)]
    [string]$BaseUrl,

    [string]$Token = $env:HOTBOARD_API_TOKEN,

    [ValidateRange(1, 10000)]
    [int]$Samples = 288,

    [ValidateRange(1, 3600)]
    [int]$IntervalSeconds = 300,

    [ValidateRange(0.0, 1.0)]
    [double]$MinimumSuccessRate = 0.95,

    [string]$OutputDirectory = "soak-results"
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($Token) -or $Token.Length -lt 16) {
    throw "Set HOTBOARD_API_TOKEN or pass a token containing at least 16 characters."
}

$endpoint = $BaseUrl.TrimEnd('/') + '/v1/board/latest?platform=combined'
$outputRoot = [System.IO.Path]::GetFullPath(
    (Join-Path (Get-Location).Path $OutputDirectory)
)
New-Item -ItemType Directory -Path $outputRoot -Force | Out-Null

$runId = [DateTimeOffset]::Now.ToString('yyyyMMdd-HHmmss')
$samplePath = Join-Path $outputRoot ("hotboard-{0}.jsonl" -f $runId)
$summaryPath = Join-Path $outputRoot ("hotboard-{0}-summary.json" -f $runId)

$unauthorizedStatus = 0
try {
    Invoke-WebRequest -UseBasicParsing -Uri $endpoint -Method Get | Out-Null
} catch {
    if ($_.Exception.Response -and $_.Exception.Response.StatusCode) {
        $unauthorizedStatus = [int]$_.Exception.Response.StatusCode
    }
}
if ($unauthorizedStatus -ne 401) {
    throw "Unauthenticated request returned HTTP $unauthorizedStatus instead of 401."
}

$headers = @{ Authorization = "Bearer $Token" }
$successes = 0
$sourceNames = @(
    'weibo',
    'baidu',
    'toutiao',
    'douyin',
    'bilibili',
    'thepaper',
    'netease',
    'tencent'
)
$minimumCounts = @{
    weibo = 50
    baidu = 50
    toutiao = 50
    douyin = 40
    bilibili = 50
    thepaper = 20
    netease = 50
    tencent = 50
}

for ($index = 1; $index -le $Samples; $index++) {
    $checkedAt = [DateTimeOffset]::Now
    $record = [ordered]@{
        sample = $index
        checked_at = $checkedAt.ToString('o')
        ok = $false
        generated_at = $null
        age_minutes = $null
        counts = $null
        source_states = $null
        error = ""
    }

    try {
        $response = Invoke-RestMethod -Uri $endpoint -Headers $headers -Method Get
        $board = $response.board
        if (-not $board) {
            throw "Response does not contain board."
        }

        $generatedAt = [DateTimeOffset]::Parse([string]$board.generated_at)
        $ageMinutes = ([DateTimeOffset]::Now - $generatedAt).TotalMinutes
        $counts = [ordered]@{ combined = @($board.combined).Count }
        $states = [ordered]@{}
        foreach ($source in $sourceNames) {
            $counts[$source] = @($board.$source).Count
            $states[$source] = [string]$board.source_status.$source.state
        }

        $countsOk = $counts.combined -ge 50
        $statesOk = $true
        foreach ($source in $sourceNames) {
            $countsOk = $countsOk -and $counts[$source] -ge $minimumCounts[$source]
            $statesOk = $statesOk -and $states[$source] -eq 'ok'
        }
        $fresh = $ageMinutes -ge -2 -and $ageMinutes -le 10
        $record.ok = [bool]($countsOk -and $statesOk -and $fresh -and -not $board.stale)
        $record.generated_at = $generatedAt.ToString('o')
        $record.age_minutes = [Math]::Round($ageMinutes, 2)
        $record.counts = $counts
        $record.source_states = $states
    } catch {
        $record.error = $_.Exception.Message
    }

    if ($record.ok) {
        $successes += 1
    }
    ($record | ConvertTo-Json -Compress -Depth 6) |
        Add-Content -LiteralPath $samplePath -Encoding UTF8
    Write-Host ("sample {0}/{1}: ok={2}" -f $index, $Samples, $record.ok)

    if ($index -lt $Samples) {
        Start-Sleep -Seconds $IntervalSeconds
    }
}

$successRate = $successes / [double]$Samples
$summary = [ordered]@{
    samples = $Samples
    successes = $successes
    success_rate = [Math]::Round($successRate, 4)
    required_rate = $MinimumSuccessRate
    unauthorized_status = $unauthorizedStatus
    passed = [bool]($successRate -ge $MinimumSuccessRate)
    sample_log = $samplePath
}
$summary | ConvertTo-Json -Depth 4 |
    Set-Content -LiteralPath $summaryPath -Encoding UTF8
$summary | ConvertTo-Json -Depth 4

if (-not $summary.passed) {
    throw "Success rate $successRate is below required rate $MinimumSuccessRate."
}
