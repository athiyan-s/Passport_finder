@echo off
setlocal EnableDelayedExpansion
echo ============================================================
echo   Building Passport Photo Finder (Windows App + Installer)
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10+ is required on this build PC.
    echo Download from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo [2/4] Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

echo [3/4] Verifying offline AI face models...
python download_models.py
if errorlevel 1 (
    echo [ERROR] Failed to verify AI models.
    pause
    exit /b 1
)

echo [4/4] Packaging standalone Windows executable with PyInstaller...
pyinstaller --clean --noconfirm passport_finder.spec
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)

echo.
echo Standalone app built: dist\PassportPhotoFinder\PassportPhotoFinder.exe
echo.

REM Locate Inno Setup Compiler (ISCC.exe) to build the installable Setup .exe
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    where iscc >nul 2>nul
    if not errorlevel 1 set "ISCC=iscc"
)

if "%ISCC%"=="" (
    echo Inno Setup 6 not found. Attempting to install via winget...
    where winget >nul 2>nul
    if not errorlevel 1 (
        winget install --id JRSoftware.InnoSetup -e --accept-source-agreements --accept-package-agreements
        if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
        if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
    )
)

if not "%ISCC%"=="" (
    echo Building Windows Setup Installer (.exe)...
    "%ISCC%" installer\passport_finder.iss
    if not errorlevel 1 (
        echo.
        echo ============================================================
        echo   SUCCESS! Windows Installer ready:
        echo   dist\installer\PassportPhotoFinder-Setup-1.0.0.exe
        echo ============================================================
        pause
        exit /b 0
    )
)

echo.
echo ============================================================
echo   Standalone App Built Successfully!
echo   Run directly: dist\PassportPhotoFinder\PassportPhotoFinder.exe
echo.
echo   To also create the Setup Installer .exe, install Inno Setup 6
echo   from https://jrsoftware.org/isinfo.php and re-run this script.
echo ============================================================
pause
