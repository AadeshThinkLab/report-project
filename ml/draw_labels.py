"""Step 3: draw the labels on some photos, to check them by eye.

    python ml/draw_labels.py --split train --count 20

Always do this BEFORE training. Wrong labels give no error message, only a bad
model hours later. Look for: boxes in the wrong place, wrong names, and
problems that nobody labelled.
"""

import argparse
import random
from pathlib import Path

import cv2
import yaml

COLOURS = [(40, 40, 220), (0, 140, 255), (60, 160, 40)]  # blue, green, red order


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw YOLO labels on photos")
    parser.add_argument("--data", type=Path, default=Path("data/civiclens"))
    parser.add_argument("--split", choices=["train", "val", "test"], default="train")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0, help="another number = other photos")
    parser.add_argument("--out", type=Path, default=Path("runs/label_check"))
    args = parser.parse_args()

    names = yaml.safe_load((args.data / "data.yaml").read_text())["names"]
    photos = sorted((args.data / "images" / args.split).iterdir())
    chosen = random.Random(args.seed).sample(photos, min(args.count, len(photos)))
    args.out.mkdir(parents=True, exist_ok=True)

    for photo in chosen:
        picture = cv2.imread(str(photo))
        height, width = picture.shape[:2]
        label = args.data / "labels" / args.split / f"{photo.stem}.txt"

        for line in label.read_text().splitlines():
            number, centre_x, centre_y, box_w, box_h = (float(value) for value in line.split())
            # From parts of 1 back to pixels, and from centre to corners.
            x1, x2 = (round((centre_x + side * box_w / 2) * width) for side in (-1, 1))
            y1, y2 = (round((centre_y + side * box_h / 2) * height) for side in (-1, 1))
            colour = COLOURS[int(number)]
            cv2.rectangle(picture, (x1, y1), (x2, y2), colour, 2)
            cv2.putText(
                picture, names[int(number)], (x1, max(15, y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, colour, 2,
            )
        cv2.imwrite(str(args.out / f"{photo.stem}.jpg"), picture)

    print(f"Saved {len(chosen)} photos in {args.out}")


if __name__ == "__main__":
    main()
