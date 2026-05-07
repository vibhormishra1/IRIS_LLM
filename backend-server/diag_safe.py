import sqlite3

def diag():
    conn = sqlite3.connect("attendance.db")
    conn.row_factory = sqlite3.Row
    print("--- ATTENDANCE LOGS ---")
    logs = conn.execute("SELECT * FROM attendance_logs").fetchall()
    for l in logs:
        # Use repr to avoid unicode errors in terminal
        print(f"ID: {l['id']}, ClassID: {l['class_id']}, StudentID: {repr(l['student_id'])}, Status: {repr(l['status'])}")
    conn.close()

if __name__ == "__main__":
    diag()
