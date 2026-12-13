# Dependencies and attribution

The source distribution contains code, documentation and dependency manifests. The installer downloads the following external assets into the camera account's private application directory and checks their SHA-256 digests against `assets.py`. Their respective terms apply.

- [MegaDetector V6 YOLOv10-c](https://github.com/microsoft/MegaDetector), Microsoft AI for Good Lab. The [SPARROW model archive](https://zenodo.org/records/24790698/files/camera_trap__detector__MDV6-yolov10-c.zip) includes the model card, attribution, source record, conversion details and license. The archive identifies this variant as AGPL-3.0. See the [model zoo](https://github.com/microsoft/MegaDetector/blob/main/docs/model_zoo.md) and [source weights](https://doi.org/10.5281/zenodo.15398270).
- [Dog sample](https://github.com/pytorch/hub/blob/master/images/dog.jpg) from PyTorch Hub.
- [Street scene sample](https://github.com/ultralytics/ultralytics/blob/main/ultralytics/assets/bus.jpg) from Ultralytics.

The server installs ONNX Runtime, NumPy, Pillow, flatbuffers, packaging and protobuf using the version and wheel hashes in `requirements.txt`. Docker uses the official Python base image. Capture uses the operating system's own camera software or FFmpeg.

## Maintenance checks

Run the following in the project folder to exercise the camera adapters, email routing, local preview, package integrity and error handling without a camera, credentials or external email.

```sh
python3 -m unittest discover -s tests -v
```

When changing dependencies, review direct and transitive pins in `requirements.in`, regenerate the lock, audit the packages, then run the demo with each backend on supported hardware.

```sh
uv pip compile requirements.in --universal --python-version 3.11 --generate-hashes --no-header --no-annotate -o requirements.txt
uvx pip-audit --require-hashes -r requirements.txt
sh Start.command demo --backend docker
sh Start.command demo --backend native
```
