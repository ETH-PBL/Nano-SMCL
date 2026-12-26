#!/usr/bin/env python3
"""Run the authors' detector (model/best.onnx) on the drone image of the repository.

usage: detect.py REPOSITORY_FOLDER
"""
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

# 'names' stored in model/best.pt
NAMES = ["sink", "door", "fridge", "board", "table", "box", "plant", "drawers",
         "sofa", "cabinet", "chair", "extinguisher", "person"]


def overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    inter = max(w, 0) * max(h, 0)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def detect(root, score_min=0.2, overlap_max=0.5):
    """Thresholds of Table I. Returns [(name, score, x1, y1, x2, y2)]."""
    raw = np.fromfile(root / "code/smcl_yolo_fused/gap9/Input_1.bin", np.uint8)
    image = raw.reshape(256, 256, 3).astype(np.float32).transpose(2, 0, 1)[None] / 255.0
    session = ort.InferenceSession(str(root / "model/best.onnx"), providers=["CPUExecutionProvider"])
    rows = session.run(None, {"images": image})[0][0].T
    kept = []
    for row in rows[np.argsort(-rows[:, 4:].max(axis=1))]:
        cls = int(row[4:].argmax())
        if row[4 + cls] < score_min:
            break
        x, y, w, h = row[:4]
        box = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
        if all(k[0] != NAMES[cls] or overlap(box, k[2:]) < overlap_max for k in kept):
            kept.append((NAMES[cls], float(row[4 + cls]), *map(float, box)))
    return kept


if __name__ == "__main__":
    for found in detect(Path(sys.argv[1])):
        print("%-12s %.2f  box %4.0f %4.0f %4.0f %4.0f" % found)
