# Licence compliance: status and evidence

Not legal advice. Each item lists what has been verified and what is still required. Distribution
is not authorised until the owner and an independent lawyer have reviewed this file.

## LGPL-3.0 obligations (Qt for Python, chosen option)

| Requirement | Status | Evidence |
|---|---|---|
| Dynamic linking: Qt is not compiled into the application | Met by design | PyInstaller one-folder build; the bundle contains separate `.dll` files (Linux proxy build: 42 separate Qt `.so` files) |
| Users can replace the Qt libraries | Met by design (not one-file) | `packaging/dasos.spec` uses COLLECT, not one-file; `tests/desktop/test_packaging.py` checks this |
| Full LGPL-3.0 licence text shipped | Met | `licences/LGPL-3.0.txt`, checksum in `licences/LGPL-3.0.SOURCE.txt` |
| GPL-3.0 text shipped (LGPL refers to it) | Met | `licences/GPL-3.0.txt` |
| Licence files reach the user's machine | Met in the installer script; not yet verified on Windows | `packaging/installer.iss` copies `licences\` beside the executable |
| Versions of the Qt and PySide6 code shipped identified | Met (Linux inventory) | `licences/DEPENDENCY_INVENTORY.txt`; regenerate on the Windows build machine |
| Source of the shipped Qt/PySide6 versions available | **Pending** | Confirm the upstream source locations and the offer period before release |
| Notice of the LGPL choice in the product | Met | `licences/NOTICE.txt`, About dialog |
| No modifications to Qt or PySide6 | Met (none made) | Confirm before each release |

## Licence text provenance

- LGPL-3.0: identical copies in two GitHub-hosted sources (Qt project and SPDX licence list), compared
  after whitespace normalisation. **Not yet compared with the FSF copy at gnu.org** (unreachable from the build
  environment). Do this comparison before the first commercial release.
- GPL-3.0: Qt project copy. Not cross-checked against gnu.org.

## Other components

Listed with licence and version in `licences/THIRD_PARTY_NOTICES.txt`. These come from installed
metadata, not from memory. The Windows build must regenerate the inventory.

## Items that remain with the owner

- Commercial distribution decision (LGPL route versus a Qt commercial licence).
- Code-signing certificate.
- Terms of sale, privacy policy and support terms.
- Trademark check for "DASOS".
- Independent legal review.
