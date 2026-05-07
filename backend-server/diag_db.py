import sqlite3
import os

DB_PATH = "e:\\ATTENDANCESYSTEM\\backend-server\\attendance.db"

def diag():
    if not os.path.exists(DB_PATH):
        print(f"Error: DB not found at {DB_PATH}")
        return
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    print("--- STUDENTS ---")
    students = conn.execute("SELECT * FROM students").fetchall()
    for s in students:
        print(dict(s))
        
    print("\n--- CLASSES ---")
    classes = conn.execute("SELECT * FROM classes").fetchall()
    for c in classes:
        print(dict(c))
        
    print("\n--- ATTENDANCE LOGS ---")
    logs = conn.execute("SELECT * FROM attendance_logs LIMIT 10").fetchall()
    for l in logs:
        print(dict(l))
        
    conn.close()

if __name__ == "__main__":
    diag()
