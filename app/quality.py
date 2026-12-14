import cv2

MIN_BRIGHT, MAX_BRIGHT = 60, 200
MIN_CONTRAST = 25
MIN_SHARPNESS = 30
MIN_FACE_W = 100


def frame_issues(gray):
    """Used when no face is found (e.g. black screen)."""
    m = float(gray.mean())
    if m < MIN_BRIGHT:
        return ["LOW_BRIGHTNESS"]
    if m > MAX_BRIGHT:
        return ["TOO_BRIGHT"]
    return []


def face_issues(gray, rect):
    x, y, w, h = rect
    H, W = gray.shape
    crop = gray[y:y + h, x:x + w]
    issues = []
    m = float(crop.mean())
    if m < MIN_BRIGHT:
        issues.append("LOW_BRIGHTNESS")
    elif m > MAX_BRIGHT:
        issues.append("TOO_BRIGHT")
    if float(crop.std()) < MIN_CONTRAST:
        issues.append("LOW_CONTRAST")
    small = cv2.resize(crop, (100, 100))
    if cv2.Laplacian(small, cv2.CV_64F).var() < MIN_SHARPNESS:
        issues.append("IMAGE_TOO_BLURRY")
    if w < MIN_FACE_W:
        issues.append("FACE_TOO_SMALL")
    cx, cy = x + w / 2, y + h / 2
    if abs(cx - W / 2) > 0.25 * W or abs(cy - H / 2) > 0.25 * H:
        issues.append("FACE_NOT_CENTERED")
    return issues