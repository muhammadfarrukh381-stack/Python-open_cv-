from modules.attendance_manager import AttendanceManager

if __name__ == '__main__':
    am = AttendanceManager()
    summary = am.import_all_csvs()
    print('Imported rows per file:')
    for f, c in summary['files'].items():
        print(f"  {f}: {c}")
    print(f"Total rows imported: {summary['total_rows']}")
