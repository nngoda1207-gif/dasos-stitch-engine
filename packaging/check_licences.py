"""Fails the packaging step if required licence material is missing, is a placeholder, or is not the
expected licence text.
Usage: python packaging/check_licences.py  (exit 0 = ready, 1 = not ready)"""

import sys
from pathlib import Path

LICENCES = Path(__file__).resolve().parents[1] / "licences"
REQUIRED = ("NOTICE.txt", "THIRD_PARTY_NOTICES.txt", "LGPL-3.0.txt", "GPL-3.0.txt", "DEPENDENCY_INVENTORY.txt")
LGPL_MARKERS = ("GNU LESSER GENERAL PUBLIC LICENSE", "Version 3, 29 June 2007")


def problems(licences_dir: Path = LICENCES) -> list[str]:
    out = []
    for name in REQUIRED:
        p = licences_dir / name
        if not p.exists():
            out.append(f"missing: {name}")
    gpl = licences_dir / "GPL-3.0.txt"
    if gpl.exists() and "GNU GENERAL PUBLIC LICENSE" not in gpl.read_text(encoding="utf-8", errors="replace"):
        out.append("licences/GPL-3.0.txt does not look like the GPL text")
    lgpl = licences_dir / "LGPL-3.0.txt"
    if lgpl.exists():
        text = lgpl.read_text(encoding="utf-8", errors="replace")
        if "PLACEHOLDER" in text:
            out.append("licences/LGPL-3.0.txt is still the placeholder: insert the official LGPLv3 text")
        elif not all(m in text for m in LGPL_MARKERS):
            out.append("licences/LGPL-3.0.txt does not look like the official LGPLv3 text")
    return out


def main() -> int:
    found = problems()
    if found:
        print("LICENCE CHECK FAILED:")
        for item in found:
            print("  -", item)
        return 1
    print("LICENCE CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
