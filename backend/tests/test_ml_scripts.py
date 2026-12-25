"""Tests for the dataset scripts, with tiny made-up datasets."""

import random
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from ml.convert_rdd import to_yolo_line
from ml.merge import CLASS_NAMES, convert_line, split_photos
from backend import detector_onnx

ROOT = Path(__file__).resolve().parent.parent.parent


def run(script: str, *args) -> str:
    """Run a script like you would in the terminal, and return what it printed."""
    result = subprocess.run(
        [sys.executable, ROOT / "ml" / script, *map(str, args)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_class_order_is_the_same_everywhere():
    assert CLASS_NAMES == detector_onnx.CLASS_NAMES
    # export.py needs Ultralytics, so we look at its text instead of importing it.
    assert f"CLASS_NAMES = {CLASS_NAMES}".replace("'", '"') in (ROOT / "ml/export.py").read_text()


def test_to_yolo_line():
    # A 200 x 100 photo with a box from (50, 20) to (150, 60).
    assert to_yolo_line(0, 50, 20, 150, 60, 200, 100) == "0 0.500000 0.400000 0.500000 0.400000"
    assert to_yolo_line(1, 150, 0, 300, 100, 200, 100) == "1 0.875000 0.500000 0.250000 1.000000"
    assert to_yolo_line(1, 50, 20, 50, 60, 200, 100) is None  # no width


def test_convert_line():
    class_map = {0: 2, 1: None}
    assert convert_line("0 0.5 0.5 0.2 0.2", class_map) == "2 0.500000 0.500000 0.200000 0.200000"
    assert convert_line("1 0.5 0.5 0.2 0.2", class_map) is None
    # An outline (4 points) becomes the box around it.
    outline = "0 0.1 0.2 0.3 0.2 0.3 0.6 0.1 0.6"
    assert convert_line(outline, class_map) == "2 0.200000 0.400000 0.200000 0.400000"


def test_copies_of_one_photo_stay_together():
    photos = [Path(f"road{n}_jpg.rf.{copy}.jpg") for n in range(100) for copy in "abc"]
    parts = split_photos(photos, random.Random(42))

    assert {split: len(files) for split, files in parts.items()} == {
        "train": 210, "val": 45, "test": 45,
    }
    originals = [{file.name.split(".rf.")[0] for file in files} for files in parts.values()]
    assert not (originals[0] & originals[1] or originals[0] & originals[2])
    assert not originals[1] & originals[2]


@pytest.fixture
def raw(tmp_path):
    """A tiny RDD2022 dataset and a tiny Roboflow dataset."""
    rdd = tmp_path / "RDD2022_India" / "India" / "train"
    (rdd / "images").mkdir(parents=True)
    (rdd / "annotations" / "xmls").mkdir(parents=True)
    codes = ["D40"] * 8 + ["D00"] * 4 + ["D10"] * 4 + ["D20"] * 4 + ["D44"] * 3 + [None] * 5
    for number, code in enumerate(codes):
        Image.new("RGB", (100, 100)).save(rdd / "images" / f"India_{number}.jpg")
        box = "<bndbox><xmin>10</xmin><ymin>20</ymin><xmax>50</xmax><ymax>60</ymax></bndbox>"
        item = f"<object><name>{code}</name>{box}</object>" if code else ""
        (rdd / "annotations" / "xmls" / f"India_{number}.xml").write_text(
            f"<annotation><size><width>100</width><height>100</height></size>{item}</annotation>"
        )

    roboflow = tmp_path / "garbage"
    for split in ("train", "valid"):
        (roboflow / split / "images").mkdir(parents=True)
        (roboflow / split / "labels").mkdir(parents=True)
        for number in range(10):
            name = f"{split}{number}_jpg.rf.abc"
            Image.new("RGB", (64, 64)).save(roboflow / split / "images" / f"{name}.jpg")
            (roboflow / split / "labels" / f"{name}.txt").write_text("0 0.5 0.5 0.2 0.2\n")
    (roboflow / "data.yaml").write_text("names: ['Garbage']\nnc: 1\n")
    return tmp_path


def test_convert_merge_and_draw(raw):
    out = run("convert_rdd.py", "--source", raw / "RDD2022_India", "--out", raw / "rdd_yolo",
              "--backgrounds", 2)
    assert "D44               3  -> skipped" in out
    assert "Photos with boxes: 20, backgrounds kept: 2" in out

    out = run("merge.py", "--sources", raw / "rdd_yolo", raw / "garbage", "--out", raw / "all")
    table = {line.split()[0]: line.split()[1:] for line in out.splitlines() if line[:5].strip() in SPLIT_NAMES}
    boxes = [sum(int(row[column]) for row in table.values()) for column in range(4)]
    assert boxes == [42, 8, 12, 20]  # photos, pothole, crack, garbage
    assert [int(table[split][0]) for split in SPLIT_NAMES] == [29, 7, 6]

    for split in SPLIT_NAMES:
        photos = {file.stem for file in (raw / "all" / "images" / split).iterdir()}
        labels = {file.stem for file in (raw / "all" / "labels" / split).iterdir()}
        assert photos == labels

    run("draw_labels.py", "--data", raw / "all", "--count", 5, "--out", raw / "check")
    assert len(list((raw / "check").iterdir())) == 5


SPLIT_NAMES = ["train", "val", "test"]


def test_merge_stops_at_an_unknown_class(raw):
    (raw / "garbage" / "data.yaml").write_text("names: ['banana']\n")
    result = subprocess.run(
        [sys.executable, ROOT / "ml/merge.py", "--sources", raw / "garbage", "--out", raw / "all"],
        capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert "Unknown class 'banana'" in result.stderr
