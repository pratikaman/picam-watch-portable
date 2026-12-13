"""Interactive installation, initiated on the camera host."""

import argparse
import getpass
import io
import json
import os
import platform
import plistlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import warnings
from email.headerregistry import Address
from pathlib import Path
from urllib.parse import urlsplit

import capture
import relay
from assets import ASSETS, verified_asset
from relay import CONFIG, HOME, SERVER

ROOT = Path(__file__).resolve().parent
SERVER_FILES = (
    "Dockerfile",
    "requirements.txt",
    "installer.txt",
    "unpack.py",
    "server.sh",
    "detector.py",
    "detector.zip",
)
LABEL = "org.picamwatch.relay"
UNIT = "picam-watch-portable.service"
MAC = platform.system() == "Darwin"
PLIST = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")


def prompt(question, default=""):
    suffix = f" [{default}]" if default else ""
    while True:
        value = input(question + suffix + "  ").strip() or default
        if value:
            return value


def secret(question):
    while True:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            value = getpass.getpass(question + "  ")
        if value:
            return value


def yes(question, default=True):
    return prompt(question, "Y" if default else "N").lower().startswith("y")


def asset(name):
    if name in ASSETS:
        return verified_asset(name, HOME / "assets")
    if name not in SERVER_FILES:
        raise ValueError("Unknown installer file")
    return ROOT / name


def target(value):
    if value == "local":
        return value, 22
    match = re.fullmatch(
        r"([a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*)(?::([0-9]+))?", value
    )
    if not match or not 1 <= int(match[2] or 22) <= 65535:
        raise ValueError("Use username@hostname, username@hostname:port or local")
    return match[1], int(match[2] or 22)


def install_server(cfg, backend):
    if backend not in ("auto", "native", "docker"):
        raise ValueError("Unknown backend")
    local = cfg["server"] == "local"
    if local:
        SERVER.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in SERVER_FILES:
            shutil.copyfile(asset(name), SERVER / name)
        subprocess.run(
            ["sh", str(SERVER / "server.sh"), "install", backend], check=True
        )
        return
    key = HOME / "identity"
    if not key.exists():
        subprocess.run(
            [
                "ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-N",
                "",
                "-f",
                str(key),
                "-C",
                "picam-watch",
            ],
            check=True,
        )
    if not Path(str(key) + ".pub").exists():
        Path(str(key) + ".pub").write_bytes(
            subprocess.check_output(["ssh-keygen", "-y", "-f", str(key)])
        )
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as bundle:
        for name in SERVER_FILES:
            bundle.add(asset(name), arcname=name)
        bundle.add(str(key) + ".pub", arcname="camera.pub", recursive=False)
    remote = (
        'set -eu; umask 077; d="$HOME/.local/share/picam-watch-server"; '
        'mkdir -p "$d"; cd "$d"; tar -xf -; sh server.sh install '
        + shlex.quote(backend)
    )
    # Setup uses normal SSH login. Subsequent sessions use only the scoped device key.
    subprocess.run(
        [
            "ssh",
            "-T",
            "-o",
            "ConnectTimeout=20",
            "-p",
            str(cfg["port"]),
            cfg["server"],
            remote,
        ],
        input=payload.getvalue(),
        check=True,
    )


def demo(cfg):
    print("Checking person and animal detection with two sample photos...", flush=True)
    bus = asset("bus.jpg").read_bytes()
    dog = asset("dog.jpg").read_bytes()
    proc = relay.connect(cfg)
    try:
        signal.alarm(90)
        people, _ = relay.exchange(proc, bus)
        animal, image = relay.exchange(proc, dog)
        if people["count"] < 1 or "animal" not in animal["types"] or not image:
            raise RuntimeError("Unexpected sample result")
        result = HOME / "sample-result.jpg"
        result.write_bytes(image)
        print(
            f"Passed. {people['count']} detections in street scene. {animal['description']}"
        )
        print("Annotated sample:", result)
    finally:
        signal.alarm(0)
        relay.close(proc)


