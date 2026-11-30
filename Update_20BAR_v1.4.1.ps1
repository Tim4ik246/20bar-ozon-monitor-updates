param(
    [Parameter(Mandatory=$true)][int]$DashboardPid,
    [Parameter(Mandatory=$true)][string]$ArchivePath,
    [Parameter(Mandatory=$true)][string]$InstallDir,
    [Parameter(Mandatory=$false)][string]$ReadyFile = ''
)

$ErrorActionPreference = 'Stop'
$logDir = Join-Path $env:LOCALAPPDATA '20BAR Ozon Monitor'
$logPath = Join-Path $env:TEMP '20BAR_update_fallback.log'
try {
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $logPath = Join-Path $logDir 'update.log'
} catch {
    # Keep a fallback log in TEMP if LOCALAPPDATA cannot be accessed.
}

function Log([string]$Message) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value $line
}

function Test-StreamlitHealth([int]$Port = 8501) {
    try {
        $request = [System.Net.HttpWebRequest]::Create("http://127.0.0.1:$Port/_stcore/health")
        $request.Method = 'GET'
        $request.Timeout = 2000
        $request.ReadWriteTimeout = 2000
        $response = $request.GetResponse()
        try { return ($response.StatusCode -eq [System.Net.HttpStatusCode]::OK) }
        finally { $response.Close() }
    }
    catch { return $false }
}

$stage = $null
$backup = $null
$stagedArchive = $null
$originalArchivePath = $ArchivePath
$shutdownRequested = $false
$files = @('app.py', 'update_utils.py', 'requirements.txt', 'Run_20BAR.bat', 'Update_20BAR.ps1')
$changed = New-Object System.Collections.Generic.List[string]
$hadOriginal = @{}

