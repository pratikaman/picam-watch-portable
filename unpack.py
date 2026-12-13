"""Verify the distributed model before extracting the bundled files."""

import hashlib
import zipfile
from pathlib import Path

data = Path("detector.zip")
if (
    hashlib.sha256(data.read_bytes()).hexdigest()
    != "7ea290e7d110e2e644426554413286b44cd573a33cde2b4482e14efc4da5a920"
):
    raise SystemExit("Invalid detector bundle. Download the release again.")
with zipfile.ZipFile(data) as bundle:
    bundle.extractall(".")
