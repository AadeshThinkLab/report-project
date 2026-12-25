"""Step 6: does the ONNX model on our server give the same boxes as PyTorch?

    python ml/compare.py --weights best.pt --images data/civiclens/images/test

It runs the server's own code (backend/detector_onnx.py), so this also checks
our letterbox and our box maths, not only the export.
"""

import argparse
import os
import random
import sys
from pathlib import Path

# So that Python finds the backend folder, one level above ml/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

MIN_OVERLAP = 0.95
MAX_CONFIDENCE_DIFFERENCE = 0.02


def overlap(box1: list, box2: list) -> float:
    """IoU: the shared area divided by the total area. 1 = the same box."""
    width = min(box1[2], box2[2]) - max(box1[0], box2[0])
    height = min(box1[3], box2[3]) - max(box1[1], box2[1])
    if width <= 0 or height <= 0:
        return 0.0
    shared = width * height
    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    return shared / (area1 + area2 - shared)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare PyTorch and ONNX boxes")
    parser.add_argument("--weights", default="best.pt")
    parser.add_argument("--onnx", default="models/best.onnx")
    parser.add_argument("--images", type=Path, default=Path("data/civiclens/images/test"))
    parser.add_argument("--count", type=int, default=10)
    args = parser.parse_args()

    # Must be set before the backend is imported, because it reads it then.
    os.environ["MODEL_PATH"] = str(Path(args.onnx).resolve())
    import cv2
    from ultralytics import YOLO

    from backend.config import CONF_THRESHOLD
    from backend.detector_onnx import detect, load_model

    if load_model() is None:
        raise SystemExit(f"{args.onnx} does not exist. Run ml/export.py first.")
    model = YOLO(args.weights)

    photos = sorted(args.images.iterdir())
    all_same = True
    total_boxes = 0
    for photo in random.Random(0).sample(photos, min(args.count, len(photos))):
        # nms=False: the same end-to-end output as in the ONNX file.
        # rect=False: the same 640x640 letterbox as on the server.
        result = model.predict(
            photo, imgsz=640, conf=CONF_THRESHOLD, nms=False, max_det=300, rect=False, verbose=False
        )[0]
        torch_boxes = [
            (result.names[int(box.cls)], float(box.conf), box.xyxy[0].tolist())
            for box in result.boxes
        ]
        onnx_boxes = detect(cv2.imread(str(photo)))

        # Look for each PyTorch box in the ONNX result.
        missing = 0
        for name, confidence, box in torch_boxes:
            found = any(
                other["category"] == name
                and overlap(other["box"], box) >= MIN_OVERLAP
                and abs(other["confidence"] - confidence) <= MAX_CONFIDENCE_DIFFERENCE
                for other in onnx_boxes
            )
            missing += not found
        same = missing == 0 and len(torch_boxes) == len(onnx_boxes)
        all_same = all_same and same
        total_boxes += len(torch_boxes)
        print(
            f"{'SAME' if same else 'DIFFERENT':10}{photo.name[:40]:42}"
            f"PyTorch {len(torch_boxes)} boxes, ONNX {len(onnx_boxes)} boxes, {missing} not matched"
        )

    if total_boxes == 0:
        print("\nNo boxes at all, so this proves nothing. Try other photos.")
    elif all_same:
        print("\nPASS: both models give the same boxes.")
    else:
        # A box right at the confidence limit can be just in or just out.
        print("\nCHECK the photos marked DIFFERENT. One box near the limit is fine, more is not.")


if __name__ == "__main__":
    main()
