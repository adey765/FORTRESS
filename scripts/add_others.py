from pathlib import Path

import cv2
import numpy as np
from sklearn.datasets import fetch_olivetti_faces

ROOT = Path(__file__).resolve().parent.parent
out = ROOT / "datasets" / "development" / "others"
out.mkdir(parents=True, exist_ok=True)

data = fetch_olivetti_faces()
count = 0
for i, img in enumerate(data.images):
    if i % 3 == 0:
        face = cv2.resize((img * 255).astype(np.uint8), (100, 100))
        face = cv2.equalizeHist(face)
        cv2.imwrite(str(out / f"others_{count:03d}.png"), face)
        count += 1
print("Saved", count, "images in", out)