"""Step 5: turn the trained model (best.pt) into an ONNX file for the server.

    python ml/export.py --weights best.pt

best.pt can only be opened with PyTorch, which is too big for our free server.
ONNX is a common format for models, and ONNX Runtime is small and fast.
"""

import argparse
import shutil
from pathlib import Path

import onnxruntime
from ultralytics import YOLO

# Must be the same order as CLASS_NAMES in backend/detector_onnx.py.
CLASS_NAMES = ["pothole", "crack", "garbage"]


def main() -> None:
    parser = argparse.ArgumentParser(description="best.pt -> best.onnx")
    parser.add_argument("--weights", type=Path, default=Path("best.pt"))
    parser.add_argument("--out", type=Path, default=Path("models/best.onnx"))
    args = parser.parse_args()

    model = YOLO(args.weights)
    names = [model.names[number] for number in sorted(model.names)]
    if names != CLASS_NAMES:
        raise SystemExit(f"This model has the classes {names}, but we need {CLASS_NAMES}")

    # nms=False    use YOLO26's "end-to-end" output, which has no double boxes.
    #              Without it, the output has another shape: (1, 7, 8400).
    # max_det=300  at most 300 boxes per photo -> output (1, 300, 6)
    exported = model.export(format="onnx", imgsz=640, nms=False, max_det=300)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(exported, args.out)

    # Open the file the way the server does, and look at the shape.
    session = onnxruntime.InferenceSession(str(args.out), providers=["CPUExecutionProvider"])
    shape = session.get_outputs()[0].shape
    print(f"\nSaved {args.out} ({args.out.stat().st_size / 1e6:.0f} MB)")
    print(f"Input shape:  {session.get_inputs()[0].shape}")
    print(f"Output shape: {shape}  = [photos, boxes, (x1, y1, x2, y2, confidence, class)]")
    if shape != [1, 300, 6]:
        raise SystemExit("WRONG SHAPE: the server needs [1, 300, 6]. Check the Ultralytics version.")


if __name__ == "__main__":
    main()
