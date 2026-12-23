"""Download required offline OpenCV Zoo ONNX models (YuNet + SFace)."""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

MODELS = {
    "face_detection_yunet_2023mar.onnx": [
        "https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    ],
    "face_recognition_sface_2021dec.onnx": [
        "https://huggingface.co/opencv/face_recognition_sface/resolve/main/face_recognition_sface_2021dec.onnx",
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
    ],
}


def download_all(models_dir: Path | None = None) -> None:
    target_dir = models_dir or (Path(__file__).resolve().parent / "models")
    target_dir.mkdir(parents=True, exist_ok=True)

    for filename, urls in MODELS.items():
        dest = target_dir / filename
        if dest.is_file() and dest.stat().st_size > 100_000:
            print(f"[OK] {filename} already exists ({dest.stat().st_size:,} bytes)")
            continue

        downloaded = False
        for url in urls:
            print(f"Downloading {filename} from {url} ...")
            try:
                tmp = dest.with_suffix(".tmp")
                urllib.request.urlretrieve(url, tmp)
                tmp.replace(dest)
                print(f"[OK] Saved {dest} ({dest.stat().st_size:,} bytes)")
                downloaded = True
                break
            except Exception as exc:
                print(f"[WARN] Failed from {url}: {exc}")
        if not downloaded:
            print(f"[ERROR] Could not download {filename}", file=sys.stderr)
            raise SystemExit(1)


if __name__ == "__main__":
    download_all()