def camera_config():
    pi_program = shutil.which("rpicam-vid") or shutil.which("libcamera-vid")
    default = "1" if pi_program else "2"
    print("\n1  Raspberry Pi ribbon camera     2  Webcam (USB or built-in)")
    print("3  MJPEG stream                  4  RTSP stream")
    print("5  Existing Pi Cam web viewer")
    option = prompt("Select a camera", default)
    if option == "1":
        return {"kind": "pi"}
    if option == "2":
        return {
            "kind": "mac" if MAC else "linux",
            "source": prompt(
                "Camera index" if MAC else "Video device", "0" if MAC else "/dev/video0"
            ),
        }
    kind = {"3": "mjpeg", "4": "rtsp", "5": "picam"}.get(option)
    if not kind:
        raise ValueError("Choose a camera from 1 to 5")
    url = prompt(
        "Stream URL" if kind != "picam" else "Viewer base URL",
        "http://127.0.0.1:8080" if kind == "picam" else "",
    )
    parsed = urlsplit(url)
    if not parsed.hostname or parsed.scheme not in (
        ("rtsp", "rtsps") if kind == "rtsp" else ("http", "https")
    ):
        raise ValueError("Invalid stream address")
    if parsed.username or parsed.password:
        raise ValueError(
            "Avoid credentials in URLs. Use authenticated MJPEG or a local RTSP relay."
        )
    cfg = {"kind": kind, "source": url}
    if kind == "picam" or (
        kind == "mjpeg" and yes("HTTP Basic authentication?", False)
    ):
        if parsed.scheme != "https" and parsed.hostname not in (
            "127.0.0.1",
            "localhost",
            "::1",
        ):
            raise ValueError("Use HTTPS or a local SSH tunnel for camera credentials")
        cfg.update(login=prompt("Camera username"), password=secret("Camera password"))
    return cfg


def ensure_capture_tool(kind):
    if kind in ("picam", "mjpeg"):
        return
    if kind == "pi":
        if shutil.which("rpicam-vid") or shutil.which("libcamera-vid"):
            return
        package = "rpicam-apps-lite"
    else:
        if shutil.which("ffmpeg"):
            return
        package = "ffmpeg"
    if MAC and package == "ffmpeg" and shutil.which("brew"):
        cmds = [["brew", "install", package]]
    elif shutil.which("apt-get") and shutil.which("sudo"):
        cmds = [
            ["sudo", "apt-get", "update"],
            ["sudo", "apt-get", "install", "-y", package],
        ]
    else:
        raise RuntimeError(f"Install {package} for this camera and rerun setup.")
    if not yes(f"Install missing camera tool {package}?"):
        raise RuntimeError(f"Install {package} before setup.")
    for cmd in cmds:
        subprocess.run(cmd, check=True)


def check_camera(cfg):
    ensure_capture_tool(cfg["kind"])
    print("Checking for a live JPEG frame...", flush=True)
    stream = capture.frames(cfg)
    try:
        signal.alarm(25)
        frame = next(stream)
        if not 100 <= len(frame) <= 2_000_000:
            raise ValueError("Unsupported JPEG size. Choose a 720p source.")
    finally:
        signal.alarm(0)
        stream.close()
    print("Camera connected.")


def email_address(question):
    while True:
        value = prompt(question)
        try:
            address = Address(addr_spec=value)
            if (
                value.isascii()
                and address.addr_spec == value
                and address.username
                and "." in address.domain
                and re.fullmatch(r"[a-zA-Z0-9.-]+", address.domain)
                and not any(c.isspace() or c in ",;<>:" for c in value)
            ):
                return value
        except ValueError:
            pass
        print("Enter one complete email address, without a display name.")


def mail_config():
    sender = email_address("Sender email address")
    recipient = email_address("Recipient email address for alerts")
    gmail = sender.lower().endswith(("@gmail.com", "@googlemail.com")) or yes(
        "Does this sender use Google Workspace?", False
    )
    if gmail:
        host, port = "smtp.gmail.com", 465
        print("Use an app password from https://myaccount.google.com/apppasswords")
        while True:
            password = secret("Gmail app password (hidden)").replace(" ", "")
            if re.fullmatch(r"[a-zA-Z0-9]{16}", password):
                break
            print("Enter the 16-character app password. Spaces are optional.")
    else:
        host = prompt("SMTP hostname (implicit TLS)")
        port = int(prompt("SMTP TLS port", "465"))
        if not 1 <= port <= 65535:
            raise ValueError("Invalid SMTP port")
        password = secret("SMTP password (hidden)")
    cfg = {
        "sender": sender,
        "recipient": recipient,
        "smtp": host,
        "smtp_port": port,
        "secret": password,
    }
    relay.smtp(cfg).close()
    print("SMTP login verified. No test email was sent.")
    return cfg


def save_settings(cfg):
    with tempfile.NamedTemporaryFile(mode="w", dir=HOME, delete=False) as tmp:
        json.dump(cfg, tmp)
    Path(tmp.name).replace(CONFIG)


def mac_domain():
    return f"gui/{os.getuid()}"


