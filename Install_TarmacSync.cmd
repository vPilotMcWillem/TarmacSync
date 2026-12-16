<# :
@echo off
rem Installs TarmacSync into your X-Plane 12 folder. This file is plain text: open it in Notepad to read what it does.
rem Options: -DryRun (look only, write nothing)   -NoWait (do not wait at the end)   "X-Plane folder"
setlocal DisableDelayedExpansion
set "TARMAC_SELF=%~f0"
set "TARMAC_XPLANE="
set "TARMAC_DRYRUN="
set "TARMAC_NOWAIT="
:args
if "%~1"=="" goto run
if /i "%~1"=="-DryRun" goto optdry
if /i "%~1"=="-NoWait" goto optwait
set "TARMAC_XPLANE=%~1"
goto nextarg
:optdry
set "TARMAC_DRYRUN=1"
goto nextarg
:optwait
set "TARMAC_NOWAIT=1"
:nextarg
shift
goto args
:run
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& ([ScriptBlock]::Create((Get-Content -LiteralPath $env:TARMAC_SELF -Raw)))"
exit /b %errorlevel%
#>
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0.
# If a copy of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.

# ---- product ----
$Product = 'TarmacSync'
$ZipName = 'TarmacSync_XPlane.zip'
$ZipUrl = 'https://vpilotmcwillem.github.io/TarmacSync/TarmacSync_XPlane.zip'
$ZipBase = ''
$Allowed = @('Resources/plugins/PythonPlugins/PI_TarmacSync.py', 'Resources/plugins/PythonPlugins/TarmacSync/')
$Keep = @()
$NeedName = 'XPPython3'
$NeedFolder = 'Resources\plugins\XPPython3'
$Where = 'Resources\plugins\PythonPlugins'
$OldPlugin = ''
$NextStep = 'Start X-Plane 12.'

# ---- the same for every Tarmac product ----
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$DryRun = [bool]$env:TARMAC_DRYRUN
$NoWait = [bool]$env:TARMAC_NOWAIT
$script:written = $false

function Test-XPlane([string]$dir) {
    try { return [IO.File]::Exists([IO.Path]::Combine($dir, 'X-Plane.exe')) -and [IO.Directory]::Exists([IO.Path]::Combine($dir, 'Resources')) }
    catch { return $false }
}

function Get-FullFolder([string]$dir) {
    try { return [IO.Path]::GetFullPath($dir.Trim().Trim('"')).TrimEnd('\') } catch { return '' }
}

function Find-XPlane {
    if ($env:TARMAC_XPLANE) {
        $given = Get-FullFolder $env:TARMAC_XPLANE
        if (-not (Test-XPlane $given)) { throw "'$($env:TARMAC_XPLANE)' is not an X-Plane folder (X-Plane.exe and the folder Resources are expected in it)." }
        return $given
    }
    $found = @()
    $list = [IO.Path]::Combine($env:LOCALAPPDATA, 'x-plane_install_12.txt')
    if ([IO.File]::Exists($list)) {
        foreach ($line in [IO.File]::ReadAllLines($list)) {
            if (-not $line.Trim()) { continue }
            $dir = Get-FullFolder $line
            if ($dir -and (Test-XPlane $dir) -and ($found -notcontains $dir)) { $found += $dir }
        }
    }
    if ($found.Count -eq 1) { return $found[0] }
    if ($found.Count -gt 1) {
        Write-Host 'More than one X-Plane 12 folder was found:'
        for ($i = 0; $i -lt $found.Count; $i++) { Write-Host ('  {0}. {1}' -f ($i + 1), $found[$i]) }
        $n = 0
        $answer = Read-Host 'Type the number of the folder to use'
        if ([int]::TryParse($answer, [ref]$n) -and $n -ge 1 -and $n -le $found.Count) { return $found[$n - 1] }
        throw 'That is not one of the numbers.'
    }
    Write-Host 'X-Plane 12 was not found automatically. Choose your X-Plane 12 folder.'
    $picked = ''
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
        $dialog.Description = 'Choose your X-Plane 12 folder (the one with X-Plane.exe in it)'
        $dialog.ShowNewFolderButton = $false
        if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { $picked = $dialog.SelectedPath }
    } catch {
        $picked = Read-Host 'Type the path of your X-Plane 12 folder'
    }
    if (-not $picked) { throw 'No folder was chosen.' }
    $picked = Get-FullFolder $picked
    if (-not (Test-XPlane $picked)) { throw "'$picked' is not the X-Plane folder (X-Plane.exe and the folder Resources are expected in it)." }
    return $picked
}

function Test-Requirements([string]$xp) {
    $log = [IO.Path]::Combine($xp, 'Log.txt')
    if ([IO.File]::Exists($log)) {
        $stream = [IO.File]::Open($log, 'Open', 'Read', 'ReadWrite')
        try {
            $buffer = New-Object byte[] 400
            $count = $stream.Read($buffer, 0, 400)
        } finally { $stream.Dispose() }
        $head = [Text.Encoding]::UTF8.GetString($buffer, 0, $count)
        if ($head -match 'X-Plane (\d+)\.' -and [int]$Matches[1] -lt 12) { throw "This is X-Plane $($Matches[1]). $Product needs X-Plane 12." }
    }
    if (-not [IO.Directory]::Exists([IO.Path]::Combine($xp, 'Resources\plugins'))) { throw "The folder Resources\plugins is missing in '$xp'." }
    if (-not [IO.Directory]::Exists([IO.Path]::Combine($xp, $NeedFolder))) { throw "$NeedName is not installed yet. Install it first (step 1), then run this installer again." }
}

function Get-Zip([string]$temp) {
    $beside = [IO.Path]::Combine([IO.Path]::GetDirectoryName($env:TARMAC_SELF), $ZipName)
    if ([IO.File]::Exists($beside)) { Write-Host "Using the zip next to this installer: $beside"; return $beside }
    Write-Host "Downloading $ZipUrl"
    [IO.Directory]::CreateDirectory($temp) | Out-Null
    $zip = [IO.Path]::Combine($temp, $ZipName)
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $ZipUrl -OutFile $zip -UseBasicParsing
    } catch {
        throw "$Product could not be downloaded ($($_.Exception.Message)). Check your internet connection, or put $ZipName next to this installer."
    }
    return $zip
}

