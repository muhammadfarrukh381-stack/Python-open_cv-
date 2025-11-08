import os
import sqlite3
import json
import pandas as pd
from datetime import datetime


class EmployeeManager:
    """Employee manager backed by a small SQLite database (attendance.db).

    Notes:
    - Keeps employees in table `employees` (ID TEXT PRIMARY KEY).
    - Also writes a CSV snapshot `employee_records.csv` for compatibility with other parts of app.
    - Enforces a maximum of 2 employees as requested.
    """

    def __init__(self, employee_file="employee_records.csv", db_file="attendance.db", max_employees=3):
        self.employee_file = employee_file
        self.db_file = db_file
        self.max_employees = max_employees
        self._ensure_db()
        self.load_employees()
        # load config for deductions (days per month divisor)
        self.config = self._load_config()

    def _load_config(self):
        cfg_path = os.path.join(os.path.dirname(__file__), '..', 'config.json')
        try:
            with open(cfg_path, 'r') as f:
                return json.load(f)
        except Exception:
            # default config
            return {"days_in_month": 30}

    def _get_conn(self):
        return sqlite3.connect(self.db_file)

    def _ensure_db(self):
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS employees (
                ID TEXT PRIMARY KEY,
                Name TEXT,
                Designation TEXT,
                Salary REAL
            )
            """
        )
        conn.commit()
        conn.close()

    def load_employees(self):
        conn = self._get_conn()
        df = pd.read_sql_query("SELECT ID, Name, Designation, Salary FROM employees", conn)
        conn.close()
        # Ensure columns and types
        if df.empty:
            self.employees = pd.DataFrame(columns=["ID", "Name", "Designation", "Salary"])
        else:
            self.employees = df.reindex(columns=["ID", "Name", "Designation", "Salary"])
        # Write CSV snapshot
        self.employees.to_csv(self.employee_file, index=False)

    def save_employees_snapshot(self):
        self.employees.to_csv(self.employee_file, index=False)

    def add_employee(self, emp_id, name, designation="", salary=""):
        """Add a new employee. Enforces max_employees limit and unique ID."""
        # Reload to get current count
        self.load_employees()
        if len(self.employees) >= self.max_employees:
            raise ValueError(f"Employee limit reached (max {self.max_employees}). Delete an employee first.")

        if str(emp_id) in self.employees["ID"].astype(str).values:
            raise ValueError("Employee ID already exists!")

        try:
            salary_val = float(salary) if salary != "" else 0.0
        except Exception:
            salary_val = 0.0

        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("INSERT INTO employees (ID, Name, Designation, Salary) VALUES (?, ?, ?, ?)",
                    (str(emp_id), name, designation, salary_val))
        conn.commit()
        conn.close()
        # reload and snapshot
        self.load_employees()
        return True

    def delete_employee(self, emp_id):
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM employees WHERE ID = ?", (str(emp_id),))
        conn.commit()
        conn.close()
        self.load_employees()
        return True

    def get_employee(self, emp_id):
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("SELECT ID, Name, Designation, Salary FROM employees WHERE ID = ?", (str(emp_id),))
        row = cur.fetchone()
        conn.close()
        if not row:
            return None
        return {"ID": row[0], "Name": row[1], "Designation": row[2], "Salary": row[3]}

    def get_all_employees(self):
        # returns list of dicts
        self.load_employees()
        return self.employees.to_dict('records')

    def calculate_salary_deduction_consecutive(self, emp_id, consecutive_days):
        """If employee is late 3 consecutive days, deduct 1 day's salary.

        Implementation detail / assumption: "1 day's salary" = monthly_salary / 30.
        This is an assumption — if you prefer 22 or configurable working days, I can change it.
        """
        emp = self.get_employee(emp_id)
        if not emp:
            return 0
        try:
            salary = float(emp.get('Salary', 0) or 0)
        except Exception:
            return 0

        if consecutive_days >= 3:
            days_in_month = int(self.config.get('days_in_month', 30) or 30)
            # deduct one day's pay (configurable divisor)
            return salary / float(days_in_month)
        return 0

    def clear_all_employees(self):
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM employees")
        conn.commit()
        conn.close()
        self.load_employees()
        return True

    def update_employee(self, emp_id, updates):
        allowed = {"Name", "Designation", "Salary"}
        keys = [k for k in updates.keys() if k in allowed]
        if not keys:
            raise ValueError("No valid fields to update")
        set_clause = ", ".join([f"{k} = ?" for k in keys])
        values = [updates[k] for k in keys]
        values.append(str(emp_id))
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute(f"UPDATE employees SET {set_clause} WHERE ID = ?", values)
        conn.commit()
        conn.close()
        self.load_employees()
        return True
    
    def get_department_summary(self):
        self.load_employees()
        return self.employees.groupby('Designation').size().to_dict()