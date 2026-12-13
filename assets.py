"""Fetch only the three upstream files expected by this version."""

import hashlib
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ASSETS = {
    "detector.zip": (
        "https://zenodo.org/records/24790698/files/camera_trap__detector__MDV6-yolov10-c.zip",
        "7ea290e7d110e2e644426554413286b44cd573a33cde2b4482e14efc4da5a920",
    ),
    "dog.jpg": (
        "https://raw.githubusercontent.com/pytorch/hub/master/images/dog.jpg",
        "f3f87bb8ab3c26c7ecfd3ac60421d7f32b0503d1d6c5baf8bac42ed93d86351a",
    ),
    "bus.jpg": (
        "https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/assets/bus.jpg",
        "c02019c4979c191eb739ddd944445ef408dad5679acab6fd520ef9d434bfbc63",
    ),
}


class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise RuntimeError("Asset redirect requires HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def verified_asset(name, directory):
    url, digest = ASSETS[name]
    path = Path(directory) / name
    if path.is_file():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Invalid cached {name}. Move it aside and retry.")
        return path
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    print("Downloading and verifying", name, flush=True)
    if urlsplit(url).scheme != "https":
        raise RuntimeError("Asset URL requires HTTPS")
    client = urllib.request.build_opener(SecureRedirect())
    with client.open(url, timeout=60) as response:
        if not response.geturl().startswith("https://"):
            raise RuntimeError("An asset download redirected away from HTTPS")
        data = response.read(12_000_000)
    if hashlib.sha256(data).hexdigest() != digest:
        raise RuntimeError(f"Downloaded {name} failed SHA-256 verification")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
    Path(temp.name).replace(path)
    return path
