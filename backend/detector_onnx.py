"""Runs the trained YOLO model with ONNX Runtime (no PyTorch needed).

    photo -> letterbox to 640x640 -> model -> boxes -> undo the letterbox

"Letterbox" means: shrink the photo until it fits in a square and fill the
rest with grey, like the black bars around a film on TV. The model was trained
on 640x640 squares, and simply stretching the photo would deform the potholes.
"""

import logging
import threading

import cv2
import numpy as np
import onnxruntime

from backend import config

logger = logging.getLogger("civiclens.detector")

# The position in the list is the class number the model was trained with.
# It must match ml/merge.py. Never change the order after training.
CLASS_NAMES = ["pothole", "crack", "garbage"]

INPUT_SIZE = 640
GREY = 114  # the same grey that was used in training

# Colours for drawing, as (blue, green, red) because OpenCV uses that order.
COLOURS = {"pothole": (40, 40, 220), "crack": (0, 140, 255), "garbage": (60, 160, 40)}

# The loaded model. We load it once and keep it, because loading is slow.
_model = None
# Only one photo at a time goes through the model. Two at once could need more
# memory than Render's free 512 MB.
_lock = threading.Lock()


def load_model():
    """Load the model the first time. Returns None if the file isn't there."""
    global _model
    if _model is not None:
        return _model

    if not config.MODEL_PATH.exists():
        logger.warning(
            "No model at %s, so the AI finds nothing. Train it (see README) "
            "and put best.onnx there.", config.MODEL_PATH,
        )
        return None

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 1  # the free server has less than 1 CPU
    # Use less memory, even if it is a few milliseconds slower.
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    model = onnxruntime.InferenceSession(
        str(config.MODEL_PATH), options, providers=["CPUExecutionProvider"]
    )

    # Each row must be [x1, y1, x2, y2, confidence, class]: 6 numbers.
    shape = model.get_outputs()[0].shape
    if len(shape) != 3 or shape[2] != 6:
        raise RuntimeError(
            f"{config.MODEL_PATH} has output shape {shape}, but we need "
            "(1, 300, 6). Export it again with ml/export.py."
        )

    logger.info("Loaded the model %s, output shape %s", config.MODEL_PATH.name, shape)
    _model = model
    return _model


# ---------- The steps before the model ----------
def letterbox(pixels: np.ndarray) -> tuple[np.ndarray, float, int, int]:
    """Fit the photo in a grey square.

    Returns (square, scale, left, top). We need the last three to undo it.
    """
    height, width = pixels.shape[:2]
    scale = min(INPUT_SIZE / width, INPUT_SIZE / height)
    new_width, new_height = round(width * scale), round(height * scale)
    small = cv2.resize(pixels, (new_width, new_height), interpolation=cv2.INTER_LINEAR)

    left = (INPUT_SIZE - new_width) // 2
    top = (INPUT_SIZE - new_height) // 2
    square = np.full((INPUT_SIZE, INPUT_SIZE, 3), GREY, dtype=np.uint8)
    square[top:top + new_height, left:left + new_width] = small
    return square, scale, left, top


def prepare(square: np.ndarray) -> np.ndarray:
    """Give the pixels the shape and the numbers that the model expects."""
    rgb = square[:, :, ::-1]  # OpenCV has blue first, the model wants red first
    chw = rgb.transpose(2, 0, 1)  # (height, width, colour) -> (colour, height, width)
    batch = chw[np.newaxis]  # add "1 photo" in front: (1, 3, 640, 640)
    return batch.astype(np.float32) / 255  # 0..255 -> 0..1


# ---------- The step after the model ----------
def read_output(
    rows: np.ndarray, scale: float, left: int, top: int, width: int, height: int
) -> list[dict]:
    """Turn the model's rows into detections, in the pixels of the photo.

    YOLO26 already removes double boxes itself ("end-to-end"), so we don't
    need the usual extra step called NMS.
    """
    detections = []
    for x1, y1, x2, y2, confidence, class_id in rows.tolist():
        if confidence < config.CONF_THRESHOLD or int(class_id) >= len(CLASS_NAMES):
            continue

        # Undo the letterbox: remove the grey border, then scale back up.
        # min/max keep the box inside the photo.
        x1 = min(max((x1 - left) / scale, 0), width)
        y1 = min(max((y1 - top) / scale, 0), height)
        x2 = min(max((x2 - left) / scale, 0), width)
        y2 = min(max((y2 - top) / scale, 0), height)
        area = (x2 - x1) * (y2 - y1)
        if x2 <= x1 or y2 <= y1:
            continue

        detections.append({
            "category": CLASS_NAMES[int(class_id)],
            "confidence": round(confidence, 3),
            "box": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
            "area_ratio": round(area / (width * height), 4),
        })

    detections.sort(key=lambda detection: detection["confidence"], reverse=True)
    return detections


# ---------- What the routes use ----------
def detect(pixels: np.ndarray) -> list[dict]:
    """Find potholes, cracks and garbage in a photo. Most confident first."""
    with _lock:
        model = load_model()
        if model is None:
            return []
        square, scale, left, top = letterbox(pixels)
        input_name = model.get_inputs()[0].name
        output = model.run(None, {input_name: prepare(square)})[0]  # (1, 300, 6)

    height, width = pixels.shape[:2]
    return read_output(output[0], scale, left, top, width, height)


def draw_boxes(pixels: np.ndarray, detections: list[dict]) -> np.ndarray:
    """Return a copy of the photo with a box and a label for each detection."""
    drawing = pixels.copy()
    # Thicker lines and bigger text on bigger photos.
    thickness = max(2, round(max(pixels.shape[:2]) / 400))
    text_size = thickness / 4

    for detection in detections:
        x1, y1, x2, y2 = (round(value) for value in detection["box"])
        colour = COLOURS[detection["category"]]
        cv2.rectangle(drawing, (x1, y1), (x2, y2), colour, thickness)

        label = f"{detection['category']} {detection['confidence']:.0%}"
        (text_width, text_height), _ = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, text_size, thickness // 2
        )
        # Put the label above the box, or inside it if there is no room above.
        bottom = y1 if y1 > text_height + 10 else y1 + text_height + 10
        cv2.rectangle(
            drawing, (x1, bottom - text_height - 10), (x1 + text_width + 8, bottom), colour, -1
        )
        cv2.putText(
            drawing, label, (x1 + 4, bottom - 6), cv2.FONT_HERSHEY_SIMPLEX,
            text_size, (255, 255, 255), thickness // 2, cv2.LINE_AA,
        )
    return drawing
