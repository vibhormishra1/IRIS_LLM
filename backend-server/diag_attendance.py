import sqlite3

def diag():
    conn = sqlite3.connect("attendance.db")
    conn.row_factory = sqlite3.Row
    print("--- ATTENDANCE LOGS ---")
    logs = conn.execute("SELECT * FROM attendance_logs").fetchall()
    for l in logs:
        print(f"ID: {l['id']}, ClassID: {l['class_id']}, StudentID: {l['student_id']}, Status: {l['status']}")
    
    print("\n--- CLASSES ---")
    classes = conn.execute("SELECT id, name FROM classes").fetchall()
    for c in classes:
        print(f"ID: {c['id']}, Name: {c['name']}")
    conn.close()

if __name__ == "__main__":
    diag()
