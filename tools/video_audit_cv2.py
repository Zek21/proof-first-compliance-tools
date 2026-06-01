#!/usr/bin/env python3
"""Audit a local video with OpenCV and create a visual-review montage."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
from PIL import Image, ImageDraw, ImageFont


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def parse_times(raw: str, duration_seconds: float) -> list[float]:
    if raw.strip():
        values = [float(item.strip()) for item in raw.split(",") if item.strip()]
    elif duration_seconds > 0:
        values = [
            duration_seconds * fraction
            for fraction in (0.0, 0.14, 0.28, 0.42, 0.56, 0.70, 0.84, 0.98)
        ]
    else:
        values = [0.0]
    upper = max(0.0, duration_seconds - 0.001)
    return [round(min(max(0.0, value), upper), 3) for value in values]


def codec_text(value: int) -> str:
    return "".join(chr((value >> (8 * index)) & 0xFF) for index in range(4))


def extract_frame(
    capture: cv2.VideoCapture,
    *,
    output_dir: Path,
    index: int,
    time_seconds: float,
) -> dict[str, Any]:
    capture.set(cv2.CAP_PROP_POS_MSEC, time_seconds * 1000.0)
    ok, frame = capture.read()
    if not ok or frame is None:
        return {
            "index": index,
            "requested_time_seconds": time_seconds,
            "ok": False,
            "error": "opencv_frame_read_failed",
        }
    grayscale = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    frame_path = output_dir / f"sample_{index:02d}_{time_seconds:09.3f}s.jpg"
    if not cv2.imwrite(str(frame_path), frame):
        return {
            "index": index,
            "requested_time_seconds": time_seconds,
            "ok": False,
            "error": "opencv_frame_write_failed",
        }
    standard_deviation = float(grayscale.std())
    return {
        "index": index,
        "requested_time_seconds": time_seconds,
        "ok": True,
        "frame_file": str(frame_path.resolve()),
        "frame_sha256": sha256_file(frame_path),
        "grayscale_mean": round(float(grayscale.mean()), 4),
        "grayscale_standard_deviation": round(standard_deviation, 4),
        "nonblank": standard_deviation >= 2.0,
    }


def build_montage(samples: list[dict[str, Any]], output_file: Path) -> None:
    width = 480
    height = 320
    columns = 2
    rows = max(1, math.ceil(len(samples) / columns))
    canvas = Image.new("RGB", (width * columns, height * rows), "#111111")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    for index, sample in enumerate(samples):
        left = (index % columns) * width
        top = (index // columns) * height
        label = f"{sample.get('requested_time_seconds', 0):.3f}s"
        if sample.get("ok"):
            with Image.open(sample["frame_file"]) as frame:
                frame = frame.convert("RGB")
                frame.thumbnail((width, height - 28))
                x = left + ((width - frame.width) // 2)
                y = top + 22
                canvas.paste(frame, (x, y))
        else:
            label += " read failed"
        draw.rectangle((left, top, left + width - 1, top + height - 1), outline="#555555")
        draw.text((left + 8, top + 6), label, fill="#ffffff", font=font)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_file, quality=92)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--times", default="")
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_file():
        parser.error(f"video source does not exist: {source}")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        parser.error(f"OpenCV could not open video source: {source}")
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        codec = codec_text(int(capture.get(cv2.CAP_PROP_FOURCC) or 0))
        duration_seconds = (frame_count / fps) if fps > 0 else 0.0
        samples = [
            extract_frame(
                capture,
                output_dir=args.out_dir,
                index=index,
                time_seconds=time_seconds,
            )
            for index, time_seconds in enumerate(
                parse_times(args.times, duration_seconds),
                start=1,
            )
        ]
    finally:
        capture.release()
    montage_file = args.out_dir / "audit_montage.jpg"
    build_montage(samples, montage_file)
    successful = [sample for sample in samples if sample.get("ok")]
    audit = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_file": str(source),
        "source_sha256": sha256_file(source),
        "source_bytes": source.stat().st_size,
        "probe": {
            "backend": "opencv",
            "opencv_version": cv2.__version__,
            "width": width,
            "height": height,
            "fps": round(fps, 6),
            "frame_count": frame_count,
            "duration_seconds": round(duration_seconds, 6),
            "codec_fourcc": codec,
            "audio_stream_status": "unknown_opencv_does_not_probe_audio",
        },
        "samples": samples,
        "successful_sample_count": len(successful),
        "all_samples_nonblank": bool(successful)
        and all(sample.get("nonblank") for sample in successful),
        "montage_file": str(montage_file.resolve()),
        "visual_review_required": True,
        "post_ready": False,
        "limitations": [
            "OpenCV metadata does not prove whether an audio stream exists.",
            "Nonblank checks do not prove rights clearance or claim accuracy.",
            "Inspect the montage before publishing.",
        ],
    }
    output_file = args.out_dir / "video_audit.json"
    output_file.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
