from flask import Flask, send_file, render_template, Response, request, redirect, url_for, flash
import cv2
import os
import pandas as pd
from datetime import datetime, timedelta
import numpy as np
import face_recognition
import pickle
from io import BytesIO
from modules.attendance_manager import AttendanceManager
from modules.employee_manager import EmployeeManager
from apscheduler.schedulers.background import BackgroundScheduler  # 🟢 for auto absence scheduling


app = Flask(__name__)
app.secret_key = "secret123"

# Initialize managers
attendance_manager = AttendanceManager()
employee_manager = EmployeeManager()

camera = None
known_faces = {}
recognition_active = False
recognition_action = None

# =================== CAMERA CONTROL =================== #
@app.route("/start_camera", methods=["POST"])
def start_camera():
    global camera
    if camera is None or not camera.isOpened():
        camera = cv2.VideoCapture(0)
        flash("Camera started successfully.", "success")
    else:
        flash("Camera is already running.", "info")
    return redirect(url_for("index"))

@app.route('/download_report', methods=['POST'])
def download_report():
    emp_id = request.form.get('emp_id', '').strip()
    designation = request.form.get('department', '').strip()
    date = request.form.get('date', '').strip()

    start_date = date if date else None
    end_date = date if date else None

    try:
        df = attendance_manager.export_attendance_report(
            start_date=start_date, end_date=end_date,
            emp_id=emp_id if emp_id else None,
            designation=designation if designation else None
        )
        if df.empty:
            flash("No records found for the selected filters.", "warning")
            return redirect(url_for('index'))

        output = BytesIO()
        filename = f"attendance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        df.to_csv(output, index=False)
        output.seek(0)
        return send_file(output, as_attachment=True, download_name=f"{filename}.csv", mimetype='text/csv')
    except Exception as e:
        flash(f"Error generating report: {str(e)}", "danger")
        return redirect(url_for('index'))

@app.route("/stop_camera", methods=["POST"])
def stop_camera():
    global camera
    if camera is not None and camera.isOpened():
        camera.release()
        flash("Camera stopped successfully.", "danger")
    else:
        flash("Camera is not running.", "info")
    return redirect(url_for("index"))

