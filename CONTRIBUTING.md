# Contributing to Passport Photo Finder

Thank you for contributing to **Passport Photo Finder**! This project is open source under the MIT License, and **all changes require maintainer review and approval before being merged or published as an OTA / Store update**.

## How to Contribute

1. **Fork** the repository and create a feature branch from `main`:
   ```bash
   git checkout -b fix/my-improvement
   ```
2. **Develop & Test** locally:
   ```bash
   python -m venv .venv
   # Activate venv, then:
   pip install -r requirements.txt
   python download_models.py
   pytest -v
   ```
3. **Open a Pull Request** against `main`.
   - Automated CI tests run automatically on your PR.
   - The repository maintainer (`@athiyan-s`, configured via `.github/CODEOWNERS`) is notified automatically to review and approve every PR before merging.

## Release & OTA Update Approval Policy

- Merging a PR into `main` does **not** immediately push an update to studio users.
- Releases are built into a **Draft GitHub Release** (`.github/workflows/build-windows.yml`) with SHA-256 checksums (`SHA256SUMS.txt`).
- Only after the maintainer reviews the build artifacts and explicitly clicks **Publish release** on GitHub does the in-app OTA updater notify users that a new version is available.

## Maintainer Setup (One-Time GitHub Branch Protection)

To enforce review-before-merge on GitHub:
1. Open **Repository Settings → Branches → Add branch protection rule** for `main`.
2. Enable **Require a pull request before merging**.
3. Enable **Require review from Code Owners** (uses `.github/CODEOWNERS` → `@athiyan-s`).
4. Enable **Require status checks to pass before merging** → select `test`.
