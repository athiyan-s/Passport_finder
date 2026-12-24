# Publishing Passport Photo Finder to the Microsoft Store

Passport Photo Finder supports **both** Microsoft Store submission options, and automatically detects Store (MSIX) installations at runtime so OTA `.exe` self-updates are disabled on Store installs (required by Microsoft Store Policy 10.2.7 — Microsoft Store manages updates for Store-installed apps natively).

---

## Option 1 — Submit the Win32 Installer Directly (Fastest)

Microsoft Store accepts Win32 `.exe` installers directly via Partner Center:
1. Create a developer account at [Microsoft Partner Center](https://partner.microsoft.com/dashboard).
2. Reserve the app name **Passport Photo Finder** and choose **EXE or MSI** as the package type.
3. Publish a verified release on GitHub (`v1.0.0`) so `PassportPhotoFinder-Setup-1.0.0.exe` has a stable HTTPS URL.
4. Provide the installer download URL and silent install switches:
   - Silent install parameters: `/VERYSILENT /NORESTART`
5. Upload screenshots and the Store logo assets from `store/assets/`, then submit for certification.

---

## Option 2 — Submit an MSIX Package (Native Store Updates)

1. In Partner Center → **Product Identity**, copy your assigned **Package/Identity/Name**, **Publisher**, and **PublisherDisplayName**.
2. On Windows (after running `build_windows.bat`), run:
   ```powershell
   .\store\build_msix.ps1 `
     -PackageName "YourAssigned.PackageName" `
     -Publisher "CN=YOUR-ASSIGNED-GUID" `
     -PublisherDisplayName "Your Publisher Name" `
     -Version "1.0.0.0"
   ```
3. Upload the generated `dist\store\PassportPhotoFinder-1.0.0.0-x64.msix` to Partner Center (Microsoft signs Store-submitted MSIX packages automatically).
4. Because `app/updater.py` detects MSIX via `GetCurrentPackageFullName`, Store users will see **"Update in Microsoft Store"** instead of downloading an external `.exe`.
