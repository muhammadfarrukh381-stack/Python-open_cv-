import pandas as pd
import os
from datetime import datetime

class AttendanceManager:
    def __init__(self):
        self.base_dir = "attendance"
        self.ensure_directory_exists()
    
    def ensure_directory_exists(self):
        if not os.path.exists(self.base_dir):
            os.makedirs(self.base_dir)
    
    def get_daily_file(self, date=None):
        if date is None:
            date = datetime.now().strftime('%Y-%m-%d')
        return os.path.join(self.base_dir, f"attendance_{date}.csv")
    
    def initialize_daily_file(self, date=None):
        file_path = self.get_daily_file(date)
        if not os.path.exists(file_path):
            df = pd.DataFrame(columns=["ID", "Name", "Designation", "Clock_In", "Clock_Out", "Late", "Date"])
            df.to_csv(file_path, index=False)
    
    def mark_attendance(self, emp_data, clock_type="in"):
        current_date = datetime.now().strftime('%Y-%m-%d')
        current_time = datetime.now().strftime('%H:%M:%S')
        
        # Initialize daily file if not exists
        self.initialize_daily_file(current_date)
        file_path = self.get_daily_file(current_date)
        
        df = pd.read_csv(file_path)
        emp_id = str(emp_data["ID"])
        
        # Check if employee already has an entry for today
        emp_record = df[df["ID"].astype(str) == emp_id]
        
        if clock_type == "in":
            if emp_record.empty:
                # New entry for today
                new_record = {
                    "ID": emp_id,
                    "Name": emp_data["Name"],
                    "Designation": emp_data["Designation"],
                    "Clock_In": current_time,
                    "Clock_Out": "",
                    "Late": "No",
                    "Date": current_date
                }
                
                # Check if late (after 9:15 AM)
                time_obj = datetime.strptime(current_time, '%H:%M:%S')
                if time_obj.hour > 9 or (time_obj.hour == 9 and time_obj.minute > 15):
                    new_record["Late"] = "Yes"
                    return True, "Late"
                
                df = pd.concat([df, pd.DataFrame([new_record])], ignore_index=True)
                df.to_csv(file_path, index=False)
                return True, "Clocked In"
            return False, "Already clocked in"
        
        elif clock_type == "out" and not emp_record.empty:
            idx = emp_record.index[0]
            df.loc[idx, "Clock_Out"] = current_time
            df.to_csv(file_path, index=False)
            return True, "Clocked Out"
        
        return False, "No clock-in record found"
    
    def get_attendance_summary(self, date=None):
        if date is None:
            date = datetime.now().strftime('%Y-%m-%d')
        
        file_path = self.get_daily_file(date)
        if not os.path.exists(file_path):
            return {"present": 0, "late": 0, "absent": 0}, []
        
        df = pd.read_csv(file_path)
        present = len(df)
        late = len(df[df["Late"] == "Yes"])
        
        # Get total employees from employees.csv to calculate absent
        employees_df = pd.read_csv("data/employees.csv")
        total_employees = len(employees_df)
        absent = total_employees - present
        
        return {
            "present": present,
            "late": late,
            "absent": absent
        }, df.to_dict('records')
    
    def get_last_10_days_records(self):
        all_files = sorted([f for f in os.listdir(self.base_dir) if f.startswith("attendance_")])[-10:]
        all_records = []
        
        for file in all_files:
            df = pd.read_csv(os.path.join(self.base_dir, file))
            all_records.extend(df.to_dict('records'))
            
        return all_records