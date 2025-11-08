import os
import sqlite3
import pandas as pd
from datetime import datetime, timedelta


DB_FILE = "attendance.db"

class AttendanceManager:
    def __init__(self, attendance_dir="attendance"):
        self.attendance_dir = attendance_dir
        os.makedirs(attendance_dir, exist_ok=True)
        # Ensure DB exists and table created
        self.db_file = DB_FILE
        self._ensure_db()

    def _get_conn(self):
        return sqlite3.connect(self.db_file)

    def _ensure_db(self):
        conn = self._get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS attendance (
                Date TEXT,
                ID TEXT,
                Name TEXT,
                Designation TEXT,
                ClockIn TEXT,
                ClockOut TEXT,
                Late_Count INTEGER,
                PRIMARY KEY (Date, ID)
            )
            """
        )
        conn.commit()
        conn.close()

    def get_daily_attendance_file(self, date=None):
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        return os.path.join(self.attendance_dir, f"{date}.csv")

    def load_daily_attendance(self, date=None):
        # Prefer DB-backed attendance; fallback to CSV
        date_str = date if date is not None else datetime.now().strftime("%Y-%m-%d")
        conn = self._get_conn()
        try:
            df = pd.read_sql_query(
                "SELECT ID as ID, Name as Name, Designation as Designation, ClockIn as `Clock In`, ClockOut as `Clock Out`, Late_Count as Late_Count, Date as Date FROM attendance WHERE Date = ?",
                conn, params=(date_str,)
            )
            if df.empty:
                # fallback to CSV if present
                file_path = self.get_daily_attendance_file(date)
                if os.path.exists(file_path):
                    df = pd.read_csv(file_path)
                else:
                    df = pd.DataFrame(columns=["ID", "Name", "Designation", "Clock In", "Clock Out", "Late_Count", "Date"])
        finally:
            conn.close()
        df = df.reindex(columns=["ID", "Name", "Designation", "Clock In", "Clock Out", "Late_Count", "Date"])
        df["Late_Count"] = df["Late_Count"].fillna(0).astype(int)
        return df

    def mark_attendance(self, emp_id, name, designation, action="in"):
        date_today = datetime.now().strftime("%Y-%m-%d")
        time_now = datetime.now().strftime("%H:%M:%S")
        daily_attendance = self.load_daily_attendance(date_today)

        # Check if employee already has an entry for today
        row_idx = daily_attendance.index[daily_attendance["ID"].astype(str) == str(emp_id)]
        
        if row_idx.empty:
            # Add new entry for Clock In
            new_row = {
                "ID": emp_id,
                "Name": name,
                "Designation": designation,
                "Clock In": time_now if action == "in" else "",
                "Clock Out": time_now if action == "out" else "",
                "Late_Count": self._check_late_arrival(time_now) if action == "in" else 0,
                "Date": date_today
            }
            daily_attendance = pd.concat([daily_attendance, pd.DataFrame([new_row])], ignore_index=True)
        else:
            idx = row_idx[0]
            if action == "in" and pd.isna(daily_attendance.loc[idx, "Clock In"]):
                daily_attendance.loc[idx, "Clock In"] = time_now
                daily_attendance.loc[idx, "Late_Count"] = self._check_late_arrival(time_now)
            elif action == "out":
                daily_attendance.loc[idx, "Clock Out"] = time_now

        daily_attendance.to_csv(self.get_daily_attendance_file(date_today), index=False)
        # Also upsert into DB
        conn = self._get_conn()
        cur = conn.cursor()
        for _, row in daily_attendance.iterrows():
            cur.execute(
                "INSERT OR REPLACE INTO attendance (Date, ID, Name, Designation, ClockIn, ClockOut, Late_Count) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (row['Date'], str(row['ID']), row['Name'], row['Designation'], row['Clock In'] if 'Clock In' in row else row.get('ClockIn', ''), row['Clock Out'] if 'Clock Out' in row else row.get('ClockOut', ''), int(row['Late_Count']))
            )
        conn.commit()
        conn.close()
        return daily_attendance

    def _check_late_arrival(self, time_str):
        """Check if the time is outside 1:00 PM to 9:00 PM range"""
        clock_in_time = datetime.strptime(time_str, "%H:%M:%S")
        # Late if before 1 PM (13:00) or after 9 PM (21:00)
        return 1 if (clock_in_time.hour < 13 or clock_in_time.hour >= 21) else 0

    def get_attendance_history(self, days=10, emp_id=None):
        """Get attendance history for specified days for all or specific employee"""
        # Use DB to fetch history which is faster and centralised
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days-1)
        start_str = start_date.strftime("%Y-%m-%d")
        end_str = end_date.strftime("%Y-%m-%d")
        conn = self._get_conn()
        try:
            if emp_id:
                df = pd.read_sql_query(
                    "SELECT Date as Date, ID as ID, Name as Name, Designation as Designation, ClockIn as `Clock In`, ClockOut as `Clock Out`, Late_Count as Late_Count FROM attendance WHERE Date BETWEEN ? AND ? AND ID = ? ORDER BY Date ASC",
                    conn, params=(start_str, end_str, str(emp_id))
                )
            else:
                df = pd.read_sql_query(
                    "SELECT Date as Date, ID as ID, Name as Name, Designation as Designation, ClockIn as `Clock In`, ClockOut as `Clock Out`, Late_Count as Late_Count FROM attendance WHERE Date BETWEEN ? AND ? ORDER BY Date ASC",
                    conn, params=(start_str, end_str)
                )
        finally:
            conn.close()
        if df.empty:
            return pd.DataFrame(columns=["ID", "Name", "Designation", "Clock In", "Clock Out", "Late_Count", "Date"])
        df = df.reindex(columns=["ID", "Name", "Designation", "Clock In", "Clock Out", "Late_Count", "Date"])
        df["Late_Count"] = df["Late_Count"].fillna(0).astype(int)
        return df

    def calculate_late_days(self, emp_id, days=10):
        """Calculate number of late days in the specified period"""
        attendance_history = self.get_attendance_history(days=days, emp_id=emp_id)
        return attendance_history['Late_Count'].sum()

    def calculate_consecutive_lates(self, emp_id, window=3):
        """Calculate how many consecutive recent days (up to `window`) the employee was late.

        Returns an integer count of consecutive days ending today where Late_Count > 0.
        """
        consecutive = 0
        # Check days backwards from today
        current_date = datetime.now()
        checked = 0
        while checked < window:
            date_str = current_date.strftime("%Y-%m-%d")
            daily_df = self.load_daily_attendance(date_str)
            emp_att = daily_df[daily_df['ID'].astype(str) == str(emp_id)]
            if not emp_att.empty and int(emp_att.iloc[0].get('Late_Count', 0)) > 0:
                consecutive += 1
            else:
                break
            checked += 1
            current_date = current_date - timedelta(days=1)
        return consecutive

    def get_attendance_summary(self, date=None):
        """Get attendance summary for a specific date"""
        daily_attendance = self.load_daily_attendance(date)
        total_employees = len(daily_attendance)
        present = len(daily_attendance[daily_attendance["Clock In"].notna() & (daily_attendance["Clock In"] != "")])
        late = len(daily_attendance[daily_attendance["Late_Count"] > 0])
        
        return {
            "total": total_employees,
            "present": present,
            "absent": total_employees - present,
            "late": late
        }

    def export_attendance_report(self, start_date=None, end_date=None, emp_id=None, designation=None):
        """Export attendance report with optional filters"""
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=9)).strftime("%Y-%m-%d")
        if end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")

        # Use DB to export report
        conn = self._get_conn()
        try:
            if emp_id and designation:
                df = pd.read_sql_query(
                    "SELECT Date, ID, Name, Designation, ClockIn as `Clock In`, ClockOut as `Clock Out`, Late_Count FROM attendance WHERE Date BETWEEN ? AND ? AND ID = ? AND Designation LIKE ? ORDER BY Date ASC",
                    conn, params=(start_date, end_date, str(emp_id), f"%{designation}%")
                )
            elif emp_id:
                df = pd.read_sql_query(
                    "SELECT Date, ID, Name, Designation, ClockIn as `Clock In`, ClockOut as `Clock Out`, Late_Count FROM attendance WHERE Date BETWEEN ? AND ? AND ID = ? ORDER BY Date ASC",
                    conn, params=(start_date, end_date, str(emp_id))
                )
            elif designation:
                df = pd.read_sql_query(
                    "SELECT Date, ID, Name, Designation, ClockIn as `Clock In`, ClockOut as `Clock Out`, Late_Count FROM attendance WHERE Date BETWEEN ? AND ? AND Designation LIKE ? ORDER BY Date ASC",
                    conn, params=(start_date, end_date, f"%{designation}%")
                )
            else:
                df = pd.read_sql_query(
                    "SELECT Date, ID, Name, Designation, ClockIn as `Clock In`, ClockOut as `Clock Out`, Late_Count FROM attendance WHERE Date BETWEEN ? AND ? ORDER BY Date ASC",
                    conn, params=(start_date, end_date)
                )
        finally:
            conn.close()

        if df.empty:
            return pd.DataFrame()
        df = df.reindex(columns=["Date", "ID", "Name", "Designation", "Clock In", "Clock Out", "Late_Count"])
        return df

    def import_csv_file(self, csv_path):
        """Import a single attendance CSV file into the attendance DB table. Returns number of rows imported."""
        if not os.path.exists(csv_path):
            return 0
        try:
            df = pd.read_csv(csv_path)
        except Exception:
            return 0

        # Normalize column names
        col_map = {}
        for c in df.columns:
            lc = c.strip().lower()
            if lc in ('date',):
                col_map[c] = 'Date'
            elif lc in ('id', 'emp id'):
                col_map[c] = 'ID'
            elif 'name' in lc:
                col_map[c] = 'Name'
            elif 'design' in lc:
                col_map[c] = 'Designation'
            elif 'clock in' in lc or lc == 'clock_in' or lc == 'clockin':
                col_map[c] = 'Clock In'
            elif 'clock out' in lc or lc == 'clock_out' or lc == 'clockout':
                col_map[c] = 'Clock Out'
            elif 'late' in lc:
                col_map[c] = 'Late_Count'

        df = df.rename(columns=col_map)
        # Ensure required columns exist
        for req in ("Date", "ID", "Name"):
            if req not in df.columns:
                return 0

        conn = self._get_conn()
        cur = conn.cursor()
        inserted = 0
        for _, row in df.iterrows():
            date = str(row.get('Date'))
            emp_id = str(row.get('ID'))
            name = row.get('Name')
            designation = row.get('Designation', '')
            clock_in = row.get('Clock In', '') if 'Clock In' in row else row.get('ClockIn', '') if 'ClockIn' in row else ''
            clock_out = row.get('Clock Out', '') if 'Clock Out' in row else row.get('ClockOut', '') if 'ClockOut' in row else ''
            try:
                late = int(row.get('Late_Count', 0))
            except Exception:
                late = 0

            cur.execute(
                "INSERT OR REPLACE INTO attendance (Date, ID, Name, Designation, ClockIn, ClockOut, Late_Count) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (date, emp_id, name, designation, clock_in, clock_out, late)
            )
            inserted += 1

        conn.commit()
        conn.close()
        return inserted

    def import_all_csvs(self):
        """Import all CSV files from the attendance directory into the DB. Returns a dict summary."""
        summary = { 'files': {}, 'total_rows': 0 }
        for fname in os.listdir(self.attendance_dir):
            if not fname.lower().endswith('.csv'):
                continue
            # skip generic 'attendance.csv' which may be a running file, but still safe to import
            fpath = os.path.join(self.attendance_dir, fname)
            count = self.import_csv_file(fpath)
            summary['files'][fname] = count
            summary['total_rows'] += count
        return summary
