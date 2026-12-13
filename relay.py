"""Standard-library camera relay and email outbox. No inference on the camera."""

import base64
import datetime as dt
import email.policy
import email.utils
import hashlib
import hmac
import json
import os
import signal
import smtplib
import ssl
import struct
import subprocess
import threading
import time
import uuid
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import capture

HOME = Path.home() / ".local/share/picam-watch"
SERVER = Path.home() / ".local/share/picam-watch-server"
CONFIG = HOME / "settings.json"
OUTBOX = HOME / "outbox"


def connect(cfg):
    if cfg["server"] == "local":
        command = ["sh", str(SERVER / "server.sh"), "run"]
    else:
        command = [
            "ssh",
            "-T",
            "-F",
            "/dev/null",
            "-p",
            str(cfg["port"]),
            "-i",
            str(HOME / "identity"),
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ConnectTimeout=15",
            "-o",
            "ServerAliveInterval=10",
            "-o",
            "ServerAliveCountMax=2",
            cfg["server"],
            "picam-watch",
        ]
    return subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def exchange(proc, jpg):
    if not 100 <= len(jpg) <= 2_000_000:
        raise ValueError("Camera JPEG outside size limits")
    proc.stdin.write(struct.pack("!I", len(jpg)) + jpg)
    proc.stdin.flush()
    header = proc.stdout.readline(16384)
    if not header:
        raise ConnectionError("Detector exited. Check server access and runtime.")
    info = json.loads(header)
    size = info["size"]
    if not 0 <= size <= 3_000_000 or not set(info["types"]) <= {"animal", "person"}:
        raise ValueError("Invalid detector reply")
    photo = proc.stdout.read(size)
    if size and (
        len(photo) != size
        or not photo.startswith(b"\xff\xd8")
        or not photo.endswith(b"\xff\xd9")
    ):
        raise ValueError("Incomplete event image")
    return info, photo


def message(cfg, result, photo, stamp):
    msg = EmailMessage()
    msg["From"] = cfg["sender"]
    msg["To"] = cfg["recipient"]
    msg["Message-ID"] = email.utils.make_msgid()
    msg["Date"] = email.utils.format_datetime(stamp)
    msg["Subject"] = (
        "Pi Cam | " + " and ".join(result["types"]).capitalize() + " movement"
    )
    msg.set_content(
        stamp.strftime("%Y-%m-%d %H:%M:%S %Z") + "\n" + result["description"]
    )
    msg.add_attachment(
        photo,
        maintype="image",
        subtype="jpeg",
        filename=stamp.strftime("camera-%Y%m%d-%H%M%S.jpg"),
    )
    return msg.as_bytes(policy=email.policy.SMTP)


def smtp(cfg):
    client = smtplib.SMTP_SSL(
        cfg["smtp"], cfg["smtp_port"], timeout=25, context=ssl.create_default_context()
    )
    try:
        client.login(cfg["sender"], cfg["secret"])
    except Exception:
        client.close()
        raise
    return client


def outbox(cfg):
    # A recipient change must never reroute earlier camera images.
    route = json.dumps([cfg["sender"], cfg["recipient"], cfg["smtp"], cfg["smtp_port"]])
    return OUTBOX / hashlib.sha256(route.encode()).hexdigest()


def enqueue(cfg, data):
    folder = outbox(cfg)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if len(list(folder.glob("*.eml"))) >= 100:
        print("Outbox full. Dropping new alert.", flush=True)
        return
    dest = folder / f"{time.time_ns()}-{uuid.uuid4().hex}.eml"
    tmp = dest.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)


def send_next(cfg):
    files = sorted(outbox(cfg).glob("*.eml"))
    if not files:
        return False
    client = smtp(cfg)
    try:
        client.sendmail(cfg["sender"], [cfg["recipient"]], files[0].read_bytes())
    finally:
        client.close()
    files[0].unlink()
    return True


