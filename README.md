# Pi Cam Watch

Get an email when a person or animal moves in front of a camera. Each alert includes a timestamp, a short description, and a JPEG with a box around the detection.

Run everything on one computer, or let a small Linux board capture video while a spare computer runs the detector. Both options use CPU inference. No GPU, cloud subscription, or public camera URL is required.

## Try it without a camera

Download the ZIP from **Code → Download ZIP** and extract it. Open a terminal in the extracted folder. On a computer with Docker or a supported native Python environment, run the demo.

```sh
sh Start.command demo
```

The demo downloads and verifies the model and two sample photos. It checks the detector and saves an annotated image to `~/.local/share/picam-watch/sample-result.jpg`. It never opens your camera, requests email credentials, or sends mail. On macOS you can also open **Demo.command**.

**Using a Raspberry Pi Zero or another small board?** Run the demo on the spare server instead. Replace the example address with a login you can reach from the board.

```sh
sh Start.command demo --server user@server.local
```

The remote demo installs the detector under the supplied account and authorizes a restricted SSH key. Use a server you control.

## Hardware and system requirements

| Component | What you need |
|---|---|
| Camera computer | Linux or macOS, Python 3.9 or newer, and read access to a working camera or network stream. A Raspberry Pi Zero 2 W can relay an existing MJPEG stream. |
| Camera | A supported Pi ribbon camera, Linux V4L2 webcam, macOS webcam, MJPEG feed, or RTSP feed. See the source table below. |
| Inference computer | A 64-bit x86 or ARM computer running Linux or macOS. A practical starting point is 2 CPU cores, 2 GB of available RAM and 2 GB of free disk. These are planning estimates for one camera. |
| Server software | A working Docker Engine or Docker Desktop installation, **or** Python 3.11–3.14 with venv, pip and compatible binary wheels. Python 3.12 is a good default. |
| Remote setup | OpenSSH client and ssh-keygen on the camera computer. The server needs SSH login, tar, a writable home directory and support for restricted authorized keys. |
| Connectivity | Internet access for initial downloads and an outbound connection to your mail provider. A separate server also needs to be reachable over SSH during monitoring. |
| Email | A Gmail or Google Workspace sender with an app password, or another SMTP account supporting implicit TLS. One recipient address is required. |

For a single computer, the camera and inference requirements both apply to that machine. A 32-bit camera board can offload inference to a 64-bit server. Driver support and available CPU determine which camera modes work well.

## Install and start monitoring

### 1. Prepare the camera computer

Use your regular login. Close any app that already holds the camera, or choose its existing MJPEG feed. For a remote detector, check the connection from the camera computer first.

```sh
ssh user@server.local
```

Verify the server fingerprint before accepting it. Type `exit` to return to the camera computer. Use the real hostname or IPv4 address. The ongoing relay requires a direct connection without SSH aliases or a jump host. For a Mac server, enable Remote Login for the selected account.

### 2. Run the installer

On macOS open **Start.command**, or run this command on Linux or macOS.

```sh
sh Start.command
```

Enter `local` for one computer or a server login such as `user@server.local` or `user@server.local:2222`. The installer prefers Docker when available. Otherwise it creates an isolated Python environment. The camera runs natively so it can use the operating system's camera drivers.

| Camera choice | What to enter |
|---|---|
| 1 · Pi ribbon camera | Use Raspberry Pi OS with `rpicam-vid` or `libcamera-vid`. Direct capture uses 1280 × 720 at 10 fps. |
| 2 · USB or built-in webcam | Linux device path such as `/dev/video0`, or a macOS camera index such as `0`. Grant camera access when prompted. |
| 3 · MJPEG | Direct multipart stream URL. For HTTP Basic authentication, use HTTPS or a local SSH tunnel. |
| 4 · RTSP | A stream URL without embedded credentials. Use a local relay if the camera requires login. Avoid URL tokens. |
| 5 · Existing Pi Cam web viewer | Base URL of a viewer with compatible `/login` and `/stream` routes. Enter its login separately over HTTPS or loopback. |

Webcams and RTSP require FFmpeg. The wizard can offer to install missing capture tools through apt or Homebrew where supported. Network JPEGs must be at most 2 MB, with neither side over 1920 pixels and no more than 2,073,600 pixels total. Start at 720p.

### 3. Set up your email