# =================== OPTIMIZED FRAME GENERATOR =================== #
def generate_frames():
    global camera, recognition_active, known_faces
    if camera is None:
        return

    cv2.setUseOptimized(True)
    cv2.setNumThreads(4)

    frame_count = 0
    fps_target = 10
    frame_interval = 1.0 / fps_target
    last_time = 0
    last_recognized = []

    while True:
        success, frame = camera.read()
        if not success:
            break

        current_time = cv2.getTickCount() / cv2.getTickFrequency()
        if (current_time - last_time) < frame_interval:
            continue
        last_time = current_time
        frame_count += 1

        if recognition_active and known_faces and frame_count % 3 == 0:
            small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
            rgb_small_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)

            faces = face_recognition.face_locations(rgb_small_frame, model='hog')
            encodings = face_recognition.face_encodings(rgb_small_frame, faces)

            last_recognized.clear()

            for (top, right, bottom, left), encoding in zip(faces, encodings):
                matches = face_recognition.compare_faces(list(known_faces.values()), encoding, tolerance=0.45)
                face_dist = face_recognition.face_distance(list(known_faces.values()), encoding)
                best_match_index = np.argmin(face_dist)

                if matches[best_match_index]:
                    emp_id = list(known_faces.keys())[best_match_index]
                    emp = employee_manager.get_employee(emp_id)
                    if emp:
                        scale_factor = 4
                        top, right, bottom, left = [v * scale_factor for v in (top, right, bottom, left)]

                        cv2.rectangle(frame, (left, top), (right, bottom), (0, 255, 0), 2)
                        cv2.putText(frame, f"{emp['Name']} - {emp['Designation']}",
                                    (left, top - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

                        action = recognition_action if recognition_action else "in"
                        attendance_manager.mark_attendance(emp_id, emp['Name'], emp['Designation'], action)
                        last_recognized.append(emp['Name'])

        if last_recognized:
            cv2.putText(frame, f"Recognized: {', '.join(last_recognized)}",
                        (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 0), 2)

        ret, buffer = cv2.imencode('.jpg', frame)
        frame = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

# =================== ROUTES =================== #
@app.route('/')
def index():
    summary = attendance_manager.get_attendance_summary()
    chart_labels = ["Present", "Absent", "Late"]
    chart_values = [summary['present'], summary['absent'], summary['late']]

    today = datetime.now().strftime("%Y-%m-%d")
    daily_attendance = attendance_manager.load_daily_attendance(today)
    employees = employee_manager.get_all_employees()

    return render_template("index.html",
                           attendance=daily_attendance.to_dict(orient='records'),
                           chart_labels=chart_labels,
                           chart_values=chart_values,
                           employees=employees,
                           recognition_active=recognition_active,
                           recognition_action=recognition_action)

@app.route('/add_employee', methods=['POST'])
def add_employee():
    try:
        employee_manager.add_employee(
            request.form['id'],
            request.form['name'],
            request.form.get('designation', ''),
            request.form.get('salary', '')
        )
        flash("Employee added successfully!", "success")
    except ValueError as e:
        flash(str(e), "danger")
    return redirect(url_for("index"))

@app.route('/employee_dashboard')
def employee_dashboard():
    employees = employee_manager.get_all_employees()
    rows = []
    for emp in employees:
        emp_id = str(emp['ID'])
        late_days_10 = int(attendance_manager.calculate_late_days(emp_id, days=10))
        consecutive = int(attendance_manager.calculate_consecutive_lates(emp_id, window=3))
        deduction = float(employee_manager.calculate_salary_deduction_consecutive(emp_id, consecutive))
        rows.append({
            'ID': emp_id,
            'Name': emp['Name'],
            'Designation': emp['Designation'],
            'Salary': emp.get('Salary', 0),
            'Late_Days_10': late_days_10,
            'Consecutive_Late': consecutive,
            'Deduction': deduction
        })
    return render_template('employee_dashboard.html', employees=rows)

@app.route('/employees_list')
def employees_list():
    end_date = datetime.now()
    start_date = end_date - timedelta(days=29)
    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")
    df = attendance_manager.export_attendance_report(start_date=start_str, end_date=end_str)
    rows = df.to_dict('records') if not df.empty else []
    return render_template('employees_list.html', attendance=rows, start_date=start_str, end_date=end_str)

@app.route('/register_face', methods=['POST'])
def register_face():
    global camera
    emp_id = request.form['emp_id']
    if camera is None or not camera.isOpened():
        flash("Camera not started! Please start the stream first.", "warning")
        return redirect(url_for("index"))

    success, frame = camera.read()
    if not success:
        flash("Failed to capture face!", "danger")
        return redirect(url_for("index"))

    emp_dir = os.path.join("dataset", emp_id)
    os.makedirs(emp_dir, exist_ok=True)

    img_path = os.path.join(emp_dir, f"{emp_id}.jpg")
    cv2.imwrite(img_path, frame)
    flash(f"Face registered for Employee {emp_id}", "success")
    return redirect(url_for("index"))

@app.route('/train_model', methods=['POST'])
def train_model():
    known_faces = {}
    base_dir = "dataset"
    for emp_folder in os.listdir(base_dir):
        emp_path = os.path.join(base_dir, emp_folder)
        for img_name in os.listdir(emp_path):
            img_path = os.path.join(emp_path, img_name)
            image = face_recognition.load_image_file(img_path)
            encodings = face_recognition.face_encodings(image)
            if encodings:
                known_faces[emp_folder] = encodings[0]

    with open("encodings.pkl", "wb") as f:
        pickle.dump(known_faces, f)

    flash("Model trained successfully!", "success")
    return redirect(url_for("index"))

@app.route('/start_recognition', methods=['POST'])
def start_recognition():
    global recognition_active, known_faces, recognition_action
    if not os.path.exists("encodings.pkl"):
        flash("Please train the model first!", "warning")
        return redirect(url_for("index"))

    with open("encodings.pkl", "rb") as f:
        known_faces = pickle.load(f)

    recognition_action = request.form.get('action', 'in')
    recognition_active = True
    flash(f"Recognition started for action: {recognition_action}. Faces will be detected in real-time.", "success")
    return redirect(url_for("index"))

@app.route('/stop_recognition', methods=['POST'])
def stop_recognition():
    global recognition_active, recognition_action
    recognition_active = False
    recognition_action = None
    flash("Recognition stopped.", "info")
    return redirect(url_for("index"))

@app.route('/delete_employee', methods=['POST'])
def delete_employee():
    emp_id = request.form['emp_id']
    if employee_manager.delete_employee(emp_id):
        emp_dir = os.path.join("dataset", emp_id)
        if os.path.exists(emp_dir):
            import shutil
            shutil.rmtree(emp_dir)
        flash(f"Employee {emp_id} deleted successfully!", "success")
    else:
        flash("Failed to delete employee!", "danger")
    return redirect(url_for("index"))

@app.route('/query_deductions', methods=['POST'])
def query_deductions():
    deductions = []
    employees = employee_manager.get_all_employees()

    for emp in employees:
        emp_id = str(emp['ID'])
        late_days = attendance_manager.calculate_late_days(emp_id, days=10)
        consecutive = attendance_manager.calculate_consecutive_lates(emp_id, window=3)
        deduction = employee_manager.calculate_salary_deduction_consecutive(emp_id, consecutive)

        if deduction > 0:
            deductions.append({
                'ID': emp_id,
                'Name': emp['Name'],
                'Late_Days_10': int(late_days),
                'Consecutive_Late': int(consecutive),
                'Deduction': deduction
            })

    if deductions:
        message = "Salary Deductions (1 day's salary if 3 consecutive late days): " + "; ".join(
            [f"{d['Name']} ({d['ID']}): ${d['Deduction']:.2f}" for d in deductions])
        flash(message, "info")
    else:
        flash("No salary deductions based on consecutive late rule.", "info")
    return redirect(url_for("employee_dashboard"))

@app.route('/clear_all_data', methods=['POST'])
def clear_all_data():
    employee_manager.clear_all_employees()
    if os.path.exists("dataset"):
        import shutil
        shutil.rmtree("dataset")
    if os.path.exists("encodings.pkl"):
        os.remove("encodings.pkl")

    flash("All employee data, face data, and attendance records have been cleared.", "success")
    return redirect(url_for("index"))

# =================== ABSENT MARKING =================== #
def mark_daily_absent():
    today = datetime.now().strftime("%Y-%m-%d")
    employees = employee_manager.get_all_employees()
    df = attendance_manager.load_daily_attendance(today)

    for emp in employees:
        emp_id = emp["ID"]
        name = emp["Name"]
        designation = emp["Designation"]

        if df[df['ID'] == emp_id].empty:
            attendance_manager.mark_attendance(emp_id, name, designation, "absent")
            print(f"[AUTO] Marked {name} ({emp_id}) as ABSENT.")

@app.route('/mark_all_absent', methods=['POST'])
def mark_all_absent():
    mark_daily_absent()
    flash("All unmarked employees have been marked ABSENT for today.", "info")
    return redirect(url_for("index"))

# ========== SCHEDULER SETUP ==========
scheduler = BackgroundScheduler()
scheduler.add_job(mark_daily_absent, 'cron', hour=21, minute=0)  # Run at 9 PM
scheduler.start()

# =================== MAIN =================== #
if __name__ == '__main__':
    app.run(debug=True)
