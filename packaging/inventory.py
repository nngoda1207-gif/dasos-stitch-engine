"""Writes licences/DEPENDENCY_INVENTORY.txt from the installed package metadata.
Run in the environment being packaged, so the versions and licence fields are real, not remembered.
Usage: python packaging/inventory.py"""

from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Distributions that are shipped in the Windows bundle, plus the build tool and test-only tools
# that are recorded for completeness but not shipped.
SHIPPED = ["PySide6", "shiboken6", "PySide6-Essentials", "PySide6-Addons", "numpy", "scipy",
           "scikit-image", "Pillow"]
BUILD_ONLY = ["pyinstaller", "pytest", "PyYAML"]


def describe(name: str) -> dict:
    try:
        md = metadata.metadata(name)
    except metadata.PackageNotFoundError:
        return {"name": name, "version": "NOT INSTALLED", "license": "", "classifiers": []}
    lic = md.get("License-Expression") or md.get("License") or ""
    if "\n" in lic:            # some packages put the whole licence text in this field
        lic = ""
    classifiers = [c.replace("License :: ", "") for c in (md.get_all("Classifier") or [])
                   if c.startswith("License ::")]
    return {"name": name, "version": md.get("Version", "?"), "license": lic.strip()[:200],
            "classifiers": classifiers}


def main() -> int:
    import platform
    import sys
    lines = ["DEPENDENCY INVENTORY (generated from installed metadata)",
             f"Python {sys.version.split()[0]} on {platform.system()} {platform.machine()}",
             "Regenerate on the Windows build machine before release: python packaging/inventory.py",
             "", "SHIPPED IN THE APPLICATION BUNDLE"]
    for name in SHIPPED:
        d = describe(name)
        lines.append(f"  {d['name']:<20} {d['version']:<12} {d['license'] or '(see classifiers)'}")
        for c in d["classifiers"]:
            lines.append(f"  {'':<20} {'':<12} classifier: {c}")
    lines += ["", "BUILD AND TEST TOOLS (not shipped)"]
    for name in BUILD_ONLY:
        d = describe(name)
        lines.append(f"  {d['name']:<20} {d['version']:<12} {d['license'] or '(see classifiers)'}")
    out = ROOT / "licences" / "DEPENDENCY_INVENTORY.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
