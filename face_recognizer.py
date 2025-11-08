import cv2
import os
import pandas as pd
from datetime import datetime
import pyttsx3
import time

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
TRAINER_FILE = os.path.join(BASE_DIR, "trainer", "trainer.yml")
EMPLOYEE_FILE = os.path.join(BASE_DIR, "employee_records.csv")
ATTENDANCE_FILE = os.path.join(BASE_DIR, "attendance.csv")

engine = pyttsx3.init()
engine.setProperty('rate', 160)

if not os.path.exists(TRAINER_FILE):
    print("[ERROR] Trainer model not found. Run trainer.py first.")
    engine.say("Trainer model not found. Please train first.")
    engine.runAndWait()
    exit()

recognizer = cv2.face.LBPHFaceRecognizer_create()
recognizer.read(TRAINER_FILE)
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

# make sure attendance file exists
if not os.path.exists(ATTENDANCE_FILE) or os.stat(ATTENDANCE_FILE).st_size == 0:
    pd.DataFrame(columns=["ID", "Name", "Date", "Time", "Status"]).to_csv(ATTENDANCE_FILE, index=False)

# helper
def already_marked_today(emp_id, status):
    df = pd.read_csv(ATTENDANCE_FILE)
    today = datetime.now().strftime("%Y-%m-%d")
    mask = (df["ID"].astype(str) == str(emp_id)) & (df["Date"] == today) & (df["Status"] == status)
    return mask.any()

def mark(emp_id, name, status):
    now = datetime.now()
    date = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M:%S")
    df = pd.read_csv(ATTENDANCE_FILE)
    df = df.append({"ID": emp_id, "Name": name, "Date": date, "Time": time_str, "Status": status}, ignore_index=True)
    df.to_csv(ATTENDANCE_FILE, index=False)
    print(f"[MARKED] {name} - {status} at {time_str}")
    engine.say(f"{name}, {status} recorded")
    engine.runAndWait()

# load employees
if not os.path.exists(EMPLOYEE_FILE):
    print("[ERROR] employee_records.csv missing.")
    exit()
employees_df = pd.read_csv(EMPLOYEE_FILE)
employees_df['ID'] = employees_df['ID'].astype(str)

cam = cv2.VideoCapture(0)
if not cam.isOpened():
    print("[ERROR] Cannot open camera.")
    exit()

print("[INFO] Face recognizer running. Press 'q' in window to stop.")
while True:
    ret, frame = cam.read()
    if not ret:
        break
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.2, 5)

    for (x,y,w,h) in faces:
        roi = gray[y:y+h, x:x+w]
        try:
            id_pred, conf = recognizer.predict(roi)
        except Exception:
            continue
        # lower conf = better match for LBPH; adjust threshold as needed
        if conf < 70:
            emp = employees_df[employees_df['ID'] == str(id_pred)]
            if not emp.empty:
                name = emp.iloc[0]['Name']
                # decide status (simple rule: if not yet clocked in -> Clock In else Clock Out)
                if not already_marked_today(id_pred, "Clock In"):
                    mark(id_pred, name, "Clock In")
                elif not already_marked_today(id_pred, "Clock Out"):
                    mark(id_pred, name, "Clock Out")
                else:
                    # already both in/out
                    pass
                label = f"{name} ({int(conf)})"
                color = (0,255,0)
            else:
                label = "Unknown"
                color = (0,0,255)
        else:
            label = "Unknown"
            color = (0,0,255)

        cv2.rectangle(frame, (x,y), (x+w, y+h), color, 2)
        cv2.putText(frame, label, (x, y-10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

    cv2.imshow("Attendance Recognition", frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cam.release()
cv2.destroyAllWindows()
