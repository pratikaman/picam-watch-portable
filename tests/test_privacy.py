import datetime
import email
import getpass
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assets
import relay
import setup


class PrivacyTests(unittest.TestCase):
    def test_required_prompts_and_smtp_envelope(self):
        sender = "sender@" + "gmail.com"
        recipient = "alerts@example.org"
        password = os.urandom(8).hex()
        grouped = " ".join([password[i : i + 4] for i in range(0, 16, 4)])
        with (
            patch("builtins.input", side_effect=[sender, "", recipient]) as inputs,
            patch("getpass.getpass", side_effect=["", "wrong", grouped]) as prompts,
            patch("smtplib.SMTP_SSL") as smtp,
            TemporaryDirectory() as tmp,
            patch.object(relay, "OUTBOX", Path(tmp)),
        ):
            cfg = setup.mail_config()
            self.assertEqual(inputs.call_count, 3)
            self.assertEqual(prompts.call_count, 3)
            smtp.return_value.login.assert_called_once_with(sender, password)
            smtp.return_value.sendmail.assert_not_called()
            self.assertEqual(smtp.call_args.args, ("smtp.gmail.com", 465))
            raw = relay.message(
                cfg,
                {"types": ["animal"], "description": "Animal"},
                b"jpg",
                datetime.datetime.now().astimezone(),
            )
            self.assertNotIn(password.encode(), raw)
            msg = email.message_from_bytes(raw)
            self.assertEqual(msg["From"], sender)
            self.assertEqual(msg.get_all("To"), [recipient])
            self.assertIsNone(msg.get("Cc"))
            self.assertIsNone(msg.get("Bcc"))
            relay.enqueue(cfg, raw)
            for other in (
                dict(cfg, recipient="other@example.org"),
                dict(cfg, sender="other@example.org"),
            ):
                self.assertFalse(relay.send_next(other))
            self.assertTrue(relay.send_next(cfg))
            smtp.return_value.sendmail.assert_called_once_with(sender, [recipient], raw)
            self.assertFalse(relay.send_next(cfg))

    def test_invalid_or_multiple_addresses(self):
        for bad in [
            "bad",
            "one@example.org,two@example.org",
            "a@example.org\nBcc: b@example.org",
        ]:
            with patch("builtins.input", side_effect=[bad, "good@example.org"]):
                self.assertEqual(setup.email_address("Address"), "good@example.org")

    def test_mail_setup_stops_if_authentication_fails(self):
        with (
            patch(
                "builtins.input",
                side_effect=["sender@" + "gmail.com", "alerts@example.org"],
            ),
            patch("getpass.getpass", return_value=os.urandom(8).hex()),
            patch("smtplib.SMTP_SSL") as smtp,
        ):
            smtp.return_value.login.side_effect = PermissionError
            self.assertRaises(PermissionError, setup.mail_config)
            smtp.return_value.sendmail.assert_not_called()
            smtp.return_value.close.assert_called_once()

    def test_hidden_input_only(self):
        import warnings

        def no_terminal(*args):
            warnings.warn("Cannot hide input", getpass.GetPassWarning)

        with patch("getpass.getpass", side_effect=no_terminal):
            self.assertRaises(getpass.GetPassWarning, setup.secret, "Password")

    def test_private_storage_and_hash_verification(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(setup, "HOME", Path(tmp)),
            patch.object(setup, "CONFIG", Path(tmp) / "settings.json"),
        ):
            setup.save_settings({"example": 1})
            self.assertEqual(setup.CONFIG.stat().st_mode & 0o777, 0o600)
            (Path(tmp) / "dog.jpg").write_bytes(b"corrupt")
            self.assertRaises(RuntimeError, assets.verified_asset, "dog.jpg", tmp)

    def test_preview_requires_password(self):
        camera = Mock()
        http = relay.viewer(camera, os.urandom(16).hex(), port=0)
        try:
            import http.client as httpclient

            client = httpclient.HTTPConnection(*http.server_address, timeout=3)
            client.request("GET", "/")
            self.assertEqual(client.getresponse().status, 401)
            camera.next.assert_not_called()
            client.close()
        finally:
            http.shutdown()
            http.server_close()


if __name__ == "__main__":
    unittest.main()
