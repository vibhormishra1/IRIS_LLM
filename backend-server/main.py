import sqlite3
import os
import random
from datetime import datetime
from fastapi import FastAPI, Form, File, UploadFile
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from deepface import DeepFace
from contextlib import asynccontextmanager
import cv2
import numpy as np
import easyocr
import uuid
import hashlib
import json
from PIL import Image, ImageChops, ImageEnhance

# --- CONFIGURATION ---
DB_PATH = "attendance.db"
REGISTERED_DIR = "registered_faces"

# --- 1. DATABASE MANAGEMENT (OPTIMIZED) ---
def get_db():
    """Returns a thread-safe connection with dictionary cursor."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=60)
    conn.row_factory = sqlite3.Row
    # High-concurrency settings for live polling & AI processing
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn



def init_db():
    conn = get_db()
    # Enable WAL mode for high concurrency
    conn.execute("PRAGMA journal_mode=WAL")
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS teachers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT UNIQUE,
            password TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id TEXT PRIMARY KEY,
            name TEXT,
            photo_url TEXT,
            branch TEXT,
            semester TEXT,
            section TEXT
        )
    """)
    # Migration: Ensure student metadata columns exist
    try:
        columns = [column[1] for column in conn.execute("PRAGMA table_info(students)").fetchall()]
        if 'branch' not in columns: conn.execute("ALTER TABLE students ADD COLUMN branch TEXT")
        if 'semester' not in columns: conn.execute("ALTER TABLE students ADD COLUMN semester TEXT")
        if 'section' not in columns: conn.execute("ALTER TABLE students ADD COLUMN section TEXT")
    except: pass
    conn.execute("""
        CREATE TABLE IF NOT EXISTS classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id INTEGER,
            name TEXT,
            branch TEXT,
            semester TEXT,
            section TEXT,
            subject TEXT,
            start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(teacher_id) REFERENCES teachers(id)
        )
    """)
    # Migration: Ensure all metadata columns exist
    try:
        columns = [column[1] for column in conn.execute("PRAGMA table_info(classes)").fetchall()]
        cols_to_add = ['branch', 'semester', 'section', 'subject']
        for col in cols_to_add:
            if col not in columns:
                print(f"INFO:     Migrating classes table: Adding {col} column")
                conn.execute(f"ALTER TABLE classes ADD COLUMN {col} TEXT")
    except Exception as e:
        print(f"WARNING:  Classes migration error: {str(e)}")
    # Migration: Ensure teacher_id is INTEGER
    try:
        conn.execute("ALTER TABLE classes ADD COLUMN teacher_id INTEGER")
    except:
        pass
    conn.execute("""
        CREATE TABLE IF NOT EXISTS attendance_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            class_id INTEGER,
            student_id TEXT,
            status TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(class_id) REFERENCES classes(id),
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)
    # Robust Session Table Management: Drop and recreate if schema is old (safer for session data)
    try:
        columns = [column[1] for column in conn.execute("PRAGMA table_info(active_sessions)").fetchall()]
        if 'is_active' not in columns or 'id' not in columns:
            print("INFO:     Migrating active_sessions to Single Box schema...")
            conn.execute("DROP TABLE IF EXISTS active_sessions")
    except:
        pass

    conn.execute("""
        CREATE TABLE IF NOT EXISTS active_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            secret_code TEXT,
            class_id INTEGER,
            is_active INTEGER DEFAULT 1,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS student_certificates (
            id TEXT PRIMARY KEY,
            student_id TEXT,
            file_path TEXT,
            title TEXT,
            issuer TEXT,
            status TEXT, -- 'Verified', 'Flagged', 'Rejected'
            confidence_score FLOAT,
            qr_data TEXT,
            verification_report TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)
    
    # Performance Indices
    conn.execute("CREATE INDEX IF NOT EXISTS idx_student_id ON students(id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_student ON attendance_logs(student_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_class ON attendance_logs(class_id)")
    
    conn.commit()
    conn.close()
    print("INFO:     Enterprise Database Ready (WAL Mode)")

# --- 2. LIFECYCLE ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(REGISTERED_DIR, exist_ok=True)
    init_db()
    yield

app = FastAPI(lifespan=lifespan, title="IRIS AI Attendance")

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    print(f"CRITICAL_SYSTEM_ERROR: {str(exc)}")
    return JSONResponse(status_code=500, content={"status": "error", "message": "Internal System Error", "detail": str(exc)})

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 3. SYSTEM ROUTES ---
@app.get("/")
async def root():
    return {
        "status": "online", 
        "system": "IRIS AI Pro", 
        "version": "2.0.0",
        "server_time": datetime.now().isoformat()
    }

# --- 4. TEACHER OPERATIONS ---
@app.post("/register_teacher")
async def register_teacher(name: str = Form(...), email: str = Form(...), password: str = Form(...)):
    # SECURITY: Using @faculty.com for a professional feel
    if not email.endswith("@faculty.com"):
        return {"status": "error", "message": "Access Denied: Use your @faculty.com email."}
        
    conn = get_db()
    try:
        conn.execute("INSERT INTO teachers (name, email, password) VALUES (?, ?, ?)", (name, email, password))
        conn.commit()
        return {"status": "success"}
    except sqlite3.IntegrityError:
        return {"status": "error", "message": "Email already in use"}
    finally: conn.close()

@app.post("/teacher_login")
async def teacher_login(email: str = Form(...), password: str = Form(...)):
    conn = get_db()
    user = conn.execute("SELECT id, name FROM teachers WHERE email = ? AND password = ?", (email, password)).fetchone()
    conn.close()
    if user: return {"status": "success", "teacher_id": str(user['id']), "name": user['name']}
    return {"status": "error", "message": "Invalid email or password"}

@app.post("/start_class")
async def start_class(
    teacher_id: str = Form(...), 
    class_name: str = Form("Untitled Session"),
    branch: str = Form(None),
    semester: str = Form(None),
    section: str = Form(None),
    subject: str = Form(None)
):
    try:
        conn = get_db()
        cursor = conn.cursor()
        # Ensure tables exist
        cursor.execute("""
            INSERT INTO classes (teacher_id, name, branch, semester, section, subject) 
            VALUES (?, ?, ?, ?, ?, ?)
        """, (teacher_id, class_name, branch, semester, section, subject))
        class_id = cursor.lastrowid
        
        # SINGLE BOX: Deactivate any old sessions and start exactly one new row
        cursor.execute("UPDATE active_sessions SET is_active = 0, secret_code = NULL")
        code = f"CLASS_VERIFY_{random.randint(1000, 9999)}"
        cursor.execute("INSERT INTO active_sessions (secret_code, class_id, is_active) VALUES (?, ?, 1)", (code, class_id))
        
        conn.commit()
        conn.close()
        return {"status": "success", "class_id": str(class_id), "code": code}
    except Exception as e:
        print(f"ERROR: [start_class] {str(e)}")
        return {"status": "error", "message": f"System Error: {str(e)}"}

@app.get("/get_teacher_classes")
async def get_teacher_classes(teacher_id: str):
    conn = get_db()
    # Explicitly cast teacher_id to int to ensure matching
    # Increase limit to 10 and keep the metadata-first sorting
    rows = conn.execute("""
        SELECT c.id, c.name, c.branch, c.semester, c.section, c.subject, c.start_time,
               COUNT(l.id) as student_count
        FROM classes c
        LEFT JOIN attendance_logs l ON c.id = l.class_id AND l.status = 'Present'
        WHERE CAST(c.teacher_id AS TEXT) = ?
        GROUP BY c.id
        ORDER BY (CASE WHEN c.subject IS NOT NULL THEN 1 ELSE 0 END) DESC, c.start_time DESC
        LIMIT 10
    """, (teacher_id,)).fetchall()
    conn.close()
    return {"classes": [dict(r) for r in rows]}

# --- 5. STUDENT OPERATIONS ---
@app.get("/check_id")
async def check_id(student_id: str):
    conn = get_db()
    student = conn.execute("SELECT name FROM students WHERE id = ?", (student_id,)).fetchone()
    conn.close()
    return {"exists": True, "name": student['name']} if student else {"exists": False}

@app.post("/register_student")
async def register_student(
    student_id: str = Form(...), 
    name: str = Form(...), 
    photo: UploadFile = File(...),
    branch: str = Form(None),
    semester: str = Form(None),
    section: str = Form(None)
):
    # SECURITY: Using 0113- prefix
    if not student_id.startswith("0113-"):
        return {"status": "error", "message": "Invalid ID: Must start with 0113-"}
        
    path = os.path.join(REGISTERED_DIR, f"{student_id}.jpg")
    with open(path, "wb") as f: f.write(await photo.read())
    conn = get_db()
    conn.execute("""
        INSERT OR REPLACE INTO students (id, name, photo_url, branch, semester, section) 
        VALUES (?, ?, ?, ?, ?, ?)
    """, (student_id, name, path, branch, semester, section))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.get("/get_student_analytics")
async def get_student_analytics(student_id: str):
    print(f"DEBUG: Fetching analytics for student_id: {student_id}")
    conn = get_db()
    try:
        # 1. Get Student Info
        student = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        if not student: 
            print(f"DEBUG: Student {student_id} not found in database")
            return {"status": "error", "message": "Student not found"}
        
        print(f"DEBUG: Student found: {dict(student)}")
        
        # 2. Get Total Available Classes (Simplified for testing: include all classes)
        available = conn.execute("""
            SELECT id, name, subject, start_time 
            FROM classes 
            ORDER BY start_time DESC LIMIT 100
        """).fetchall()
        
        # 3. Get Attended Classes
        attended_rows = conn.execute("""
            SELECT class_id FROM attendance_logs 
            WHERE student_id = ? AND status LIKE 'Present%'
        """, (student_id,)).fetchall()
        attended_ids = {r['class_id'] for r in attended_rows}
        
        # 4. Compile detailed history
        history = []
        for cls in available:
            history.append({
                "id": cls['id'],
                "name": cls['name'],
                "subject": cls['subject'],
                "date": cls['start_time'],
                "status": "Present" if cls['id'] in attended_ids else "Absent"
            })
            
        total_available = len(available)
        total_attended = len(attended_ids)
        percentage = (total_attended / total_available * 100) if total_available > 0 else 0
        percentage = min(100, percentage)
        
        return {
            "status": "success",
            "profile": {
                "name": student['name'],
                "branch": student['branch'],
                "semester": student['semester'],
                "section": student['section']
            },
            "stats": {
                "total_classes": total_available,
                "attended": total_attended,
                "percentage": round(percentage, 1)
            },
            "history": history
        }
    finally:
        conn.close()

@app.get("/get_student_attendance")
async def get_student_attendance(student_id: str):
    conn = get_db()
    query = """
        SELECT a.status, a.timestamp, c.name as class_name 
        FROM attendance_logs a 
        JOIN classes c ON a.class_id = c.id 
        WHERE a.student_id = ? 
        ORDER BY a.timestamp DESC
    """
    logs = conn.execute(query, (student_id,)).fetchall()
    conn.close()
    return {"logs": [dict(l) for l in logs]}

# --- 6. ADVANCED CERTIFICATE VERIFICATION ---
def perform_ela(image_path, scale=10):
    """Performs Error Level Analysis to detect tampered regions."""
    temp_path = "temp_ela.jpg"
    try:
        original = Image.open(image_path).convert('RGB')
        original.save(temp_path, 'JPEG', quality=90)
        temporary = Image.open(temp_path)
        
        diff = ImageChops.difference(original, temporary)
        d = diff.getextrema()
        max_diff = max([ex[1] for ex in d])
        if max_diff == 0: max_diff = 1
        scale = 255.0 / max_diff
        
        diff = ImageEnhance.Brightness(diff).enhance(scale)
        # Convert to grayscale to find bright spots (anomalies)
        diff_arr = np.array(diff.convert('L'))
        anomaly_score = np.mean(diff_arr) / 255.0
        
        if os.path.exists(temp_path): os.remove(temp_path)
        return anomaly_score
    except Exception:
        return 0.0

@app.post("/upload_certificate")
async def upload_certificate(student_id: str = Form(...), title: str = Form(...), file: UploadFile = File(...)):
    # 1. Save File
    ext = file.filename.split('.')[-1]
    cert_id = str(uuid.uuid4())
    file_path = os.path.join("certificates", f"{cert_id}.{ext}")
    os.makedirs("certificates", exist_ok=True)
    
    with open(file_path, "wb") as f: f.write(await file.read())
    
    # 2. Start Verification Pipeline
    report = {"qr": "Not Found", "ocr": "Pending", "ela": "Pending"}
    confidence = 1.0
    status = "Verified"
    
    # A. QR Detection
    img = cv2.imread(file_path)
    val = ""
    if img is not None:
        detector = cv2.QRCodeDetector()
        val, points, _ = detector.detectAndDecode(img)
        if val:
            report["qr"] = f"Valid Source: {val[:30]}..."
        else:
            confidence -= 0.2
            report["qr"] = "No QR Code found - Manual check recommended"
    
    # B. OCR Matching
    try:
        reader = easyocr.Reader(['en'])
        results = reader.readtext(file_path, detail=0)
        extracted_text = " ".join(results).lower()
        
        conn = get_db()
        student = conn.execute("SELECT name FROM students WHERE id = ?", (student_id,)).fetchone()
        if student:
            if student['name'].lower() in extracted_text:
                report["ocr"] = f"Match Found: {student['name']}"
            else:
                confidence -= 0.5
                status = "Flagged"
                report["ocr"] = "Name Mismatch detected"
    except Exception as e:
        report["ocr"] = f"OCR Error: {str(e)}"
    
    # C. ELA (Tamper Detection)
    anomaly_score = perform_ela(file_path)
    report["ela"] = f"Anomalies: {round(anomaly_score * 100, 2)}%"
    if anomaly_score > 0.05: # Threshold for tampering
        confidence -= 0.3
        status = "Flagged"
    
    # 3. Store in DB
    conn = get_db()
    conn.execute("""
        INSERT INTO student_certificates (id, student_id, file_path, title, status, confidence_score, qr_data, verification_report)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (cert_id, student_id, file_path, title, status, max(0, confidence), val, json.dumps(report)))
    conn.commit()
    conn.close()
    
    return {"status": "success", "cert_id": cert_id, "verification": status, "report": report}

@app.get("/get_certificates")
async def get_certificates(student_id: str):
    conn = get_db()
    try:
        rows = conn.execute("SELECT * FROM student_certificates WHERE student_id = ? ORDER BY timestamp DESC", (student_id,)).fetchall()
        return {"certificates": [dict(r) for r in rows]}
    finally:
        conn.close()

# --- 7. LIVE SESSION OPERATIONS ---
@app.get("/generate_code")
async def generate_code():
    conn = get_db()
    try:
        cursor = conn.cursor()
        # SINGLE BOX: Find the ONE active session row
        session = cursor.execute("SELECT id, class_id FROM active_sessions WHERE is_active = 1 LIMIT 1").fetchone()
        if not session: return {"error": "No active class"}
        
        new_code = f"CLASS_VERIFY_{random.randint(1000, 9999)}"
        # Update the SAME row instead of inserting new ones
        cursor.execute("UPDATE active_sessions SET secret_code = ?, last_updated = CURRENT_TIMESTAMP WHERE id = ?", (new_code, session['id']))
        
        conn.commit()
        return {"code": new_code}
    finally:
        conn.close()

@app.post("/end_class")
async def end_class():
    conn = get_db()
    try:
        cursor = conn.cursor()
        # Kill the code and deactivate the session
        cursor.execute("UPDATE active_sessions SET is_active = 0, secret_code = NULL WHERE is_active = 1")
        conn.commit()
        return {"status": "success", "message": "Class ended successfully"}
    finally:
        conn.close()

@app.get("/validate_code")
async def validate_code(code: str):
    conn = get_db()
    # Ensure session is actually active
    session = conn.execute("SELECT class_id FROM active_sessions WHERE secret_code = ? AND is_active = 1", (code,)).fetchone()
    conn.close()
    if session:
        return {"status": "success", "class_id": session['class_id']}
    return {"status": "error"}

@app.get("/get_attendance")
async def get_attendance():
    conn = get_db()
    session = conn.execute("SELECT class_id FROM active_sessions WHERE is_active = 1 LIMIT 1").fetchone()
    if not session: return {"logs": []}
    
    logs = conn.execute("""
        SELECT student_id, status, timestamp FROM attendance_logs 
        WHERE class_id = ? ORDER BY timestamp DESC LIMIT 100
    """, (session['class_id'],)).fetchall()
    conn.close()
    return {"logs": [dict(l) for l in logs]}

@app.post("/verify")
async def verify(student_id: str = Form(...), secret_code: str = Form(...), photo: UploadFile = File(...), class_id: str = Form(None)):
    print(f"DEBUG: Starting Anti-Cheat Pipeline for ID: {student_id}, class_id: {class_id}")
    conn = get_db()
    temp_path = f"verify_{student_id}.jpg"
    try:
        # 0. Check for Active Session
        session = conn.execute("SELECT class_id FROM active_sessions WHERE (secret_code = ? OR class_id = ?) AND is_active = 1", (secret_code, class_id)).fetchone()
        if not session:
            return {"status": "error", "message": "Invalid/Expired QR Code"}
        
        resolved_class_id = session['class_id']

        # 1. ANTI-CHEAT: Check if student is already marked present for this class
        existing = conn.execute("SELECT id FROM attendance_logs WHERE student_id = ? AND class_id = ? AND status LIKE 'Present%'", (student_id, resolved_class_id)).fetchone()
        if existing:
            return {"status": "success", "message": "Already marked present! ✅"}
        
        student = conn.execute("SELECT photo_url FROM students WHERE id = ?", (student_id,)).fetchone()
        if not student:
            return {"status": "error", "message": "Student face data not found. Please re-register."}
        
        # Verify reference photo exists on disk
        if not os.path.exists(student['photo_url']):
            return {"status": "error", "message": "Reference photo missing from server. Please re-register."}
        
        with open(temp_path, "wb") as f:
            f.write(await photo.read())
        
        import time
        t0 = time.time()
        
        # 1. Anti-Spoofing Check (Fast - opencv backend)
        print("DEBUG: Performing Liveness Detection...")
        try:
            faces = DeepFace.extract_faces(
                img_path=temp_path,
                detector_backend="opencv",
                anti_spoofing=True,
                enforce_detection=False
            )
            
            if faces and not faces[0].get("is_real", True):
                antispoof_score = faces[0].get("antispoof_score", 0)
                print(f"SECURITY_ALERT: Spoofing detected for ID {student_id} (score: {antispoof_score}) in {time.time()-t0:.1f}s")
                conn.execute("INSERT INTO attendance_logs (student_id, class_id, status) VALUES (?, ?, ?)",
                             (student_id, resolved_class_id, "Rejected - Spoofing Detected ❌"))
                conn.commit()
                return {"status": "error", "message": "Rejected: Fake/Screen Photo Detected"}
        except Exception as spoof_err:
            print(f"WARNING: Anti-spoofing skipped ({str(spoof_err)})")

        # 2. Identity Verification (Fast - opencv backend)
        print("DEBUG: Performing Identity Match...")
        res = DeepFace.verify(
            img1_path=temp_path,
            img2_path=student['photo_url'],
            model_name="VGG-Face",
            detector_backend="opencv",
            enforce_detection=False
        )
        
        distance = res.get("distance", 1.0)
        is_match = distance < 0.4
        print(f"DEBUG: Face distance = {distance:.4f}, match = {is_match}, total time = {time.time()-t0:.1f}s")
        status = "Present - Verified ✅" if is_match else "Rejected - Face Mismatch ❌"
        
        conn.execute("INSERT INTO attendance_logs (student_id, class_id, status) VALUES (?, ?, ?)", 
                     (student_id, resolved_class_id, status))
        conn.commit()
        return {"status": "success" if is_match else "error", "message": status}
    except Exception as e:
        print(f"ERROR: [verify] {type(e).__name__}: {str(e)}")
        return {"status": "error", "message": f"AI Pipeline Error: {str(e)}"}
    finally:
        conn.close()
        # Production cleanup: Delete temporary verification photo
        if os.path.exists(temp_path):
            try: os.remove(temp_path)
            except: pass