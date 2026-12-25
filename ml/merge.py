"""Step 2: combine all datasets into one, with OUR class numbers.

    python ml/merge.py --sources data/raw/rdd_yolo data/raw/potholes data/raw/garbage

Each source is a folder in YOLO format: a data.yaml file, and images/ folders
with labels/ folders next to them. That is what convert_rdd.py makes and what
Roboflow gives you.

Every dataset numbers its classes in its own way: "0" can mean pothole in one
and garbage in another. So we look at the class NAME and give it our number.

The result:
    data/civiclens/data.yaml
    data/civiclens/images/train  images/val  images/test
    data/civiclens/labels/train  labels/val  labels/test
"""

import argparse
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import yaml

# Must be the same order as CLASS_NAMES in backend/detector_onnx.py.
CLASS_NAMES = ["pothole", "crack", "garbage"]

# Class name in a dataset -> our class number. None means "ignore these boxes".
# If merge.py stops with "unknown class", look at the photos and add it here.
NAME_TO_CLASS = {
    "pothole": 0,
    "potholes": 0,
    "crack": 1,
    "cracks": 1,
    "garbage": 2,
    "trash": 2,
    "waste": 2,
    "litter": 2,
}

SPLITS = {"train": 0.70, "val": 0.15, "test": 0.15}
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp"}


def read_class_map(source: Path) -> dict[int, int | None]:
    """Read data.yaml: {their number: our number}."""
    names = yaml.safe_load((source / "data.yaml").read_text())["names"]
    if isinstance(names, dict):  # written as {0: name} instead of [name]
        names = [names[key] for key in sorted(names)]

    class_map = {}
    for number, name in enumerate(names):
        key = str(name).strip().lower()
        if key not in NAME_TO_CLASS:
            raise SystemExit(
                f"Unknown class '{name}' in {source}/data.yaml. "
                "Add it to NAME_TO_CLASS in ml/merge.py (use None to ignore it)."
            )
        class_map[number] = NAME_TO_CLASS[key]
    print(f"{source}: {names} -> {class_map}")
    return class_map


def convert_line(line: str, class_map: dict) -> str | None:
    """Give one label line our class number. None if we ignore that class."""
    number, *values = line.split()
    new_class = class_map[int(number)]
    if new_class is None:
        return None

    values = [float(value) for value in values]
    if len(values) > 4:
        # An outline with many points (x y x y ...) instead of a box. We take
        # the smallest box around it.
        xs, ys = values[0::2], values[1::2]
        width, height = max(xs) - min(xs), max(ys) - min(ys)
        values = [min(xs) + width / 2, min(ys) + height / 2, width, height]
    return f"{new_class} " + " ".join(f"{value:.6f}" for value in values)


def split_photos(photos: list[Path], rng: random.Random) -> dict[str, list[Path]]:
    """Divide the photos 70/15/15.

    Roboflow often stores several edited copies of one photo (turned, darker):
        road12_jpg.rf.AAAA.jpg   road12_jpg.rf.BBBB.jpg
    If one copy is in train and another in test, the model has already seen
    the answer and the test score is too good to be true ("data leakage").
    So copies of the same photo always stay together.
    """
    groups = defaultdict(list)
    for photo in photos:
        groups[photo.stem.split(".rf.")[0]].append(photo)

    names = sorted(groups)  # sort first, so the shuffle is always the same
    rng.shuffle(names)
    first_cut = round(len(names) * SPLITS["train"])
    second_cut = round(len(names) * (SPLITS["train"] + SPLITS["val"]))
    parts = {
        "train": names[:first_cut],
        "val": names[first_cut:second_cut],
        "test": names[second_cut:],
    }
    return {split: [p for name in part for p in groups[name]] for split, part in parts.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge YOLO datasets into data/civiclens")
    parser.add_argument("--sources", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, default=Path("data/civiclens"))
    parser.add_argument("--seed", type=int, default=42, help="same seed = same split")
    args = parser.parse_args()
    if args.out.exists():
        # Old files would mix with the new ones and could end up in two splits.
        raise SystemExit(f"{args.out} already exists. Delete it or choose another --out.")

    rng = random.Random(args.seed)
    photo_counts = Counter()  # split -> photos
    box_counts = Counter()  # (split, class) -> boxes

    for number, source in enumerate(args.sources):
        class_map = read_class_map(source)
        photos = sorted(p for p in source.rglob("images/*") if p.suffix.lower() in PHOTO_TYPES)
        if not photos:
            raise SystemExit(f"No photos found in {source} (looked for images/ folders)")

        # We split each dataset on its own, so that every split gets a fair
        # share of each one.
        for split, split_list in split_photos(photos, rng).items():
            images_dir = args.out / "images" / split
            labels_dir = args.out / "labels" / split
            images_dir.mkdir(parents=True, exist_ok=True)
            labels_dir.mkdir(parents=True, exist_ok=True)

            for photo in split_list:
                label = photo.parent.parent / "labels" / f"{photo.stem}.txt"
                old_lines = label.read_text().splitlines() if label.exists() else []
                converted = [convert_line(line, class_map) for line in old_lines if line.strip()]
                lines = [line for line in converted if line]

                # A prefix, because two datasets can both have a "1.jpg".
                new_name = f"s{number}_{photo.stem}"
                shutil.copy2(photo, images_dir / f"{new_name}{photo.suffix.lower()}")
                (labels_dir / f"{new_name}.txt").write_text("\n".join(lines))

                photo_counts[split] += 1
                for line in lines:
                    box_counts[split, int(line.split()[0])] += 1

    # The file that tells YOLO where everything is. Without a "path", YOLO
    # looks next to this file, so you can move the folder.
    data = {f"{split}": f"images/{split}" for split in SPLITS}
    data["names"] = dict(enumerate(CLASS_NAMES))
    (args.out / "data.yaml").write_text(yaml.safe_dump(data, sort_keys=False))

    print(f"\n{'split':8}{'photos':>8}" + "".join(f"{name:>10}" for name in CLASS_NAMES))
    for split in SPLITS:
        boxes = "".join(f"{box_counts[split, number]:>10}" for number in range(len(CLASS_NAMES)))
        print(f"{split:8}{photo_counts[split]:>8}{boxes}")
    print("(The class columns count boxes.)")
    print(f"Saved in {args.out}")


if __name__ == "__main__":
    main()