For Gmail, turn on [2-Step Verification](https://support.google.com/accounts/answer/185839) and create a [dedicated app password](https://myaccount.google.com/apppasswords). Some managed accounts do not offer app passwords. See [Google's app password guide](https://support.google.com/accounts/answer/185833) for eligibility.

The installer asks for all three values. No address or password is supplied by the project.

1. **Sender email address** — the account that will send the alerts.
2. **Recipient email address** — the inbox that should receive snapshots. Type the address explicitly, even when sending to yourself.
3. **Gmail app password** — enter the sender's 16-character app password at the hidden terminal prompt. Keep your normal Google password private.

For Google Workspace, choose Google when prompted. For other senders, enter the provider's implicit TLS hostname, port and SMTP password. Setup verifies login without sending a test message. It cannot verify that the recipient inbox exists. Double-check the recipient before enabling monitoring.

### 4. Confirm the first alert

Choose whether to enable the password-protected local preview and automatic startup. Walk across the camera's view. Check the chosen inbox and spam folder for a message with a boxed image. A stationary scene may produce no alert.

If enabled, open [the local preview](http://127.0.0.1:8765) on the camera computer. Use the username `camera` and the separate preview password you chose. The preview listens only on loopback. For remote viewing, forward it over SSH from your viewing computer and open the same address there.

```sh
ssh -N -L 8765:127.0.0.1:8765 user@camera-host
```

## Command reference

Run these commands in the extracted folder. Stop an existing background service before changing settings or running in the foreground.

| Command | Purpose |
|---|---|
| `sh Start.command --help` | Show commands and flags |
| `sh Start.command demo` | Test inference on public sample photos |
| `sh Start.command setup --server user@server.local --backend docker` | Install using Docker on the specified server |
| `sh Start.command setup --server local --backend native` | Install on this computer using a Python virtual environment |
| `sh Start.command status` | Check the background service |
| `sh Start.command stop` | Stop the service and disable automatic startup |
| `sh Start.command start` | Enable and start the saved configuration |
| `sh Start.command run` | Run in the foreground with saved settings. Press Ctrl+C to exit. |
| `sh Start.command setup` | Configure a new installation or replace existing settings |

Linux uses a systemd user service where available. The installer attempts to enable lingering so it can run after logout. macOS uses a LaunchAgent at login. Keep Docker Desktop running when using that backend. On systems without a user service manager, use foreground mode with your own supervisor.

## Install with a coding agent

Open this folder in your coding agent on the camera computer. Give it the following request and tell it which camera and server you intend to use.

> Read README.md and SECURITY.md. Check the OS, Python version, camera tools and server requirements. Explain any missing dependencies and ask before installing packages or changing SSH access. Run the sample demo on the computer I select. Leave the interactive installer for me to complete in my own terminal. Never request or display passwords, private keys, camera frames, settings files or queued email. After setup, check the service status and report any errors without revealing private information.

The agent can check prerequisites and run the demo. Enter credentials directly in the installer. Never paste an app password into chat, a command argument, a ticket or a repository file.

## How alerts work

The camera samples up to two frames per second. Local inference uses a subprocess. Remote inference sends JPEGs over SSH to [MegaDetector V6](https://github.com/microsoft/MegaDetector). The server returns a boxed frame when it detects motion inside a person or animal box. The camera computer sends the email. The server needs no mail password.

A track can alert again after 30 seconds of quiet. After six seconds without a sighting, the next detection counts as a new track. Fast or distant subjects can be missed. Occlusion, camera shake or changing light can trigger extra alerts. This is a monitoring aid and does not guarantee detection.

## Troubleshooting

| Symptom | What to check |
|---|---|
| No frame | Confirm the camera is available. Use `rpicam-hello --list-cameras` on a Pi, `ls /dev/video*` on Linux, or `ffmpeg -f avfoundation -list_devices true -i ""` on macOS. |
| Detector fails | Run the demo with the same server and backend. Check SSH, Docker access, storage and network access to package repositories. Use Docker if native wheels are unavailable. |
| No email | Check service status, app password, recipient, spam folder and outbound SMTP access. Gmail uses port 465. Stop and rerun setup to change accounts. |
| No background service | Run in the foreground. On Linux check `journalctl --user -u picam-watch-portable -n 40`. On macOS inspect `~/.local/share/picam-watch/service.log`. |
| Download verification fails | Stop setup. Check the source and the pinned SHA-256 in `assets.py`. Do not bypass the checksum. |

Read [Security and privacy](SECURITY.md) for credential storage, removal and reporting. See [Dependencies and attribution](NOTICE.md) for model and sample sources.
