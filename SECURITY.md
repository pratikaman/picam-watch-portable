# Security and privacy

## Trust boundaries

Use a camera, account and server you control. The detector receives images in memory. Anyone with administrative access to the detector host could inspect those images. Email alerts include photos, so confirm the address and use the camera only where you have permission. The detector does not identify individuals.

- The camera computer stores the mail password, camera credentials and optional preview password in **plaintext** in `~/.local/share/picam-watch/settings.json`. The directory is mode 0700 and the file is mode 0600. Use a private OS account and encrypted storage where available. A process running as that account or as an administrator can read the file.
- Setup prompts for a sender and recipient separately. The SMTP login check does not send a message. Alert delivery uses implicit TLS. Use a dedicated, revocable app password. Never share the settings file, private key, outbox or unredacted logs.
- The installer sends a fixed list of detector files and a public device key over SSH. It adds a restricted entry to the selected server account's authorized keys. Use a dedicated account with limited privileges. Avoid forwarding login agents. Review the host key before first use. Docker access itself can carry substantial privileges.
- The Docker inference container runs without network access as a non-root user with a read-only root filesystem. The native option uses a virtual environment and runs with the server account's privileges. It has no container sandbox.
- Camera streams are sampled. The software does not archive continuous video. Pending email, including images, is stored in the private outbox and removed after SMTP acceptance. The active queue retries with backoff and holds up to 100 messages. Further alerts are dropped while full. Separate queues prevent a change of sender or recipient from redirecting old snapshots. Review and remove old queues if retiring an address. Messages may resume when the same route is configured again.
- A local preview is optional. It uses HTTP Basic authentication over loopback. Keep it on loopback and use SSH forwarding to view it remotely. Avoid opening the preview port to other networks. Use HTTPS or loopback for camera credentials. Avoid embedding credentials or tokens in URLs.

## Stop or retire an installation

1. Run `sh Start.command stop` or press Ctrl+C in foreground mode.
2. Revoke the app password with the mail provider if it will no longer be used.
3. Remove the matching public key entry from the server account's `~/.ssh/authorized_keys`. Match against the device's `~/.local/share/picam-watch/identity.pub` before removing anything. Other cameras may have the same comment.
4. Remove the camera's private application directory and any remaining user service file after reviewing pending messages. On Linux the unit is `~/.config/systemd/user/picam-watch-portable.service`. On macOS the agent is `~/Library/LaunchAgents/org.picamwatch.relay.plist`.
5. Only if no other camera depends on it, remove the server directory `~/.local/share/picam-watch-server` and the Docker image `picam-watch:portable`.

## Reporting a problem

Use GitHub's private vulnerability reporting option under the repository's Security tab if available. Otherwise ask for a private reporting channel without publishing the details. Omit secrets, private addresses, real camera images and personal data. Include the version, operating system, backend and a minimal example with synthetic data.
