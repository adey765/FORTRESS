import cv2

for i in range(5):
    cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
    ok, frame = False, None
    if cap.isOpened():
        for _ in range(30):  # warm-up: first frames are often black
            cap.read()
        ok, frame = cap.read()
    if ok and frame is not None:
        print(f"index {i}: WORKS, mean brightness {frame.mean():.0f}, "
              f"size {frame.shape[1]}x{frame.shape[0]}")
    else:
        print(f"index {i}: no image")
    cap.release()