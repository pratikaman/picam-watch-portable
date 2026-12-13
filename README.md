# Pi Cam Watch

Get an email when your camera spots a moving person or animal. Each alert includes a photo with the subject highlighted, a short description, and the time.

## Installation

1. On your Raspberry Pi, Linux computer, or Mac, choose **Code → Download ZIP** and unzip the folder.
2. Open **Start.command** on macOS, or run `sh Start.command` in the folder from a terminal.
3. Enter `local` to run everything on one computer, or enter your spare server’s login, such as `user@server.local`. Then choose your camera.
4. Enter the sender’s email, the address that should receive alerts, and your [Gmail app password](https://myaccount.google.com/apppasswords).

[Requirements, setup help, and troubleshooting](GUIDE.md)

## Credits

[Microsoft AI for Good Lab’s MegaDetector V6](https://github.com/microsoft/MegaDetector) detects people and animals. Pi Cam Watch uses [ONNX Runtime](https://onnxruntime.ai/), [NumPy](https://numpy.org/), [Pillow](https://python-pillow.org/), and [FFmpeg](https://ffmpeg.org/). [Full credits](NOTICE.md)