def deliver(cfg):
    retry = 5
    while True:
        try:
            if not send_next(cfg):
                time.sleep(1)
                continue
            print("SMTP accepted alert", flush=True)
            retry = 5
        except Exception as error:
            print(f"Mail retry in {retry}s ({type(error).__name__})", flush=True)
            time.sleep(retry)
            retry = min(retry * 2, 300)


class Camera:
    def __init__(self, cfg):
        self.cfg = cfg
        self.changed = threading.Condition()
        self.latest = None
        self.error = None

    def read(self):
        try:
            for jpg in capture.frames(self.cfg):
                with self.changed:
                    self.latest = (
                        time.monotonic(),
                        dt.datetime.now().astimezone(),
                        jpg,
                    )
                    self.changed.notify_all()
        except Exception as error:
            with self.changed:
                self.error = error
                self.changed.notify_all()

    def next(self, last):
        with self.changed:
            if not self.changed.wait_for(
                lambda: self.error or (self.latest and self.latest[0] > last), 25
            ):
                raise TimeoutError("No new frame")
            if self.error:
                raise self.error
            return self.latest


def viewer(camera, password, port=8765):
    expected = b"Basic " + base64.b64encode(("camera:" + password).encode())

    class Preview(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/":
                self.send_error(404)
                return
            if self.headers.get("Host", "").split(":")[0] not in {
                "localhost",
                "127.0.0.1",
            }:
                self.send_error(403)
                return
            auth = self.headers.get("Authorization", "").encode()
            if not hmac.compare_digest(auth, expected):
                self.send_response(401)
                self.send_header(
                    "WWW-Authenticate", 'Basic realm="Camera", charset="UTF-8"'
                )
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header(
                "Content-Type", "multipart/x-mixed-replace; boundary=frame"
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            last = 0
            try:
                while True:
                    last, _, jpg = camera.next(last)
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(jpg)).encode()
                        + b"\r\n\r\n"
                        + jpg
                        + b"\r\n"
                    )
            except (OSError, EOFError):
                return

    http = ThreadingHTTPServer(("127.0.0.1", port), Preview)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    return http


def close(proc):
    try:
        proc.stdin.close()
    except BrokenPipeError:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.terminate()
        proc.wait(timeout=5)


def monitor():
    if (
        CONFIG.is_symlink()
        or CONFIG.stat().st_mode & 0o077
        or CONFIG.stat().st_uid != os.getuid()
    ):
        raise PermissionError(
            "The settings file must be private and owned by the current account"
        )
    cfg = json.loads(CONFIG.read_text())
    OUTBOX.mkdir(exist_ok=True, mode=0o700)
    camera = Camera(cfg["camera"])
    threading.Thread(target=camera.read, daemon=True).start()
    threading.Thread(target=deliver, args=(cfg["mail"],), daemon=True).start()
    if cfg.get("viewer"):
        viewer(camera, cfg["preview_password"])
    proc = connect(cfg)
    last = 0
    started = time.monotonic()
    count = 0
    try:
        while True:
            before = time.monotonic()
            last, stamp, jpg = camera.next(last)
            signal.alarm(60)
            info, photo = exchange(proc, jpg)
            signal.alarm(0)
            if photo:
                enqueue(cfg["mail"], message(cfg["mail"], info, photo, stamp))
                print("Queued event:", ", ".join(info["types"]), flush=True)
            count += 1
            duration = time.monotonic() - started
            if count == 1 or duration >= 60:
                print(
                    f"Analyzing live video. Inference {info['ms']} ms. {count / duration:.2f} fps.",
                    flush=True,
                )
                if duration >= 60:
                    count = 0
                    started = time.monotonic()
            time.sleep(max(0, 1 / cfg.get("fps", 2) - (time.monotonic() - before)))
    finally:
        close(proc)


if __name__ == "__main__":
    os.umask(0o077)
    monitor()
