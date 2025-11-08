# TODO List for Facial Attendance System Enhancements

## 1. Separate Employee Registration and Attendance Databases
- [ ] Create employee_records.csv for static employee data (ID, Name, Designation, Salary)
- [ ] Modify app.py to load employees from employee_records.csv
- [ ] Create attendance/YYYY-MM-DD.csv for daily attendance records (ID, Name, Designation, Clock In, Clock Out, Late_Count)

## 2. Update Attendance Logic
- [ ] Modify generate_frames() to save to daily CSV instead of single attendance.csv
- [ ] Add Late_Count column: increment if clock in > 9:20
- [ ] Ensure attendance directory exists

## 3. Update Pie Chart
- [ ] Change chart to show Present/Absent instead of On-Time/Late
- [ ] Present: employees with Clock In filled, Absent: without

## 4. Add Query System for Salary Deductions
- [ ] Add new route /query_deductions to calculate deductions for employees with Late_Count >=3 in last 10 days
- [ ] Deduct 5% of salary per late day (assuming percentage, adjust if needed)
- [ ] Display results in UI

## 5. Testing and Verification
- [ ] Test employee addition and facial registration
- [ ] Test attendance marking and daily CSV saving
- [ ] Test chart updates
- [ ] Test deduction queries
