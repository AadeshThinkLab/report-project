"""Step 1: turn the RDD2022 road damage labels into YOLO labels.

    python ml/convert_rdd.py --source data/raw/RDD2022_India --out data/raw/rdd_yolo

RDD2022 describes boxes in XML files (the "Pascal VOC" format):
    corners in pixels:                     xmin ymin xmax ymax
YOLO wants one .txt file per photo, with one line per box:
    class, centre, size as parts of 1:     0 0.512 0.730 0.120 0.080

Damage codes in RDD2022:
    D40 = pothole                          -> pothole
    D00, D10, D20 = three types of crack   -> crack
    anything else (worn paint, ...)        -> skipped
"""

import argparse
import random
import shutil
import xml.etree.ElementTree as ElementTree
from collections import Counter
from pathlib import Path

NAMES = ["pothole", "crack"]
CODE_TO_CLASS = {"D40": 0, "D00": 1, "D10": 1, "D20": 1}


def to_yolo_line(class_id, xmin, ymin, xmax, ymax, width, height) -> str | None:
    """Corners in pixels -> one YOLO line. None if the box is empty."""
    # Some boxes stick out of the photo a little. Cut them off at the edge.
    xmin, xmax = max(0, xmin), min(width, xmax)
    ymin, ymax = max(0, ymin), min(height, ymax)
    if xmax <= xmin or ymax <= ymin:
        return None
    centre_x = (xmin + xmax) / 2 / width
    centre_y = (ymin + ymax) / 2 / height
    return (
        f"{class_id} {centre_x:.6f} {centre_y:.6f} "
        f"{(xmax - xmin) / width:.6f} {(ymax - ymin) / height:.6f}"
    )


def read_xml(path: Path, codes: Counter) -> tuple[list[str], int]:
    """Read one XML file. Returns (YOLO lines, number of objects in the file)."""
    root = ElementTree.parse(path).getroot()
    width = float(root.findtext("size/width"))
    height = float(root.findtext("size/height"))
    objects = root.findall("object")

    lines = []
    for item in objects:
        code = item.findtext("name").strip()
        codes[code] += 1
        if code not in CODE_TO_CLASS:
            continue
        corners = [float(item.findtext(f"bndbox/{key}")) for key in ("xmin", "ymin", "xmax", "ymax")]
        line = to_yolo_line(CODE_TO_CLASS[code], *corners, width, height)
        if line:
            lines.append(line)
    return lines, len(objects)


def main() -> None:
    parser = argparse.ArgumentParser(description="RDD2022 (XML) -> YOLO labels")
    parser.add_argument("--source", type=Path, required=True, help="the unzipped RDD2022 folder")
    parser.add_argument("--out", type=Path, default=Path("data/raw/rdd_yolo"))
    parser.add_argument(
        "--backgrounds", type=int, default=300,
        help="photos of undamaged road to keep; they teach the model when to say nothing",
    )
    args = parser.parse_args()

    # Search all subfolders, so it doesn't matter how deep the zip was.
    xml_files = sorted(args.source.rglob("*.xml"))
    photos = {path.stem: path for path in args.source.rglob("*.jpg")}
    if not xml_files or not photos:
        raise SystemExit(f"No .xml or no .jpg files found in {args.source}")

    codes = Counter()  # how often each damage code appears
    with_boxes = []  # (photo, its YOLO lines)
    backgrounds = []  # photos where the XML has no object at all
    for xml_file in xml_files:
        photo = photos.get(xml_file.stem)
        if photo is None:
            continue
        lines, object_count = read_xml(xml_file, codes)
        if lines:
            with_boxes.append((photo, lines))
        elif object_count == 0:
            backgrounds.append((photo, []))
        # Photos with only skipped damage are left out completely.

    random.Random(42).shuffle(backgrounds)
    chosen = with_boxes + backgrounds[: args.backgrounds]

    (args.out / "images").mkdir(parents=True, exist_ok=True)
    (args.out / "labels").mkdir(parents=True, exist_ok=True)
    for photo, lines in chosen:
        shutil.copy2(photo, args.out / "images" / photo.name)
        (args.out / "labels" / f"{photo.stem}.txt").write_text("\n".join(lines))
    # The same small file that Roboflow adds, so merge.py can treat both alike.
    (args.out / "data.yaml").write_text(f"names: {NAMES}\n")

    print("Damage codes found:")
    for code, count in codes.most_common():
        target = NAMES[CODE_TO_CLASS[code]] if code in CODE_TO_CLASS else "skipped"
        print(f"  {code:12} {count:6}  -> {target}")
    print(f"Photos with boxes: {len(with_boxes)}, backgrounds kept: {len(chosen) - len(with_boxes)}")
    print(f"Saved in {args.out}")


if __name__ == "__main__":
    main()