def start_service():
    if MAC:
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        job = {
            "Label": LABEL,
            "ProgramArguments": [sys.executable, "-u", str(HOME / "relay.py")],
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 15,
            "EnvironmentVariables": {"PATH": os.environ["PATH"]},
            "StandardOutPath": str(HOME / "service.log"),
            "StandardErrorPath": str(HOME / "service.log"),
        }
        PLIST.write_bytes(plistlib.dumps(job))
        subprocess.run(
            ["launchctl", "bootout", mac_domain() + "/" + LABEL],
            stderr=subprocess.DEVNULL,
            check=False,
        )
        subprocess.run(["launchctl", "bootstrap", mac_domain(), str(PLIST)], check=True)
    else:
        if not shutil.which("systemctl"):
            raise RuntimeError(
                "No systemd user manager. Run ./Start.command run instead."
            )
        unit = Path.home() / ".config/systemd/user" / UNIT
        unit.parent.mkdir(parents=True, exist_ok=True)

        def esc(string):
            return string.replace("%", "%%").replace("\\", "\\\\").replace('"', '\\"')

        unit.write_text(f"""[Unit]
Description=Pi Cam Watch portable camera relay
StartLimitIntervalSec=0
[Service]
ExecStart="{esc(sys.executable)}" -u "{esc(str(HOME / "relay.py"))}"
Environment="PATH={esc(os.environ["PATH"])}"
Restart=always
RestartSec=15
UMask=0077
[Install]
WantedBy=default.target
""")
        for args in (["daemon-reload"], ["enable", UNIT], ["restart", UNIT]):
            subprocess.run(["systemctl", "--user", *args], check=True)
        if (
            shutil.which("loginctl")
            and subprocess.run(
                ["loginctl", "enable-linger", getpass.getuser()], check=False
            ).returncode
        ):
            print('For boot before login, run sudo loginctl enable-linger "$USER"')
    print("Background service requested. Check it with ./Start.command status")


def manage(action):
    if MAC:
        if action == "stop":
            subprocess.run(
                ["launchctl", "bootout", mac_domain() + "/" + LABEL], check=False
            )
            PLIST.unlink(missing_ok=True)
        else:
            subprocess.run(
                ["launchctl", "print", mac_domain() + "/" + LABEL], check=True
            )
    else:
        args = ["disable", "--now"] if action == "stop" else ["--no-pager", "status"]
        subprocess.run(["systemctl", "--user", *args, UNIT], check=True)


def timeout_handler(*_):
    raise TimeoutError("Timed out waiting for the camera or detector")


def main():
    os.umask(0o077)
    signal.signal(signal.SIGALRM, timeout_handler)
    parser = argparse.ArgumentParser(description="Pi Cam Watch")
    parser.add_argument(
        "action",
        nargs="?",
        default="setup",
        choices=["setup", "demo", "run", "start", "stop", "status"],
    )
    parser.add_argument(
        "--backend", choices=["auto", "docker", "native"], default="auto"
    )
    parser.add_argument("--server", help="user@host[:port] or local")
    args = parser.parse_args()
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    HOME.chmod(0o700)
    if args.action in ("stop", "status"):
        manage(args.action)
        return
    if args.action in ("run", "start"):
        if not CONFIG.exists():
            raise RuntimeError("Run setup first")
        if args.action == "start":
            start_service()
        else:
            relay.monitor()
        return
    print("Pi Cam Watch  /  portable setup", flush=True)
    if args.action == "demo":
        address = args.server or "local"
    else:
        if CONFIG.exists() and not yes(
            "Replace existing settings? Stop the previous service first.", False
        ):
            return
        address = args.server or prompt("Server SSH login (user@host or local)")
    server, port = target(address)
    cfg = {"server": server, "port": port}
    if args.action == "setup":
        cfg["camera"] = camera_config()
        check_camera(cfg["camera"])
    install_server(cfg, args.backend)
    demo(cfg)
    if args.action == "demo":
        return
    cfg["mail"] = mail_config()
    cfg["viewer"] = yes("Enable a local-only live preview on 127.0.0.1:8765?", False)
    if cfg["viewer"]:
        cfg["preview_password"] = secret(
            "Choose a separate local preview password (hidden)"
        )
        if len(cfg["preview_password"]) < 12:
            raise ValueError("Use at least 12 characters for the preview password")
    for name in ("capture.py", "relay.py"):
        shutil.copyfile(ROOT / name, HOME / name)
    save_settings(cfg)
    if cfg["viewer"]:
        print("Preview username camera at http://127.0.0.1:8765")
    auto = MAC or bool(shutil.which("systemctl"))
    if auto and yes("Start monitoring in the background and at login?"):
        start_service()
    else:
        print("Monitoring in this terminal. Press Ctrl+C to stop.")
        relay.monitor()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        print("Setup stopped:", type(error).__name__, file=sys.stderr)
        if isinstance(error, PermissionError):
            print("Check your device permissions and camera login.", file=sys.stderr)
        elif isinstance(error, EOFError):
            print(
                "Capture stopped. Check the camera index, permissions and whether another app owns the camera.",
                file=sys.stderr,
            )
        elif isinstance(error, subprocess.CalledProcessError):
            print(
                "The setup command failed. Check the messages above for details.",
                file=sys.stderr,
            )
        if isinstance(
            error,
            (
                RuntimeError,
                ValueError,
                TimeoutError,
                FileNotFoundError,
                ConnectionError,
            ),
        ):
            print(str(error), file=sys.stderr)
        print("See the troubleshooting section of README.md.", file=sys.stderr)
        sys.exit(1)
