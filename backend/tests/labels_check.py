"""Labels check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/labels_check.py
The detector itself needs a model file and is not run here; the parsing and the labels are.
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("labels", ROOT / "backend/app/core/labels.py")
lb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lb)

wide85 = [[320, 320, 100, 200, 0.9, 0.95] + [0.0] * 79]
wide84 = [[320, 320, 100, 200, 0.9] + [0.0] * 79]
low = [[320, 320, 100, 200, 0.1, 0.1] + [0.0] * 79]
two = [[100, 100, 50, 50, 0.9, 0.9] + [0.0] * 79, [102, 101, 50, 50, 0.9, 0.8] + [0.0] * 79]
far = [[100, 100, 50, 50, 0.9, 0.9] + [0.0] * 79, [500, 500, 50, 50, 0.9, 0.9] + [0.0] * 79]

checks = {
    "circle label": lb.object_label("circle")["label"] == "Circle",
    "unknown class is unclassified": lb.object_label("weird")["label"] == "Unclassified shape",
    "shape labels are objects": lb.object_label("square")["kind"] == "shape",
    "85-wide rows give a person": len(lb.parse_yolo(wide85, 640, 640)) == 1,
    "84-wide rows give a person": len(lb.parse_yolo(wide84, 640, 640)) == 1,
    "low score is dropped": lb.parse_yolo(low, 640, 640) == [],
    "box is scaled to the image": lb.parse_yolo(wide84, 320, 320)[0]["xyxy"][0] > 0,
    "overlapping boxes are merged": len(lb.parse_yolo(two, 640, 640)) == 1,
    "distant boxes are kept": len(lb.parse_yolo(far, 640, 640)) == 2,
    "unknown row width gives nothing": lb.parse_yolo([[1, 2, 3]], 640, 640) == [],
    "human kind is human": lb.parse_yolo(wide84, 640, 640)[0]["kind"] == "human",
    "no model means not run": (lb.person_detector() is None) == (not lb.MODEL.is_file()),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
