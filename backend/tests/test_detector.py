"""Tests for the code around the model. They need no trained model."""

import numpy as np
import pytest

from backend import detector_onnx as detector


def test_letterbox_wide_photo():
    photo = np.zeros((600, 1200, 3), dtype=np.uint8)  # 1200 wide, 600 high
    square, scale, left, top = detector.letterbox(photo)

    assert square.shape == (640, 640, 3)
    assert scale == pytest.approx(640 / 1200)
    assert (left, top) == (0, 160)  # 320 high, so 160 grey above and below
    assert square[0, 0, 0] == 114  # grey border
    assert square[320, 320, 0] == 0  # the photo itself


def test_prepare_swaps_colours_and_axes():
    blue = np.zeros((640, 640, 3), dtype=np.uint8)
    blue[:, :, 0] = 255  # in OpenCV, channel 0 is blue
    batch = detector.prepare(blue)

    assert batch.shape == (1, 3, 640, 640)
    assert batch.dtype == np.float32
    assert batch[0, 0].max() == 0  # red is now first, and empty
    assert batch[0, 2].min() == 1  # blue is last, and 255 became 1.0


def test_read_output_undoes_the_letterbox():
    # The photo is 1200 x 600, so scale = 640/1200 and top = 160 (see above).
    rows = np.array([[160, 240, 320, 320, 0.8761, 0]])
    result = detector.read_output(rows, 640 / 1200, 0, 160, 1200, 600)

    assert len(result) == 1
    assert result[0]["category"] == "pothole"
    assert result[0]["confidence"] == 0.876
    assert result[0]["box"] == [300, 150, 600, 300]
    assert result[0]["area_ratio"] == 0.0625  # (300 x 150) / (1200 x 600)


def test_read_output_filters_and_sorts():
    rows = np.array([
        [0, 0, 100, 100, 0.30, 1],
        [0, 0, 100, 100, 0.24, 1],  # below 0.25: dropped
        [0, 0, 100, 100, 0.90, 2],
        [0, 0, 100, 100, 0.90, 7],  # class 7 does not exist: dropped
        [50, 50, 50, 50, 0.90, 0],  # empty box: dropped
        [-20, -20, 700, 700, 0.50, 0],  # sticks out: cut to the photo
    ])
    result = detector.read_output(rows, 1.0, 0, 0, 640, 640)

    assert [item["category"] for item in result] == ["garbage", "pothole", "crack"]
    assert result[1]["box"] == [0, 0, 640, 640]
    assert result[1]["area_ratio"] == 1.0


def test_no_model_finds_nothing_and_warns(caplog):
    photo = np.zeros((100, 100, 3), dtype=np.uint8)
    assert detector.detect(photo) == []
    assert "No model at" in caplog.text


def test_draw_boxes_changes_only_the_copy():
    photo = np.zeros((300, 300, 3), dtype=np.uint8)
    found = [{"category": "crack", "confidence": 0.5, "box": [50, 50, 200, 200]}]
    drawing = detector.draw_boxes(photo, found)

    assert drawing.shape == photo.shape
    assert drawing.max() > 0
    assert photo.max() == 0


def test_letterbox_survives_a_very_thin_photo():
    square, _, _, _ = detector.letterbox(np.zeros((1, 1600, 3), dtype=np.uint8))
    assert square.shape == (640, 640, 3)
