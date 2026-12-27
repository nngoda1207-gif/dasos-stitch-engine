# Packaging (Windows)

1. Build the one-folder application:  `pyinstaller packaging/dasos.spec --noconfirm`
   Output: `dist/DASOS/DASOS.exe` plus the Qt DLLs as separate files (LGPLv3 requirement).
2. Check the licence material:        `python packaging/check_licences.py`
   The check fails if a required licence file is missing, or if `licences/LGPL-3.0.txt` is not the
   official LGPLv3 text (the official text is in place and verified; see `licences/LGPL-3.0.SOURCE.txt`).
3. Smoke test the bundle:             `dist\DASOS\DASOS.exe --smoke`
4. Build the installer (Inno Setup 6): `ISCC.exe packaging\installer.iss`
   Output: `dist/installer/DASOS-Digitizer-Setup-<version>-win64.exe`

Status: not yet verified on Windows. The GitHub Actions workflow runs steps 1 to 4 on a Windows
runner; a green run there is the first evidence the build works.

Licensing: see `licences/NOTICE.txt`. Distribution terms are provisional until independently reviewed.
