"""Native camera input for Linux and macOS. No Python dependencies."""

import base64
import http.cookiejar
import shutil
import subprocess
import urllib.parse
import urllib.request


def scan_start(data):
    # Walk length-delimited headers so EXIF thumbnails cannot terminate a frame.
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 255:
            return 2
        marker = data[pos + 1]
        if marker == 255:
            pos += 1
            continue
        length = int.from_bytes(data[pos + 2 : pos + 4], "big")
        if length < 2:
            raise ValueError("Invalid JPEG segment")
        pos += length + 2
        if marker == 218:
            return pos
    return None


def jpegs(stream):
    data = bytearray()
    while True:
        chunk = stream.read1(32768)
        if not chunk:
            raise EOFError("Camera disconnected")
        data.extend(chunk)
        while True:
            start = data.find(b"\xff\xd8")
            if start == -1:
                del data[:-1]
                break
            if start:
                del data[:start]
            scan = scan_start(data)
            end = data.find(b"\xff\xd9", scan) if scan else -1
            if end < 0:
                if len(data) > 2_000_000:
                    raise ValueError("Use 720p or lower for the camera")
                break
            yield bytes(data[: end + 2])
            del data[: end + 2]


def command(cfg):
    kind, source = cfg["kind"], cfg.get("source", "")
    if kind == "pi":
        program = shutil.which("rpicam-vid") or shutil.which("libcamera-vid")
        if not program:
            raise RuntimeError("Install rpicam-apps-lite on the Pi")
        return [
            program,
            "-n",
            "-t",
            "0",
            "--codec",
            "mjpeg",
            "--width",
            "1280",
            "--height",
            "720",
            "--framerate",
            "10",
            "-o",
            "-",
        ]
    ff = shutil.which("ffmpeg")
    if not ff:
        raise RuntimeError("Install FFmpeg for this camera")
    args = [ff, "-nostdin", "-hide_banner", "-loglevel", "error"]
    if kind == "linux":
        args += ["-f", "v4l2", "-i", source]
    elif kind == "mac":
        args += ["-f", "avfoundation", "-framerate", "30", "-i", source + ":none"]
    elif kind == "rtsp":
        args += ["-rtsp_transport", "tcp", "-i", source]
    else:
        raise ValueError("Unknown source type")
    return args + [
        "-an",
        "-vf",
        "fps=5,scale=w=1280:h=720:force_original_aspect_ratio=decrease",
        "-q:v",
        "5",
        "-threads",
        "2",
        "-c:v",
        "mjpeg",
        "-f",
        "image2pipe",
        "pipe:1",
    ]


def frames(cfg):
    kind = cfg["kind"]
    if kind in ("mjpeg", "picam"):
        url = cfg["source"].rstrip("/")
        jar = http.cookiejar.CookieJar()
        client = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar)
        )
        headers = {}
        if kind == "picam":
            form = urllib.parse.urlencode(
                {"username": cfg["login"], "password": cfg["password"]}
            )
            with client.open(url + "/login", form.encode(), timeout=12):
                if not list(jar):
                    raise PermissionError("Check camera login")
            url += "/stream"
        elif cfg.get("login"):
            pair = (cfg["login"] + ":" + cfg["password"]).encode()
            headers["Authorization"] = "Basic " + base64.b64encode(pair).decode()
        request = urllib.request.Request(url)
        for key, value in headers.items():
            request.add_unredirected_header(key, value)
        with client.open(request, timeout=15) as stream:
            if "multipart/" not in stream.headers.get("Content-Type", "").lower():
                raise ValueError("Enter the MJPEG stream address")
            yield from jpegs(stream)
        return
    process = subprocess.Popen(
        command(cfg), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    )
    try:
        yield from jpegs(process.stdout)
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
