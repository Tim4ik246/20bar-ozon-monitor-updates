20BAR OZON MONITOR - WINDOWS INSTALLATION
========================================

WHAT THIS PACKAGE DOES
----------------------
- Installs the dashboard for the currently signed-in Windows user.
- Creates an isolated Python environment and installs required libraries.
- Creates Desktop and Start Menu shortcuts.
- Asks each Windows user for their own MySQL connection details.
- Stores database passwords in that Windows user's Windows Credential Manager.
- Includes an optional in-app update checker and automatic updater.

STEP 1 - CHECK PYTHON
---------------------
Install Python 3.12 or 3.13 if it is not already installed:
https://www.python.org/downloads/windows/
During installation, enable "Add Python to PATH".

STEP 2 - EXTRACT THE PACKAGE
---------------------------
Extract the complete ZIP to a normal folder. Do not run BAT files from inside
Windows' ZIP preview.

STEP 3 - INSTALL
----------------
Double-click Install_20BAR.bat and follow the messages. It installs the app to:
%LOCALAPPDATA%\Programs\20BAR Ozon Monitor
It creates a Desktop shortcut and a Start Menu shortcut. Internet access may be
required to download Python libraries from PyPI.

STEP 4 - FIRST LAUNCH
---------------------
Open the "20BAR Ozon Monitor" Desktop shortcut. On first launch, enter the
MySQL host, port, database name, your own username and password. The app tests
SELECT 1 before saving the connection settings.

STEP 5 - SECURITY AND MULTIPLE COLLEAGUES
-----------------------------------------
Each colleague should use a separate Windows login and a separate read-only
MySQL account. Non-secret database settings are stored under that user's
%APPDATA%\20BAR\OzonSalesMonitor folder. The password is stored in that
Windows user's Credential Manager.

The dashboard is read-only. It does not update Product, Sale, Product_History,
WBLink or Ozon prices. Grant users only the SELECT permissions required by
your organisation's database policy.

STEP 6 - OPTIONAL AUTOMATIC UPDATES
-----------------------------------
The sidebar has an "App updates" section. Updates use a central HTTPS JSON
manifest. The app checks its version, downloads the update ZIP, verifies its
SHA-256 checksum, then runs the Windows updater. The dashboard closes for a few
seconds, installs the files and restarts. The updater does not replace the
per-user database connection JSON or Windows Credential Manager password.

IMPORTANT: the update channel is not preconfigured in this starter package,
because the organisation's GitHub repository address has not been supplied.
There are two ways to set it up:

A) BEST FOR A TEAM - configure once before initial distribution
   1. Create a PUBLIC GitHub repository for releases, for example
      20bar-ozon-monitor-updates.
   2. Open update_channel.json in this package.
   3. Set manifest_url to:
      https://raw.githubusercontent.com/OWNER/REPOSITORY/main/latest.json
      Replace OWNER/REPOSITORY with the actual GitHub path.
   4. Save the file, then send this full installer ZIP to colleagues.
      Everyone will receive the shared update source automatically.

B) USERS ALREADY INSTALLED - set it once in the app
   1. Open the app and expand "App updates" in the left sidebar.
   2. Paste the same HTTPS manifest URL into "Update manifest URL".
   3. Click "Save update source". It is saved for that Windows user.

PUBLISHING A NEW VERSION (ADMINISTRATOR)
----------------------------------------
1. Make the code changes in app.py.
2. Increase APP_VERSION near the top of app.py (for example 1.3.0 to 1.3.1).
3. Copy the new app.py into this package folder, and update any changed helper
   files such as update_utils.py, requirements.txt or Run_20BAR.bat.
4. Run BUILD_UPDATE_PACKAGE.bat.
5. Enter the public GitHub repository as OWNER/REPOSITORY and release notes.
   The script creates release_build/20BAR_Ozon_Monitor_Update.zip,
   release_build/latest.json and release_build/update_channel.json. It prints
   the SHA-256 checksum and writes PUBLISH_INSTRUCTIONS.txt.
6. In GitHub, create a Release with tag vVERSION, upload the generated
   20BAR_Ozon_Monitor_Update.zip and publish the release.
7. Copy release_build/latest.json to the ROOT of the repository's main branch,
   replacing the previous latest.json, then commit the change.
8. Colleagues can now open the app, expand "App updates" and click
   "Check for updates". They choose "Download and install update" when ready.

Use a PUBLIC repository if colleagues must update without authenticating to
GitHub. The update repository contains application code only: never upload
MySQL credentials, database exports, customer data or private logs. Keep the
manifest and release URLs HTTPS. The app checks the ZIP checksum before use.

STEP 7 - DAILY USE
------------------
Open the Desktop shortcut. The local dashboard listens only on 127.0.0.1. Close
the console window to stop the app.

CHANGE DATABASE LOGIN
---------------------
Use "Изменить подключение" in the sidebar. The new password will be saved in
the current Windows user's Credential Manager.

TROUBLESHOOTING
---------------
- Python not found: install Python 3.12/3.13 and rerun Install_20BAR.bat.
- Library installation failed: check internet access and access to pypi.org.
- Database connection failed: verify host, port, database, username, password,
  VPN/network access and MySQL permissions with the administrator.
- Update check says not configured: set the HTTPS URL as described above.
- Update check fails: verify the public latest.json URL and internet access.
- Update installation failed: inspect %LOCALAPPDATA%\20BAR Ozon Monitor\update.log.
- If an update cannot start, run Install_20BAR.bat from the full installer package
  to repair/reinstall the current version; personal credentials remain separate.

UNINSTALL
---------
For the ZIP/BAT install, delete:
%LOCALAPPDATA%\Programs\20BAR Ozon Monitor
Then remove the Desktop and Start Menu shortcuts. Saved credentials are separate
and can be removed from Windows Credential Manager by the user or IT admin.

WHAT IS INSIDE THIS ZIP
-----------------------
- app.py: complete Streamlit dashboard.
- update_utils.py: update manifest, version, ZIP and checksum checks.
- Update_20BAR.ps1: detached updater used on Windows.
- update_channel.json: shared update URL setting; initially blank.
- Install_20BAR.bat / Install_Libraries.bat: installer and dependency setup.
- Run_20BAR.bat: dashboard launcher.
- BUILD_UPDATE_PACKAGE.bat / build_update_package.py: administrator release builder.
- 20BAR_Ozon_Monitor.iss / Build_Installer.bat: optional classic Setup.exe build.
- START_HERE.txt: quick-start guide.
