"""Unit tests for face similarity scoring, image rotation, and ONNX engine loading."""

from __future__ import annotations

import numpy as np

from app.config import SFACE_FILENAME, YUNET_FILENAME, get_models_dir
from app.face_engine import (
    FaceEngine,
    compute_context_histogram,
    compute_face_similarity,
    cosine_to_match_percent,
    match_quality_label,
    rotate_image_cw,
)


def test_similarity_and_display_percent() -> None:
    e1 = np.zeros(128, dtype=np.float32)
    e1[0] = 1.0
    e2 = np.zeros(128, dtype=np.float32)
    e2[0] = 0.6
    e2[1] = 0.8

    h1 = np.zeros(48, dtype=np.float32)
    h1[0] = 1.0
    h2 = np.zeros(48, dtype=np.float32)
    h2[0] = 1.0

    face_sim, rank_score = compute_face_similarity(e1, e2, h1, h2)
    assert abs(face_sim - 0.6) < 1e-6
    assert abs(rank_score - 0.68) < 1e-6

    # Unrelated people in same studio lighting (0.36..0.46) must stay well below 90%
    assert cosine_to_match_percent(0.0) == 0
    assert cosine_to_match_percent(0.36) < 70
    assert cosine_to_match_percent(0.46) < 78
    assert cosine_to_match_percent(0.60) == 90

    # True studio matches pass > 90%
    assert cosine_to_match_percent(0.65) > 90
    assert cosine_to_match_percent(0.83) >= 97
    assert cosine_to_match_percent(0.96) == 100

    assert match_quality_label(99) == "Exact Match"
    assert match_quality_label(95) == "Very High Match"
    assert match_quality_label(92) == "High Match"
    assert match_quality_label(85) == "Possible Match"


def test_rotate_and_context_histogram() -> None:
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    img[:, :, 2] = 180
    assert rotate_image_cw(img, 0).shape == (100, 200, 3)
    assert rotate_image_cw(img, 90).shape == (200, 100, 3)
    assert rotate_image_cw(img, 180).shape == (100, 200, 3)
    assert rotate_image_cw(img, 270).shape == (200, 100, 3)

    hist = compute_context_histogram(img, (60, 20, 40, 50))
    assert hist.shape == (48,)
    assert abs(float(np.linalg.norm(hist)) - 1.0) < 1e-5


def test_face_engine_loads_bundled_onnx_models() -> None:
    models_dir = get_models_dir()
    assert (models_dir / YUNET_FILENAME).is_file()
    assert (models_dir / SFACE_FILENAME).is_file()
    assert (models_dir / SFACE_FILENAME).stat().st_size > 10_000_000

    engine = FaceEngine(models_dir=models_dir)
    blank = np.full((300, 300, 3), 240, dtype=np.uint8)
    oriented, faces, rot = engine.extract_reference_faces(blank)
    assert oriented.shape == blank.shape
    assert faces == []
    assert rot == 0
