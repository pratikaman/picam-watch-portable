# Pi Cam Watch

Get an email when your camera spots a moving person or animal. Each alert includes a photo with the subject highlighted, a short description, and the time.

## What you need

- **Camera** — A Raspberry Pi camera, webcam, or network camera connected to a Linux device or Mac with Python 3.9+.
- **Detection** — Use the same computer or a spare 64-bit Linux or Mac server with Docker or Python 3.11–3.14. Aim for 2 CPU cores and 2 GB of available RAM. No GPU needed.

Choose **Code → Download ZIP** and unzip it on the camera device. Pick one setup method below.

## Install from the terminal

Open a terminal in the extracted folder. Run this command to use one computer.

```sh
sh Start.command setup --server local
```

For a small board like a Pi Zero 2 W, use a spare server instead. Replace `user@server.local` with your SSH login.

```sh
sh Start.command setup --server user@server.local
```

Choose your camera, then enter the sender’s email, recipient’s email, and [Gmail app password](https://myaccount.google.com/apppasswords) when prompted.

## Install with a coding agent

Open the extracted folder in your coding agent and paste this prompt.

```text
Help me install Pi Cam Watch. Read GUIDE.md and SECURITY.md.
Ask which camera I use and whether to run detection here or on a spare server.
Check the requirements, help install missing tools, and run the sample demo.
Give me the exact setup command to run in my own terminal so I can enter
my email settings and passwords privately. Never ask for secrets in chat.
After setup, check the service status and help me verify my first alert.
```

[Full setup guide and troubleshooting](GUIDE.md)

## Credits

[Microsoft AI for Good Lab’s MegaDetector V6](https://github.com/microsoft/MegaDetector) detects people and animals. Pi Cam Watch uses [ONNX Runtime](https://onnxruntime.ai/), [NumPy](https://numpy.org/), [Pillow](https://python-pillow.org/), and [FFmpeg](https://ffmpeg.org/). [Full credits](NOTICE.md)
