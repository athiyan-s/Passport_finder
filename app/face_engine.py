"""Offline Face Detection & Recognition Engine using OpenCV YuNet + SFace ONNX models."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.config import SFACE_FILENAME, YUNET_FILENAME, get_models_dir


@dataclass(frozen=True)
class DetectedFace:
    """A detected face with its 128-D normalized SFace embedding and visual context."""

    bbox: tuple[int, int, int, int]  # (x, y, w, h) in image pixel coords
    norm_bbox: tuple[float, float, float, float]  # (x, y, w, h) normalized 0..1
    det_score: float
    embedding: np.ndarray  # shape (128,), float32, L2-normalized
    color_hist: np.ndarray  # shape (48,), float32, L2-normalized HSV context histogram
    rotation_deg: int = 0


def rotate_image_cw(image: np.ndarray, degrees: int) -> np.ndarray:
    """Rotate image clockwise by 0, 90, 180, or 270 degrees."""
    deg = degrees % 360
    if deg == 90:
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    if deg == 180:
        return cv2.rotate(image, cv2.ROTATE_180)
    if deg == 270:
        return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return image


def compute_context_histogram(
    image_bgr: np.ndarray, bbox: tuple[int, int, int, int]
) -> np.ndarray:
    """Compute a compact 48-bin HSV histogram around the face (clothing + studio backdrop).

    Used as a tie-breaker so the exact edited passport photo/sheet ranks above raw
    originals or earlier studio visits of the same person.
    """
    h, w = image_bgr.shape[:2]
    x, y, bw, bh = bbox

    # Expand region around face to include shoulders and backdrop
    rx1 = max(0, int(x - bw * 0.45))
    ry1 = max(0, int(y - bh * 0.35))
    rx2 = min(w, int(x + bw * 1.45))
    ry2 = min(h, int(y + bh * 1.80))

    roi = image_bgr[ry1:ry2, rx1:rx2]
    if roi.size == 0:
        return np.zeros(48, dtype=np.float32)

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    h_hist = cv2.calcHist([hsv], [0], None, [24], [0, 180]).flatten()
    s_hist = cv2.calcHist([hsv], [1], None, [12], [0, 256]).flatten()
    v_hist = cv2.calcHist([hsv], [2], None, [12], [0, 256]).flatten()
    vec = np.concatenate([h_hist, s_hist, v_hist]).astype(np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 1e-6:
        vec /= norm
    return vec


def compute_face_similarity(
    ref_embedding: np.ndarray,
    cand_embedding: np.ndarray,
    ref_hist: np.ndarray | None = None,
    cand_hist: np.ndarray | None = None,
) -> tuple[float, float]:
    """Return ``(face_cosine_similarity, combined_rank_score)``.

    ``face_cosine_similarity`` is the pure SFace cosine similarity (-1..1).
    ``combined_rank_score`` adds a visual context tie-breaker (+0..0.08) so exact
    passport prints/sheets with identical background & retouching rank #1 ahead of
    unedited raw camera shots.
    """
    face_sim = float(np.dot(ref_embedding, cand_embedding))
    visual_bonus = 0.0
    if (
        ref_hist is not None
        and cand_hist is not None
        and ref_hist.shape == cand_hist.shape
    ):
        vis_sim = float(np.clip(np.dot(ref_hist, cand_hist), 0.0, 1.0))
        visual_bonus = 0.08 * vis_sim
    return face_sim, face_sim + visual_bonus


def cosine_to_match_percent(cosine_sim: float) -> int:
    """Map SFace cosine similarity to a calibrated 0..100% confidence score.

    Calibrated specifically for frontal studio passport photos so unrelated people
    under identical studio lighting stay well below 80%, while true matches score 91..100%:
    - <= 0.25 : 0%..45%  (unrelated)
    - 0.45    : ~72%     (different person, same studio lighting)
    - 0.55    : ~85%     (borderline / aged / degraded)
    - 0.60    : 90%      (minimum threshold boundary)
    - 0.63+   : 91%+     (true match — passes > 90% filter)
    - 0.80    : 97%      (same session / raw original)
    - 0.94+   : 100%     (exact passport photo / print sheet)
    """
    if cosine_sim <= 0.0:
        return 0
    if cosine_sim < 0.25:
        pct = (cosine_sim / 0.25) * 45.0
    elif cosine_sim < 0.45:
        pct = 45.0 + ((cosine_sim - 0.25) / 0.20) * 27.0
    elif cosine_sim < 0.60:
        pct = 72.0 + ((cosine_sim - 0.45) / 0.15) * 18.0
    elif cosine_sim < 0.80:
        pct = 90.0 + ((cosine_sim - 0.60) / 0.20) * 7.0
    elif cosine_sim < 0.94:
        pct = 97.0 + ((cosine_sim - 0.80) / 0.14) * 3.0
    else:
        pct = 100.0
    return int(round(max(0.0, min(100.0, pct))))


def match_quality_label(match_percent: int) -> str:
    """Human-readable quality tier for a calibrated match percentage."""
    if match_percent >= 98:
        return "Exact Match"
    if match_percent >= 94:
        return "Very High Match"
    if match_percent > 90:
        return "High Match"
    return "Possible Match"


class FaceEngine:
    """Thread-safe wrapper around OpenCV YuNet face detector and SFace recognizer."""

    def __init__(
        self,
        models_dir: str | Path | None = None,
        score_threshold: float = 0.65,
        nms_threshold: float = 0.3,
    ) -> None:
        base_dir = Path(models_dir) if models_dir else get_models_dir()
        self.yunet_path = base_dir / YUNET_FILENAME
        self.sface_path = base_dir / SFACE_FILENAME

        if not self.yunet_path.is_file():
            raise FileNotFoundError(
                f"Face detector model not found: {self.yunet_path}"
            )
        if not self.sface_path.is_file():
            raise FileNotFoundError(
                f"Face recognizer model not found: {self.sface_path}"
            )

        self._lock = threading.Lock()
        self._detector = cv2.FaceDetectorYN.create(
            str(self.yunet_path),
            "",
            (320, 320),
            score_threshold=score_threshold,
            nms_threshold=nms_threshold,
            top_k=500,
        )
        self._recognizer = cv2.FaceRecognizerSF.create(str(self.sface_path), "")

    def _detect_raw(self, image_bgr: np.ndarray) -> np.ndarray | None:
        """Run YuNet on ``image_bgr``. Caller must hold ``self._lock``."""
        h, w = image_bgr.shape[:2]
        if h < 16 or w < 16:
            return None
        self._detector.setInputSize((w, h))
        _, faces = self._detector.detect(image_bgr)
        if faces is None or len(faces) == 0:
            return None
        return faces

    def _extract_from_image(
        self,
        image_bgr: np.ndarray,
        allow_padding: bool = True,
        rotation_deg: int = 0,
    ) -> list[DetectedFace]:
        """Detect faces and compute SFace embeddings on a single orientation."""
        h, w = image_bgr.shape[:2]
        pad_x = 0
        pad_y = 0
        work_img = image_bgr

        with self._lock:
            raw_faces = self._detect_raw(work_img)

            # Fallback for tightly cropped passport photos: add neutral studio border
            if raw_faces is None and allow_padding:
                pad_y = max(32, int(h * 0.45))
                pad_x = max(32, int(w * 0.45))
                work_img = cv2.copyMakeBorder(
                    image_bgr,
                    pad_y,
                    pad_y,
                    pad_x,
                    pad_x,
                    cv2.BORDER_REPLICATE,
                )
                raw_faces = self._detect_raw(work_img)

            if raw_faces is None:
                return []

            results: list[DetectedFace] = []
            for row in raw_faces:
                aligned = self._recognizer.alignCrop(work_img, row)
                feat = self._recognizer.feature(aligned).flatten().astype(np.float32)
                norm = float(np.linalg.norm(feat))
                if norm > 1e-6:
                    feat /= norm

                # Map bounding box back to unpadded coordinates
                fx = int(round(float(row[0]) - pad_x))
                fy = int(round(float(row[1]) - pad_y))
                fw = int(round(float(row[2])))
                fh = int(round(float(row[3])))

                x1 = max(0, min(w - 1, fx))
                y1 = max(0, min(h - 1, fy))
                x2 = max(x1 + 1, min(w, fx + fw))
                y2 = max(y1 + 1, min(h, fy + fh))
                bw, bh = x2 - x1, y2 - y1

                norm_bbox = (
                    x1 / float(w),
                    y1 / float(h),
                    bw / float(w),
                    bh / float(h),
                )
                det_score = float(row[14])
                hist = compute_context_histogram(image_bgr, (x1, y1, bw, bh))
                results.append(
                    DetectedFace(
                        bbox=(x1, y1, bw, bh),
                        norm_bbox=norm_bbox,
                        det_score=det_score,
                        embedding=feat,
                        color_hist=hist,
                        rotation_deg=rotation_deg,
                    )
                )

        # Rank largest / clearest face first
        results.sort(
            key=lambda f: (f.bbox[2] * f.bbox[3]) * f.det_score, reverse=True
        )
        return results

    def extract_reference_faces(
        self,
        image_bgr: np.ndarray,
        manual_rotation: int = 0,
        auto_orient: bool = True,
    ) -> tuple[np.ndarray, list[DetectedFace], int]:
        """Extract faces from a scanned customer reference photo.

        Returns ``(oriented_image_bgr, detected_faces, applied_rotation_deg)``.
        If ``auto_orient`` is True and no face is found at ``manual_rotation``,
        automatically tries 90°, 270°, and 180° rotations to handle sideways scans.
        """
        base_rot = manual_rotation % 360
        oriented = rotate_image_cw(image_bgr, base_rot)
        faces = self._extract_from_image(
            oriented, allow_padding=True, rotation_deg=base_rot
        )
        if faces or not auto_orient:
            return oriented, faces, base_rot

        for extra_rot in (90, 270, 180):
            total_rot = (base_rot + extra_rot) % 360
            candidate = rotate_image_cw(image_bgr, total_rot)
            faces = self._extract_from_image(
                candidate, allow_padding=True, rotation_deg=total_rot
            )
            if faces:
                return candidate, faces, total_rot

        return oriented, [], base_rot

    def extract_archive_faces(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        """Extract all faces from a studio archive image (fast path + crop fallback)."""
        return self._extract_from_image(image_bgr, allow_padding=True, rotation_deg=0)
