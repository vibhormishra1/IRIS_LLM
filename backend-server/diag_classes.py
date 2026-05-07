import sqlite3

def diag():
    conn = sqlite3.connect("attendance.db")
    conn.row_factory = sqlite3.Row
    print("--- CLASSES ---")
    rows = conn.execute("SELECT * FROM classes").fetchall()
    for r in rows:
        print(dict(r))
    conn.close()

if __name__ == "__main__":
    diag()
