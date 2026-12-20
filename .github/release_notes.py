"""Write one version's section of CHANGELOG.md to a file, for the release page.

Usage: python .github/release_notes.py v1.1.1 notes.md
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
version = sys.argv[1].removeprefix("v")

app_version = re.search(r'"(.+?)"', (ROOT / "core/version.py").read_text(encoding="utf-8"))[1]
if app_version != version:
    sys.exit(f"The tag says {version} but core/version.py says {app_version}")

changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
section = re.search(rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)", changelog, re.M | re.S)
if not section:
    sys.exit(f"CHANGELOG.md has no entry for {version}")

Path(sys.argv[2]).write_text(section[1].strip() + "\n", encoding="utf-8")