try {
    Log "Updater entered script. PowerShell=$($PSVersionTable.PSVersion); PID=$PID"
    Log "Dashboard PID=$DashboardPid; install dir=$InstallDir; archive=$originalArchivePath"

    # Secure an independent copy of the downloaded ZIP before asking the app to close.
    if (-not (Test-Path -LiteralPath $originalArchivePath -PathType Leaf)) {
        throw "Downloaded update ZIP was not found before shutdown: $originalArchivePath"
    }

    $archiveStageDir = Join-Path $env:TEMP '20BAR-Update-Staging'
    New-Item -ItemType Directory -Force -Path $archiveStageDir | Out-Null
    $stagedArchive = Join-Path $archiveStageDir ("20BAR_Updater_" + [guid]::NewGuid().ToString('N') + ".zip")
    Copy-Item -LiteralPath $originalArchivePath -Destination $stagedArchive -Force

    $sourceHash = (Get-FileHash -LiteralPath $originalArchivePath -Algorithm SHA256).Hash
    $stagedHash = (Get-FileHash -LiteralPath $stagedArchive -Algorithm SHA256).Hash
    if ([string]::IsNullOrWhiteSpace($sourceHash) -or $sourceHash -ne $stagedHash) {
        throw 'TEMP staging copy failed SHA-256 verification. The dashboard will remain open.'
    }
    Log "Update ZIP copied and SHA-256 verified in TEMP staging: $stagedArchive"

    # Validate the ZIP inventory before shutdown, so a bad package does not stop the app.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [System.IO.Compression.ZipFile]::OpenRead($stagedArchive)
    try {
        $zipNames = @($zip.Entries | ForEach-Object { $_.FullName })
        foreach ($file in $files) {
            if ($zipNames -notcontains $file) {
                throw "Update package is missing $file."
            }
        }
        if ($zipNames.Count -ne $files.Count) {
            throw "Update package has an unexpected file inventory: $($zipNames -join ', ')"
        }
    }
    finally {
        $zip.Dispose()
    }

    # Use the verified TEMP copy for all remaining update operations.
    $ArchivePath = $stagedArchive

    # Signal the app only after the independent archive copy and ZIP inventory are verified.
    if ($ReadyFile) {
        Set-Content -LiteralPath $ReadyFile -Value 'ready' -Encoding ASCII
        $shutdownRequested = $true
        Log "Updater readiness marker written after staging verification: $ReadyFile"
    }

    $stage = Join-Path $env:TEMP ("20BAR_Update_" + [guid]::NewGuid().ToString('N'))
    $backup = Join-Path $env:TEMP ("20BAR_Backup_" + [guid]::NewGuid().ToString('N'))

    $waitUntil = (Get-Date).AddSeconds(60)
    while ((Get-Process -Id $DashboardPid -ErrorAction SilentlyContinue) -and (Get-Date) -lt $waitUntil) {
        Start-Sleep -Milliseconds 300
    }
    if (Get-Process -Id $DashboardPid -ErrorAction SilentlyContinue) {
        throw "Dashboard process $DashboardPid did not exit within 60 seconds. Files were not replaced."
    }
    Log 'Dashboard process exited. Starting file replacement.'

    New-Item -ItemType Directory -Force -Path $stage, $backup | Out-Null
    Expand-Archive -LiteralPath $ArchivePath -DestinationPath $stage -Force

    foreach ($file in $files) {
        $source = Join-Path $stage $file
        if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
            throw "Update package is missing $file."
        }
    }

    foreach ($file in $files) {
        $target = Join-Path $InstallDir $file
        $hadOriginal[$file] = Test-Path -LiteralPath $target -PathType Leaf
        if ($hadOriginal[$file]) {
            Copy-Item -LiteralPath $target -Destination (Join-Path $backup $file) -Force
        }

        # Track the target before replacing it, so a partial copy can also be rolled back.
        $changed.Add($file)
        Copy-Item -LiteralPath (Join-Path $stage $file) -Destination $target -Force
        Log "Installed file: $file"
    }

    $python = Join-Path $InstallDir '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Python environment is missing. Run Install_20BAR.bat to repair the installation.'
    }

    Log 'Checking Python dependencies.'
    $pipOutput = & $python -m pip install --disable-pip-version-check -r (Join-Path $InstallDir 'requirements.txt') 2>&1
    if ($null -ne $pipOutput) { $pipOutput | Out-File -LiteralPath $logPath -Append -Encoding UTF8 }
    if ($LASTEXITCODE -ne 0) {
        throw 'Python library update failed. Previous application files will be restored.'
    }
    Log 'Application files and Python dependencies updated.'

    $runScript = Join-Path $InstallDir 'Run_20BAR.bat'
    if (-not (Test-Path -LiteralPath $runScript -PathType Leaf)) {
        throw 'Run_20BAR.bat is missing after update.'
    }

    $cmdArgs = '/d /c ""{0}""' -f $runScript
    $restartProcess = Start-Process -FilePath $env:ComSpec -ArgumentList $cmdArgs -WorkingDirectory $InstallDir -PassThru
    Log "Dashboard restart command started (CMD PID $($restartProcess.Id)). Waiting for Streamlit health endpoint."

    $healthy = $false
    $healthUntil = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $healthUntil) {
        if (Test-StreamlitHealth) {
            $healthy = $true
            break
        }
        Start-Sleep -Seconds 2
    }

    if (-not $healthy) {
        throw 'The dashboard process was launched, but Streamlit did not respond at http://127.0.0.1:8501/_stcore/health within 90 seconds.'
    }

    Log 'UPDATE SUCCESS: Streamlit health endpoint returned HTTP 200.'
    if (Test-Path -LiteralPath $originalArchivePath) {
        Remove-Item -LiteralPath $originalArchivePath -Force -ErrorAction SilentlyContinue
    }
}
catch {
    try { Log ("UPDATE FAILED: " + $_.Exception.Message) } catch { }
    try { Log 'Attempting to restore the previous application files.' } catch { }

    foreach ($file in $changed) {
        $target = Join-Path $InstallDir $file
        $backupFile = if ($backup) { Join-Path $backup $file } else { $null }
        $hasBackup = $false

        if ($backupFile -and $hadOriginal.ContainsKey($file)) {
            if ($hadOriginal[$file] -and (Test-Path -LiteralPath $backupFile -PathType Leaf)) {
                $hasBackup = $true
            }
        }

        if ($hasBackup) {
            Copy-Item -LiteralPath $backupFile -Destination $target -Force -ErrorAction SilentlyContinue
            try { Log "Restored previous file: $file" } catch { }
        }
        elseif (Test-Path -LiteralPath $target) {
            Remove-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue
            try { Log "Removed newly-created file after failure: $file" } catch { }
        }
    }

    # Do not start a second dashboard if the original one never shut down.
    if ($shutdownRequested -and -not (Get-Process -Id $DashboardPid -ErrorAction SilentlyContinue)) {
        $previousRunScript = Join-Path $InstallDir 'Run_20BAR.bat'
        if (Test-Path -LiteralPath $previousRunScript) {
            $previousArgs = '/d /c ""{0}""' -f $previousRunScript
            Start-Process -FilePath $env:ComSpec -ArgumentList $previousArgs -WorkingDirectory $InstallDir -ErrorAction SilentlyContinue
            try { Log 'Attempted to relaunch the previous dashboard version.' } catch { }
        }
    }
    else {
        try { Log 'Dashboard was not stopped; leaving the existing dashboard running.' } catch { }
    }
}
finally {
    if ($stagedArchive -and (Test-Path -LiteralPath $stagedArchive)) {
        Remove-Item -LiteralPath $stagedArchive -Force -ErrorAction SilentlyContinue
    }
    if ($stage -and (Test-Path -LiteralPath $stage)) {
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
    if ($backup -and (Test-Path -LiteralPath $backup)) {
        Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
    }
}