function Test-Allowed([string]$path) {
    if ($path.Contains(':') -or $path.StartsWith('/') -or (($path -split '/') -contains '..')) { return $false }
    foreach ($a in $Allowed) {
        if ($a.EndsWith('/')) { if ($path.StartsWith($a, [StringComparison]::Ordinal)) { return $true } }
        elseif ($path -ceq $a) { return $true }
    }
    return $false
}

function Install-Zip([string]$zip, [string]$xp) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        # every path is checked before the first file is written
        $files = @()
        foreach ($entry in $archive.Entries) {
            $name = $entry.FullName.Replace('\', '/')
            if ($name.EndsWith('/')) { continue }
            $path = $ZipBase + $name
            if (-not (Test-Allowed $path)) { throw "The zip holds an unexpected file ($name). It is not the $Product zip." }
            $files += , @($entry, $path)
        }
        if (-not $files.Count) { throw "The zip is empty." }
        $kept = 0
        foreach ($f in $files) {
            $dest = [IO.Path]::Combine($xp, $f[1].Replace('/', '\'))
            if (($Keep -contains $f[1]) -and [IO.File]::Exists($dest)) { $kept++; continue }
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)) | Out-Null
            $script:written = $true
            [IO.Compression.ZipFileExtensions]::ExtractToFile($f[0], $dest, $true)
        }
        return @(($files.Count - $kept), $kept)
    } finally { $archive.Dispose() }
}

$code = 0
$temp = [IO.Path]::Combine([IO.Path]::GetTempPath(), 'tarmac_' + [Guid]::NewGuid().ToString('N'))
try {
    Write-Host ''
    Write-Host "  $Product installer for X-Plane 12"
    Write-Host ''
    $xp = Find-XPlane
    Write-Host "X-Plane folder: $xp"
    Test-Requirements $xp
    Write-Host "Checks passed: X-Plane 12 with $NeedName."
    $running = [bool](Get-Process -Name 'X-Plane' -ErrorAction SilentlyContinue)
    if ($DryRun) {
        if ($running) { Write-Host 'X-Plane is running: close it before you install.' }
        Write-Host 'Dry run: nothing has been written.'
    } else {
        while ($running) {
            if ($NoWait) { throw 'X-Plane is running. Close it and run this installer again.' }
            Read-Host 'X-Plane is running. Close it, then press Enter' | Out-Null
            $running = [bool](Get-Process -Name 'X-Plane' -ErrorAction SilentlyContinue)
        }
        $zip = Get-Zip $temp
        $result = Install-Zip $zip $xp
        Write-Host ''
        Write-Host ("Done. {0} is installed: {1} files in {2}" -f $Product, $result[0], [IO.Path]::Combine($xp, $Where)) -ForegroundColor Green
        if ($result[1]) { Write-Host 'Your own settings and log were kept.' }
        if ($OldPlugin -and [IO.File]::Exists([IO.Path]::Combine($xp, $OldPlugin))) {
            Write-Host "Remove the old $OldPlugin, or both plugins would steer at the same time." -ForegroundColor Yellow
        }
        Write-Host $NextStep
    }
} catch {
    $code = 1
    Write-Host ''
    Write-Host $_.Exception.Message -ForegroundColor Red
    if ($script:written) { Write-Host 'Installing did not finish. Close X-Plane and run this installer again.' }
    else { Write-Host 'Nothing has been changed.' }
} finally {
    if ([IO.Directory]::Exists($temp)) { Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue }
}
if (-not $NoWait) { Write-Host ''; Read-Host 'Press Enter to close' | Out-Null }
exit $code
