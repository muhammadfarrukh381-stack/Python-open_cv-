import pandas as pd
import os
from datetime import datetime

class EmployeeManager:
    def __init__(self):
        self.employees_file = "data/employees.csv"
        self.ensure_file_exists()
    
    def ensure_file_exists(self):
        if not os.path.exists("data"):
            os.makedirs("data")
        if not os.path.exists(self.employees_file):
            df = pd.DataFrame(columns=["ID", "Name", "Designation", "Salary", "Late_Count", "Salary_Deductions"])
            df.to_csv(self.employees_file, index=False)
    
    def add_employee(self, emp_id, name, designation, salary):
        df = pd.read_csv(self.employees_file)
        if str(emp_id) in df["ID"].astype(str).values:
            return False, "Employee ID already exists"
        
        new_row = {
            "ID": emp_id,
            "Name": name,
            "Designation": designation,
            "Salary": salary,
            "Late_Count": 0,
            "Salary_Deductions": 0
        }
        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        df.to_csv(self.employees_file, index=False)
        return True, "Employee added successfully"
    
    def get_employee(self, emp_id):
        df = pd.read_csv(self.employees_file)
        emp = df[df["ID"].astype(str) == str(emp_id)]
        if emp.empty:
            return None
        return emp.iloc[0].to_dict()
    
    def update_late_count(self, emp_id):
        df = pd.read_csv(self.employees_file)
        idx = df[df["ID"].astype(str) == str(emp_id)].index
        if len(idx) > 0:
            df.loc[idx[0], "Late_Count"] += 1
            # Calculate salary deduction if late count is multiple of 3
            if df.loc[idx[0], "Late_Count"] % 3 == 0:
                current_salary = float(df.loc[idx[0], "Salary"])
                deduction = current_salary * 0.05  # 5% deduction
                df.loc[idx[0], "Salary_Deductions"] += deduction
            df.to_csv(self.employees_file, index=False)
            return True
        return False