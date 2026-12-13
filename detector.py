"""Run inference over a framed stdin/stdout stream without saving camera images."""

import io
import json
import signal
import struct
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
ort.disable_telemetry_events()

THRESHOLD = 0.40
REARM = 30
LOST = 6
LABELS = ("animal", "person")
COLORS = {"animal": "#ffbd36", "person": "#40e6dd"}
Image.MAX_IMAGE_PIXELS = 4000000


class Model:
    def __init__(self):
        cfg = ort.SessionOptions()
        cfg.intra_op_num_threads = 1
        cfg.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(BASE / "MDV6-yolov10-c/1/model.onnx"),
            cfg,
            providers=["CPUExecutionProvider"],
        )

    def predict(self, im):
        w, h = im.size
        scale = 640 / max(w, h)
        nw, nh = round(w * scale), round(h * scale)
        dx, dy = (640 - nw) // 2, (640 - nh) // 2
        padded = Image.new("RGB", (640, 640), (114, 114, 114))
        padded.paste(im.resize((nw, nh), Image.Resampling.BILINEAR), (dx, dy))
        data = np.asarray(padded, dtype=np.float32).transpose(2, 0, 1)[None] / 255
        rows = self.session.run(None, {"images": data})[0][0]
        boxes = []
        for x, y, r, b, score, cls in rows:
            if score < THRESHOLD or cls not in (0, 1):
                continue
            bbox = (
                max(0, round((x - dx) / scale)),
                max(0, round((y - dy) / scale)),
                min(w - 1, round((r - dx) / scale)),
                min(h - 1, round((b - dy) / scale)),
            )
            if bbox[2] - bbox[0] >= 6 and bbox[3] - bbox[1] >= 6:
                boxes.append((LABELS[int(cls)], round(float(score), 3), bbox))
        return boxes


def similarity(a, b):
    x, y, r, s = a
    u, v, p, q = b
    area1 = (r - x) * (s - y)
    area2 = (p - u) * (q - v)
    inter = max(0, min(r, p) - max(x, u)) * max(0, min(s, q) - max(y, v))
    iou = inter / (area1 + area2 - inter)
    dist = (
        ((x + r - u - p) / max(r - x, p - u)) ** 2
        + ((y + s - v - q) / max(s - y, q - v)) ** 2
    ) ** 0.5 / 2
    return max(iou, 0.5 - dist * 0.5)


class Events:
    def __init__(self):
        self.previous = None
        self.tracks = []

    def update(self, im, boxes, now):
        # Compare only inside a detection. Subtract global exposure changes.
        gray = np.asarray(im.convert("L").resize((320, 180)), dtype=np.int16)
        diff = None
        if self.previous is not None:
            delta = gray - self.previous
            diff = np.abs(delta - np.median(delta)) > 24
        self.previous = gray
        self.tracks = [t for t in self.tracks if now - t["seen"] < LOST]
        free = list(self.tracks)
        triggers = []
        for label, score, box in boxes:
            candidates = [
                (similarity(t["box"], box), i)
                for i, t in enumerate(free)
                if t["label"] == label
            ]
            quality, index = max(candidates, default=(0, 0))
            if quality > 0.08:
                track = free.pop(index)
            else:
                track = {
                    "label": label,
                    "seen": now,
                    "box": box,
                    "last_motion": -1e6,
                    "armed": True,
                    "hits": 0,
                    "moving_until": -1e6,
                }
                self.tracks.append(track)
            x, y, r, b = box
            motion = False
            if diff is not None:
                region = diff[
                    y * 180 // im.height : 1 + b * 180 // im.height,
                    x * 320 // im.width : 1 + r * 320 // im.width,
                ]
                motion = region.mean() >= 0.035 and region.sum() >= 4
            if now - track["last_motion"] >= REARM:
                track["armed"] = True
            if motion:
                track["last_motion"] = now
                track["moving_until"] = now + 1.5
            track["hits"] = track["hits"] + 1 if now - track["seen"] <= 2.5 else 1
            track.update(seen=now, box=box)
            if (
                track["armed"]
                and track["moving_until"] >= now
                and (track["hits"] >= 2 or score >= 0.80)
            ):
                triggers.append((label, score, box))
                track["armed"] = False
        return triggers


def annotate(im, boxes, triggers):
    draw = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=max(15, im.width // 55))
    parts = []
    for label, score, box in boxes:
        color = COLORS[label]
        x, y, r, _b = box
        title = f"{label.capitalize()} {score:.0%}"
        draw.rectangle(box, outline=color, width=max(2, im.width // 350))
        _, _, tw, th = draw.textbbox((0, 0), title, font=font)
        tx = min(x, im.width - tw - 12)
        ty = max(0, y - th - 10)
        draw.rectangle((tx, ty, tx + tw + 11, ty + th + 8), fill=color)
        draw.text((tx + 5, ty + 3), title, font=font, fill="#071b22")
        if (label, score, box) in triggers:
            loc = ("left", "center", "right")[min(2, int((x + r) * 1.5 / im.width))]
            parts.append(
                f"{label.capitalize()} near the {loc} of the frame ({score:.0%} confidence)."
            )
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=90)
    return " ".join(parts), out.getvalue()


def main():
    model = Model()
    events = Events()
    source = sys.stdin.buffer
    target = sys.stdout.buffer
    while True:
        signal.alarm(45)
        hdr = source.read(4)
        if not hdr:
            break
        (size,) = struct.unpack("!I", hdr)
        if not 100 <= size <= 2_000_000:
            raise ValueError("invalid frame length")
        buf = source.read(size)
        if len(buf) != size:
            break
        start = time.monotonic()
        with Image.open(io.BytesIO(buf), formats=["JPEG"]) as raw:
            if max(raw.size) > 1920 or raw.width * raw.height > 1920 * 1080:
                raise ValueError("invalid dimensions")
            im = raw.convert("RGB")
        boxes = model.predict(im)
        hits = events.update(im, boxes, start)
        desc, jpg = annotate(im, boxes, hits) if hits else ("", b"")
        meta = {
            "ms": round((time.monotonic() - start) * 1000),
            "count": len(boxes),
            "types": sorted({row[0] for row in hits}),
            "description": desc,
            "size": len(jpg),
        }
        target.write(json.dumps(meta).encode() + b"\n" + jpg)
        target.flush()


if __name__ == "__main__":
    main()
