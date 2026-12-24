# Passport Photo Finder

An open-source Windows desktop application (PySide6 + 100% Offline OpenCV AI) built for photo studios to instantly locate a customer's original passport photo or ready-to-print passport sheet using a scanned print as reference.

## Key Features

- **100% Offline Face Recognition (YuNet + SFace ONNX)**: Matches scanned/printed passport photos accurately despite color shifts, scanner margins, lighting differences, tight cropping, or sideways/upside-down scans.
- **High-Accuracy > 90% Filtering & Passport Sheet Detection**: Shows only matches strictly above **90%** (91%–100%) by default, automatically detects and badges ready-to-print multi-copy **Passport Sheets** (e.g., `Sheet (8x)`), and ranks them ahead of raw camera photos (`DSC_*`).
- **Date-Priority Live Search**:
  - **Latest → Oldest** (default): Immediately scans the newest studio folders first and works backwards in time.
  - **Around Estimated Date**: Enter the customer's approximate photo date (and optional `± days` range) to start from the closest folders and expand outward.
- **Live Streaming Results + Automatic SQLite Cache**: Matches appear live as folders are crawled, and every analyzed photo is cached locally so repeat searches finish in under a second.
- **Windows File Explorer Integration**: Click **Show in Explorer** on any match card (or inside the Side-by-Side Compare view) to open Windows File Explorer directly to the folder with the exact photo highlighted.
- **In-App OTA Auto-Updates (Offline-Safe & Store-Compliant)**:
  - Quietly checks GitHub Releases when internet is available (completely silent if offline).
  - Shows a non-intrusive **Update Available** banner; clicking **Update Now** downloads the verified Windows installer (SHA-256 checked), upgrades cleanly, and relaunches the app.
  - Automatically detects Microsoft Store (MSIX) installations and delegates updates to the Microsoft Store to stay 100% Store-policy compliant.

---

## Releasing an OTA Update (Maintainer-Approved Workflow)

No code change or contributor PR is ever published directly to users without maintainer approval:

1. Contributors submit Pull Requests → automated CI tests run (`.github/workflows/ci.yml`) → `@athiyan-s` is automatically notified for review via `.github/CODEOWNERS`.
2. When ready to release a new version:
   - Bump `__version__` in `app/__init__.py` (e.g. `"1.1.0"`) and commit to `main`.
   - Push a version tag:
     ```bash
     git tag v1.1.0
     git push origin v1.1.0
     ```
3. GitHub Actions builds **`PassportPhotoFinder-Setup-1.1.0.exe`**, the portable ZIP, and **`SHA256SUMS.txt`**, and saves them to a **Draft GitHub Release** (invisible to users).
4. Review the draft release on GitHub and click **Publish release** — studio PCs with internet will then see the in-app **Update Available** banner and can update in one click!

---

## Microsoft Store Publishing

See [store/STORE_PUBLISHING.md](store/STORE_PUBLISHING.md) for step-by-step instructions to publish via either:
- Direct Win32 `.exe` installer submission (`PassportPhotoFinder-Setup-*.exe`), or
- MSIX packaging using `store/AppxManifest.xml`, `store/assets/`, and `store/build_msix.ps1`.

---

## Building Locally on Windows 10 / 11

Double-click **`build_windows.bat`** on any Windows PC with Python 3.10+ to build `dist\PassportPhotoFinder\PassportPhotoFinder.exe` and `dist\installer\PassportPhotoFinder-Setup-<version>.exe`.

## Running from Source & Tests

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python download_models.py
python main.py
pytest -v
```

## Contributing & License

Open-source under the [MIT License](LICENSE). See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines and branch protection setup.
