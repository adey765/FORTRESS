import cv2

cap = cv2.VideoCapture(1, cv2.CAP_DSHOW)
for _ in range(30):
    cap.read()
print("Window opening. Press Q on the window to quit.")
while True:
    ok, frame = cap.read()
    print("read:", ok)
    if ok:
        cv2.imshow("live", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break
cap.release()
cv2.destroyAllWindows()