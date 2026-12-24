<#
.SYNOPSIS
    Packages dist\PassportPhotoFinder into a Microsoft Store MSIX package (.msix).
.EXAMPLE
    .\store\build_msix.ps1 -PackageName "StudioTools.PassportPhotoFinder" -Publisher "CN=YOUR-PARTNER-CENTER-ID" -Version "1.0.0.0"
#>
param(
    [Parameter(Mandatory = $true)][string]$PackageName,
    [Parameter(Mandatory = $true)][string]$Publisher,
    [string]$PublisherDisplayName = "Photo Studio Tools",
    [string]$Version = "1.0.0.0"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DistApp = Join-Path $ProjectRoot "dist\PassportPhotoFinder"
$StageDir = Join-Path $ProjectRoot "build\msix_stage"
$OutDir = Join-Path $ProjectRoot "dist\store"

if (-not (Test-Path (Join-Path $DistApp "PassportPhotoFinder.exe"))) {
    throw "dist\PassportPhotoFinder\PassportPhotoFinder.exe not found. Run build_windows.bat first."
}

# Locate Windows SDK makeappx.exe
$MakeAppx = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending |
    Select-Object -First 1 -ExpandProperty FullName

if (-not $MakeAppx) {
    throw "makeappx.exe not found. Install the Windows 10/11 SDK via Visual Studio Installer or winget install Microsoft.WindowsSDK."
}

if (Test-Path $StageDir) { Remove-Item $StageDir -Recurse -Force }
New-Item -ItemType Directory -Path $StageDir -Force | Out-Null
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null

# Copy PyInstaller app bundle and Store tile assets
Copy-Item -Path "$DistApp\*" -Destination $StageDir -Recurse -Force
$StageAssets = Join-Path $StageDir "assets"
New-Item -ItemType Directory -Path $StageAssets -Force | Out-Null
Copy-Item -Path "$PSScriptRoot\assets\*" -Destination $StageAssets -Force

# Render AppxManifest.xml with Partner Center Identity
$Manifest = Get-Content (Join-Path $PSScriptRoot "AppxManifest.xml") -Raw
$Manifest = $Manifest.Replace("REPLACE-WITH-PARTNER-CENTER-PACKAGE-NAME", $PackageName)
$Manifest = $Manifest.Replace("CN=REPLACE-WITH-PARTNER-CENTER-PUBLISHER-ID", $Publisher)
$Manifest = $Manifest.Replace("<PublisherDisplayName>Photo Studio Tools</PublisherDisplayName>", "<PublisherDisplayName>$PublisherDisplayName</PublisherDisplayName>")
$Manifest = $Manifest.Replace('Version="1.0.0.0"', "Version=`"$Version`"")
Set-Content -Path (Join-Path $StageDir "AppxManifest.xml") -Value $Manifest -Encoding UTF8

$MsixPath = Join-Path $OutDir "PassportPhotoFinder-$Version-x64.msix"
& $MakeAppx pack /d $StageDir /p $MsixPath /o

Write-Host "MSIX package ready for Microsoft Partner Center upload: $MsixPath" -ForegroundColor Green
