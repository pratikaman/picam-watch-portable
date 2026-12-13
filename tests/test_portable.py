import datetime
import email
import io
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import capture
import relay
import setup


class Tests(unittest.TestCase):
    def test_camera_commands(self):
        with patch("capture.shutil.which", side_effect=lambda name: "/usr/bin/" + name):
            for kind, source, word in (
                ("mac", "1", "avfoundation"),
                ("linux", "/dev/video2", "v4l2"),
                ("pi", "", "--codec"),
                ("rtsp", "rtsp://host/1", "tcp"),
            ):
                self.assertIn(word, capture.command({"kind": kind, "source": source}))

    def test_protocol(self):
        jpg = b"\xff\xd8" + b"x" * 100 + b"\xff\xd9"
        data = io.BytesIO(b"x" * 32767 + jpg + b"\r\n" + jpg)
        iterator = capture.jpegs(data)
        self.assertEqual(next(iterator), jpg)
        self.assertEqual(next(iterator), jpg)

    def test_mjpeg_and_cookie(self):
        dog = b"\xff\xd8" + b"x" * 200 + b"\xff\xd9"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Set-Cookie", "session=fixture; Path=/")
                self.end_headers()

            def do_GET(self):
                if (
                    self.path == "/stream"
                    and self.headers.get("Cookie") != "session=fixture"
                ):
                    self.send_error(403)
                    return
                self.send_response(200)
                self.send_header(
                    "Content-Type", "multipart/x-mixed-replace; boundary=frame"
                )
                self.end_headers()
                self.wfile.write(
                    b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + dog + b"\r\n"
                )

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for kind in ("mjpeg", "picam"):
                stream = capture.frames(
                    {
                        "kind": kind,
                        "source": f"http://127.0.0.1:{server.server_port}",
                        "login": "user",
                        "password": "fixture",
                    }
                )
                self.assertEqual(next(stream), dog)
                stream.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_settings_and_outbox(self):
        self.assertEqual(setup.target("pi@home.local:2222"), ("pi@home.local", 2222))
        for invalid in ("-o@host", "pi@a;uname", "bad@host:99999"):
            self.assertRaises(ValueError, setup.target, invalid)
        cfg = {
            "sender": "sender@example.org",
            "recipient": "me@example.org",
            "smtp": "smtp.example.org",
            "smtp_port": 465,
        }
        stamp = datetime.datetime.now().astimezone()
        raw = relay.message(
            cfg, {"types": ["person"], "description": "Person on left"}, b"JPEG", stamp
        )
        msg = email.message_from_bytes(raw)
        self.assertEqual(msg["To"], cfg["recipient"])
        self.assertEqual(msg.get_payload(1).get_payload(decode=True), b"JPEG")
        with TemporaryDirectory() as tmp, patch.object(relay, "OUTBOX", Path(tmp)):
            relay.enqueue(cfg, raw)
            self.assertEqual(next(relay.outbox(cfg).glob("*.eml")).read_bytes(), raw)

    def test_ssh_payload(self):
        with TemporaryDirectory() as temp, patch.object(setup, "HOME", Path(temp)):
            (Path(temp) / "identity").touch()
            (Path(temp) / "identity.pub").write_text("fixture")
            with (
                patch("setup.subprocess.run") as run,
                patch("setup.asset", return_value=Path(temp) / "identity.pub"),
            ):
                setup.install_server({"server": "pi@example.org", "port": 22}, "docker")
                payload = run.call_args.kwargs["input"]
                with setup.tarfile.open(fileobj=io.BytesIO(payload)) as tf:
                    self.assertEqual(
                        set(tf.getnames()), set(setup.SERVER_FILES) | {"camera.pub"}
                    )


if __name__ == "__main__":
    unittest.main()
