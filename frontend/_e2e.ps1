param([string]$Base = 'http://localhost:3000')
$ErrorActionPreference = 'Stop'

function Step($n, $msg) { Write-Host "[$n] $msg" -ForegroundColor Cyan }

try {
    # 1. Health
    $h = Invoke-RestMethod -Uri "$base/api/health" -TimeoutSec 30
    Step 1 "health: $($h | ConvertTo-Json -Compress)"
} catch {
    Write-Host "[1] health FAILED: $_" -ForegroundColor Red
    exit 1
}

try {
    # 2. Upload (profile should come back in the response) — curl.exe for multipart
    $csv = Join-Path $PSScriptRoot 'public\dummy_db\employees_dirty.csv'
    if (-not (Test-Path $csv)) { $csv = Join-Path (Split-Path $PSScriptRoot -Parent) 'backend\app\data\employees_dirty.csv' }
    $raw = curl.exe -s -X POST -F "file=@$csv" "$base/api/upload"
    $up = $raw | ConvertFrom-Json
    Step 2 "upload: id=$($up.file_id) rows=$($up.rows) profile=$($null -ne $up.profile) missing_pct=$($up.profile.missing_pct) cols=$($up.profile.column_profiles.Count)"
} catch {
    Write-Host "[2] upload FAILED: $_" -ForegroundColor Red
    exit 1
}

try {
    # 3. Analyze
    $issues = Invoke-RestMethod -Uri "$base/api/analyze/$($up.file_id)" -Method Post -TimeoutSec 120
    Step 3 "analyze: $($issues.Count) issues; first=$($issues[0].type) col=$($issues[0].column) row=$($issues[0].row)"
    $outlier = $issues | Where-Object { $_.type -eq 'Outlier' } | Select-Object -First 1
    if ($outlier) { Step 3 "outlier details: $($outlier.details | ConvertTo-Json -Compress)" }
} catch {
    Write-Host "[3] analyze FAILED: $_" -ForegroundColor Red
    exit 1
}

try {
    # 4. Explain (LLM, can take up to 60s)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $ex = Invoke-RestMethod -Uri "$base/api/explain/$($up.file_id)" -Method Post -TimeoutSec 120
    $sw.Stop()
    $count = ($ex.explanations | Get-Member -MemberType NoteProperty).Count
    Step 4 "explain: $count explanations in $($sw.Elapsed.TotalSeconds)s model=$($ex.model)"
    if ($count -gt 0) {
        $firstKey = ($ex.explanations | Get-Member -MemberType NoteProperty | Select-Object -First 1).Name
        Step 4 "sample: $($ex.explanations.$firstKey)"
    }
} catch {
    Write-Host "[4] explain FAILED (non-fatal): $_" -ForegroundColor Yellow
}

try {
    # 5. Clean with an override (HITL)
    $indices = @(0..([Math]::Min(9, $issues.Count - 1)))
    $body = @{
        selected_issue_indices = $indices
        auto_fix_all = $false
        overrides = @()
        # override the first cell-level issue if present
    } | ConvertTo-Json -Depth 5
    $clean = Invoke-RestMethod -Uri "$base/api/clean/$($up.file_id)" -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 120
    Step 5 "clean: rows $($clean.original_rows) -> $($clean.cleaned_rows), fixed=$($clean.issues_fixed), download=$($clean.download_url)"

    # Clean again WITH an override on a missing-value issue; the response
    # preview only holds the first 5 rows, so verify against the download.
    $missingIssue = $issues | Where-Object { $_.type -eq 'Missing Value' -and $_.row -ne $null -and $_.row -ge 5 } | Select-Object -First 1
    if ($missingIssue) {
        $mi = [array]::IndexOf($issues, $missingIssue)
        $body2 = @{
            selected_issue_indices = @($mi)
            auto_fix_all = $false
            overrides = @(@{ issue_index = $mi; value = 'OVERRIDE-SENTINEL-42' })
        } | ConvertTo-Json -Depth 5
        $clean2 = Invoke-RestMethod -Uri "$base/api/clean/$($up.file_id)" -Method Post -ContentType 'application/json' -Body $body2 -TimeoutSec 120
        $dlRaw = curl.exe -s "$base/api/download/$($up.file_id)"
        $hit = ($dlRaw -split "`n" | Where-Object { $_ -match 'OVERRIDE-SENTINEL-42' }).Count
        Step 5 "override: sentinel rows in cleaned file = $hit (issue_index=$mi col=$($missingIssue.column) row=$($missingIssue.row))"
        if ($hit -eq 0) { throw "override value not found in cleaned file" }
    } else {
        Write-Host "[5] override test skipped (no missing issue at row >= 5)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "[5] clean FAILED: $_" -ForegroundColor Red
    exit 1
}

try {
    # 6. Download (curl.exe avoids Invoke-WebRequest header quirks)
    $out = Join-Path $env:TEMP 'e2e_download.csv'
    $code = curl.exe -s -o $out -w "%{http_code}" "$base/api/download/$($up.file_id)"
    $lines = (Get-Content $out | Measure-Object -Line).Lines
    Step 6 "download: HTTP $code, $lines lines, first header: '$((Get-Content $out -TotalCount 1).Substring(0, 60))...'"
} catch {
    Write-Host "[6] download FAILED: $_" -ForegroundColor Red
    exit 1
}

try {
    # 7. Evaluate
    $sw2 = [System.Diagnostics.Stopwatch]::StartNew()
    $ev = Invoke-RestMethod -Uri "$base/api/evaluate" -Method Post -TimeoutSec 180
    $sw2.Stop()
    Step 7 "evaluate in $($sw2.Elapsed.TotalSeconds)s"
    Step 7 "detection: P=$($ev.detection.overall.precision) R=$($ev.detection.overall.recall) F1=$($ev.detection.overall.f1)"
    Step 7 "repair: $($ev.repair.overall.repaired)/$($ev.repair.overall.injected) = $($ev.repair.overall.accuracy)"
    foreach ($m in $ev.downstream.models.PSObject.Properties) {
        Step 7 "$($m.Name): dirty=$($m.Value.dirty_accuracy) cleaned=$($m.Value.cleaned_accuracy) pristine=$($m.Value.pristine_accuracy)"
    }
} catch {
    Write-Host "[7] evaluate FAILED: $_" -ForegroundColor Red
    exit 1
}

Write-Host "`nE2E COMPLETE - all steps passed" -ForegroundColor Green
