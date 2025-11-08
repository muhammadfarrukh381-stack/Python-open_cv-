# OPTIONAL: this script still works if you run manually from CMD.
# It will open webcam, wait 5s and capture center face for given emp_id argument.
import sys, os, time, cv2, pandas as pd
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
EMPLOYEE_FILE = os.path.join(BASE_DIR, "employee_records.csv")
if len(sys.argv) > 1:
    emp_id = sys.argv[1]
else:
    emp_id = input("Employee ID: ").strip()
# find name
if os.path.exists(EMPLOYEE_FILE):
    df = pd.read_csv(EMPLOYEE_FILE)
    rec = df[df["ID"].astype(str)==str(emp_id)]
    if rec.empty:
        print("Employee not found.")
        sys.exit(1)
    name = rec.iloc[0]["Name"]
else:
    print("employee_records.csv missing.")
    sys.exit(1)

cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
if not cap.isOpened():
    print("Cannot open camera.")
    sys.exit(1)
print("Look center. Capturing in 5 seconds...")
time.sleep(5)
ret, frame = cap.read()
if not ret:
    print("Failed capture.")
    cap.release()
    sys.exit(1)
gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
faces = face_cascade.detectMultiScale(gray, 1.3, 5)
folder = os.path.join(DATASET_DIR, f"{emp_id}_{name.replace(' ','_')}")
os.makedirs(folder, exist_ok=True)
path = os.path.join(folder, "center.jpg")
if len(faces)>0:
    (x,y,w,h) = faces[0]
    cv2.imwrite(path, gray[y:y+h, x:x+w])
else:
    cv2.imwrite(path, gray)
print("Saved:", path)
cap.release()

