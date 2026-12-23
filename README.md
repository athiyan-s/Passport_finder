# Passport Photo Finder

A standalone Windows desktop application (PySide6 + 100% Offline OpenCV AI) built for photo studios to instantly locate a customer's original passport photo or ready-to-print passport sheet using a scanned print as reference.

## Key Features

- **100% Offline Face Recognition (YuNet + SFace ONNX)**: Matches scanned/printed passport photos accurately despite color shifts, scanner margins, lighting differences, tight cropping, or sideways/upside-down scans.
- **High-Accuracy > 90% Filtering & Passport Sheet Detection**: By default shows only matches strictly above **90%** (91%–100%), automatically detects and badges ready-to-print multi-copy **Passport Sheets** (e.g., `Sheet (8x)`), and ranks them ahead of raw camera photos (`DSC_*`).
- **Date-Priority Live Search**:
  - **Latest → Oldest** (default): Immediately scans the newest studio folders first and works backwards in time.
  - **Around Estimated Date**: Enter the customer's approximate photo date (and optional `± days` range) to start from the closest folders and expand outward.
- **Live Streaming Results + Automatic SQLite Cache**: Matches appear live as folders are crawled, and every analyzed photo is cached locally so repeat searches finish in under a second.
- **Windows File Explorer Integration**: Click **Show in Explorer** on any match card (or inside the Side-by-Side Compare view) to open Windows File Explorer directly to the folder with the exact photo highlighted.

---

## Building the Windows Installer (`PassportPhotoFinder-Setup-1.0.0.exe`)

Because PyInstaller and Inno Setup build native Windows PE executables, the `.exe` installer must be built on Windows (either directly on a Windows PC or automatically via GitHub Actions).

### Option A — Build Directly on Any Windows 10 / 11 PC (One Click)

1. Copy this project folder onto a Windows 10/11 PC with Python 3.10+ installed.
2. Double-click **`build_windows.bat`**.
3. It automatically:
   - Installs all Python dependencies & verifies the offline AI models
   - Builds the standalone app (`dist\PassportPhotoFinder\PassportPhotoFinder.exe`)
   - Installs Inno Setup 6 (via `winget` if not already installed) and compiles the Windows Setup Wizard:
     **`dist\installer\PassportPhotoFinder-Setup-1.0.0.exe`**
4. Copy **`PassportPhotoFinder-Setup-1.0.0.exe`** to any studio PC and double-click to install (creates Desktop & Start Menu shortcuts + Add/Remove Programs uninstaller — no Python or internet needed on studio PCs!).

### Option B — Build Automatically in the Cloud (No Windows PC Needed!)

1. Push this project folder to a GitHub repository.
2. Open the **Actions** tab → select **Build Windows Installer (.exe)** → click **Run workflow**.
3. In ~3 minutes, download **`PassportPhotoFinder-Setup-1.0.0.exe`** (and the portable ZIP) directly from the workflow's **Artifacts** section.

---

## Running from Source (Development)

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
python download_models.py
python main.py
```

## Running Tests

```bash
pytest -v
```
