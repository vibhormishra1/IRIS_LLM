import sqlite3
import os
import time
import hmac
import base64
from collections import defaultdict, deque
from datetime import datetime
from fastapi import FastAPI, Form, File, UploadFile, WebSocket, WebSocketDisconnect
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
QR_TOKEN_TTL_SECONDS = 30
HYBRID_SCAN_WINDOW = 3
HYBRID_REQUIRED_SCANS = 2
JWT_SECRET = os.getenv("IRIS-LLM_QR_SECRET", "iris-local-demo-secret-change-me")
FALLBACK_MESSAGE = "AI verification incomplete. Please scan backup QR."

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


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("utf-8")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def encode_jwt(payload: dict) -> str:
    """Small HS256 JWT implementation to keep the offline demo dependency-free."""
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), default=str).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode()
    signature = hmac.new(JWT_SECRET.encode(), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def decode_jwt(token: str) -> dict:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        signing_input = f"{header_b64}.{payload_b64}".encode()
        expected = hmac.new(JWT_SECRET.encode(), signing_input, hashlib.sha256).digest()
        actual = _b64url_decode(signature_b64)
        if not hmac.compare_digest(expected, actual):
            raise ValueError("Invalid QR signature")
        payload = json.loads(_b64url_decode(payload_b64).decode())
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("QR token expired")
        return payload
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Malformed QR token") from exc


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AttendanceEngine:
    """Deterministic 2-of-3 passive AI confidence tracker."""

    def __init__(self, class_id: int):
        self.class_id = int(class_id)
        self.windows = defaultdict(lambda: deque(maxlen=HYBRID_SCAN_WINDOW))
        self.confidence_scores = {}
        self.started_at = datetime.now()

    def record_scan(self, detected_students: list[str], confidence_by_student: dict[str, float] | None = None):
        detected = {str(s).strip() for s in detected_students if str(s).strip()}
        known = set(self.windows.keys()) | detected
        confidence_by_student = confidence_by_student or {}
        for student_id in known:
            self.windows[student_id].append(student_id in detected)
            if student_id in confidence_by_student:
                self.confidence_scores[student_id] = max(
                    float(confidence_by_student[student_id]),
                    self.confidence_scores.get(student_id, 0.0),
                )

    def evaluate_student(self, student_id: str) -> dict:
        window = list(self.windows.get(student_id, []))
        detections = sum(1 for item in window if item)
        confidence = "HIGH" if detections >= HYBRID_REQUIRED_SCANS else "LOW"
        return {
            "student_id": student_id,
            "scan_window": window,
            "detections": detections,
            "confidence": confidence,
            "score": round(self.confidence_scores.get(student_id, detections / HYBRID_SCAN_WINDOW), 4),
            "ai_detected": detections > 0,
        }

    def high_confidence(self) -> list[str]:
        return [sid for sid in self.windows if self.evaluate_student(sid)["confidence"] == "HIGH"]

    def low_confidence(self, roster: list[str]) -> list[dict]:
        return [self.evaluate_student(sid) for sid in roster if self.evaluate_student(sid)["confidence"] == "LOW"]

    def state(self, roster: list[str] | None = None) -> dict:
        roster = roster or list(self.windows.keys())
        evaluated = [self.evaluate_student(sid) for sid in roster]
        return {
            "class_id": self.class_id,
            "rule": "2-of-3",
            "students": evaluated,
            "high_confidence_count": sum(1 for item in evaluated if item["confidence"] == "HIGH"),
            "low_confidence_count": sum(1 for item in evaluated if item["confidence"] == "LOW"),
        }


class WebSocketManager:
    def __init__(self):
        self.student_connections: dict[str, set[WebSocket]] = defaultdict(set)
        self.teacher_connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect_student(self, student_id: str, websocket: WebSocket):
        await websocket.accept()
        self.student_connections[student_id].add(websocket)

    async def connect_teacher(self, class_id: str, websocket: WebSocket):
        await websocket.accept()
        self.teacher_connections[str(class_id)].add(websocket)

    def disconnect(self, bucket: dict[str, set[WebSocket]], key: str, websocket: WebSocket):
        if key in bucket:
            bucket[key].discard(websocket)
            if not bucket[key]:
                del bucket[key]

    async def send_student(self, student_id: str, payload: dict):
        dead = []
        for websocket in list(self.student_connections.get(student_id, set())):
            try:
                await websocket.send_json(payload)
            except Exception:
                dead.append(websocket)
        for websocket in dead:
            self.disconnect(self.student_connections, student_id, websocket)

    async def broadcast_teacher(self, class_id: str, payload: dict):
        dead = []
        key = str(class_id)
        for websocket in list(self.teacher_connections.get(key, set())):
            try:
                await websocket.send_json(payload)
            except Exception:
                dead.append(websocket)
        for websocket in dead:
            self.disconnect(self.teacher_connections, key, websocket)


attendance_engines: dict[int, AttendanceEngine] = {}
ws_manager = WebSocketManager()


def get_engine(class_id: int) -> AttendanceEngine:
    class_key = int(class_id)
    if class_key not in attendance_engines:
        attendance_engines[class_key] = AttendanceEngine(class_key)
    return attendance_engines[class_key]


def class_roster(conn: sqlite3.Connection, class_id: int) -> list[str]:
    cls = conn.execute("SELECT branch, semester, section FROM classes WHERE id = ?", (class_id,)).fetchone()
    if not cls:
        return []
    rows = conn.execute("""
        SELECT id FROM students
        WHERE (branch = ? OR ? IS NULL)
          AND (semester = ? OR ? IS NULL)
          AND (section = ? OR ? IS NULL)
        ORDER BY id
    """, (cls["branch"], cls["branch"], cls["semester"], cls["semester"], cls["section"], cls["section"])).fetchall()
    return [row["id"] for row in rows]


def create_rotating_qr(conn: sqlite3.Connection, class_id: int) -> dict:
    session_id = str(uuid.uuid4())
    now = int(time.time())
    expires_at = now + QR_TOKEN_TTL_SECONDS
    payload = {
        "typ": "IRIS-LLM_QR",
        "sid": session_id,
        "class_id": int(class_id),
        "iat": now,
        "exp": expires_at,
        "nonce": str(uuid.uuid4()),
    }
    token = encode_jwt(payload)
    conn.execute(
        "INSERT INTO qr_sessions (session_id, class_id, token_hash, expires_at) VALUES (?, ?, ?, ?)",
        (session_id, int(class_id), hash_token(token), datetime.fromtimestamp(expires_at).strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.execute(
        "UPDATE active_sessions SET secret_code = ?, last_updated = CURRENT_TIMESTAMP WHERE class_id = ? AND is_active = 1",
        (token, int(class_id)),
    )
    conn.commit()
    return {"code": token, "session_id": session_id, "expires_at": expires_at, "ttl": QR_TOKEN_TTL_SECONDS}


def verify_qr_for_student(conn: sqlite3.Connection, token: str, student_id: str) -> dict:
    payload = decode_jwt(token)
    if payload.get("typ") != "IRIS-LLM_QR":
        raise ValueError("Invalid QR token type")

    class_id = int(payload["class_id"])
    session_id = payload["sid"]
    active = conn.execute(
        "SELECT class_id FROM active_sessions WHERE class_id = ? AND is_active = 1",
        (class_id,),
    ).fetchone()
    if not active:
        raise ValueError("Class session is not active")

    qr_session = conn.execute("""
        SELECT session_id FROM qr_sessions
        WHERE session_id = ? AND class_id = ? AND token_hash = ? AND expires_at > CURRENT_TIMESTAMP
    """, (session_id, class_id, hash_token(token))).fetchone()
    if not qr_session:
        raise ValueError("QR token expired or rotated")

    student = conn.execute("SELECT id, branch, semester, section FROM students WHERE id = ?", (student_id,)).fetchone()
    if not student:
        raise ValueError("Student is not enrolled")
    if student_id not in class_roster(conn, class_id):
        raise ValueError("Student is not enrolled in this class section")

    duplicate = conn.execute("""
        SELECT qs.scan_id
        FROM qr_scans qs
        JOIN qr_sessions s ON s.session_id = qs.session_id
        WHERE s.class_id = ? AND qs.student_id = ? AND qs.verified = 1 AND qs.consumed = 1
        LIMIT 1
    """, (class_id, student_id)).fetchone()
    if duplicate:
        raise ValueError("QR already consumed for this class")

    conn.execute("""
        INSERT INTO qr_scans (session_id, student_id, verified, consumed)
        VALUES (?, ?, 1, 1)
    """, (session_id, student_id))
    conn.commit()
    return {"class_id": class_id, "session_id": session_id, "student_id": student_id}


def finalize_reconciliation(conn: sqlite3.Connection, class_id: int) -> dict:
    roster = class_roster(conn, class_id)
    engine = get_engine(class_id)
    present = []
    absent = []
    conflicts = []

    for student_id in roster:
        ai_eval = engine.evaluate_student(student_id)
        qr_row = conn.execute("""
            SELECT COUNT(*) AS total
            FROM qr_scans qs
            JOIN qr_sessions s ON s.session_id = qs.session_id
            WHERE s.class_id = ? AND qs.student_id = ? AND qs.verified = 1 AND qs.consumed = 1
        """, (class_id, student_id)).fetchone()
        qr_verified = bool(qr_row and qr_row["total"] > 0)

        if ai_eval["confidence"] == "HIGH":
            final_status = "Present"
            resolution_source = "AI_ONLY"
        elif qr_verified:
            final_status = "Present"
            resolution_source = "HYBRID_RECONCILED"
        else:
            final_status = "Absent"
            resolution_source = "UNRESOLVED_ABSENT"

        if ai_eval["confidence"] == "HIGH" and not qr_verified:
            anomaly_flag = 0
        elif ai_eval["confidence"] == "LOW" and qr_verified:
            anomaly_flag = 0
        elif ai_eval["ai_detected"] and not qr_verified and final_status == "Absent":
            anomaly_flag = 1
            conflicts.append(student_id)
        else:
            anomaly_flag = 0

        if final_status == "Present":
            already_present = conn.execute("""
                SELECT id FROM attendance_logs
                WHERE class_id = ? AND student_id = ? AND status LIKE 'Present%'
                LIMIT 1
            """, (class_id, student_id)).fetchone()
            if not already_present:
                conn.execute(
                    "INSERT INTO attendance_logs (class_id, student_id, status, source, confidence_score) VALUES (?, ?, ?, ?, ?)",
                    (class_id, student_id, f"Present - {resolution_source}", resolution_source, ai_eval["score"]),
                )
            present.append(student_id)
        else:
            absent.append(student_id)

        conn.execute("""
            INSERT INTO attendance_verification_log
                (student_id, class_id, ai_detected, ai_confidence, qr_verified, final_status, resolution_source, anomaly_flag)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            student_id,
            class_id,
            1 if ai_eval["ai_detected"] else 0,
            ai_eval["confidence"],
            1 if qr_verified else 0,
            final_status,
            resolution_source,
            anomaly_flag,
        ))

    conn.commit()
    attendance_engines.pop(int(class_id), None)
    return {
        "class_id": str(class_id),
        "present": present,
        "absent": absent,
        "conflicts": conflicts,
        "present_count": len(present),
        "absent_count": len(absent),
    }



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
            source TEXT DEFAULT 'LEGACY_QR_FACE',
            confidence_score REAL DEFAULT 0,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(class_id) REFERENCES classes(id),
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)
    try:
        columns = [column[1] for column in conn.execute("PRAGMA table_info(attendance_logs)").fetchall()]
        if 'source' not in columns: conn.execute("ALTER TABLE attendance_logs ADD COLUMN source TEXT DEFAULT 'LEGACY_QR_FACE'")
        if 'confidence_score' not in columns: conn.execute("ALTER TABLE attendance_logs ADD COLUMN confidence_score REAL DEFAULT 0")
    except Exception as e:
        print(f"WARNING:  attendance_logs migration error: {str(e)}")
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
        CREATE TABLE IF NOT EXISTS qr_sessions (
            session_id TEXT PRIMARY KEY,
            class_id INTEGER NOT NULL,
            token_hash TEXT NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(class_id) REFERENCES classes(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS qr_scans (
            scan_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            student_id TEXT NOT NULL,
            scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            verified INTEGER DEFAULT 0,
            consumed INTEGER DEFAULT 0,
            FOREIGN KEY(session_id) REFERENCES qr_sessions(session_id),
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS attendance_verification_log (
            verification_id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            class_id INTEGER NOT NULL,
            ai_detected INTEGER DEFAULT 0,
            ai_confidence TEXT DEFAULT 'LOW',
            qr_verified INTEGER DEFAULT 0,
            final_status TEXT NOT NULL,
            resolution_source TEXT NOT NULL,
            anomaly_flag INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(student_id) REFERENCES students(id),
            FOREIGN KEY(class_id) REFERENCES classes(id)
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
    conn.execute("CREATE INDEX IF NOT EXISTS idx_qr_sessions_class ON qr_sessions(class_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_qr_scans_student ON qr_scans(student_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_qr_scans_session_student ON qr_scans(session_id, student_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_verification_class ON attendance_verification_log(class_id)")
    
    conn.commit()
    conn.close()
    print("INFO:     Enterprise Database Ready (WAL Mode)")

# --- 2. LIFECYCLE ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(REGISTERED_DIR, exist_ok=True)
    init_db()
    yield

app = FastAPI(lifespan=lifespan, title="IRIS-LLM AI Attendance")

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
        "system": "IRIS-LLM AI Pro", 
        "version": "2.0.0",
        "server_time": datetime.now().isoformat()
    }


@app.websocket("/ws/student/{student_id}")
async def student_ws(websocket: WebSocket, student_id: str):
    await ws_manager.connect_student(student_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws_manager.student_connections, student_id, websocket)


@app.websocket("/ws/class/{class_id}")
async def class_ws(websocket: WebSocket, class_id: str):
    await ws_manager.connect_teacher(class_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws_manager.teacher_connections, str(class_id), websocket)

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
        cursor.execute("INSERT INTO active_sessions (secret_code, class_id, is_active) VALUES (?, ?, 1)", ("BOOTSTRAPPING", class_id))
        qr = create_rotating_qr(conn, class_id)
        get_engine(class_id)

        conn.commit()
        conn.close()
        return {
            "status": "success",
            "class_id": str(class_id),
            "code": qr["code"],
            "qr_session_id": qr["session_id"],
            "qr_ttl": qr["ttl"],
            "expires_at": qr["expires_at"],
            "hybrid_rule": "2-of-3",
        }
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

        qr = create_rotating_qr(conn, session["class_id"])
        return qr
    finally:
        conn.close()

@app.post("/end_class")
async def end_class():
    conn = get_db()
    try:
        cursor = conn.cursor()
        active_classes = cursor.execute("SELECT class_id FROM active_sessions WHERE is_active = 1").fetchall()
        reconciled = []
        for row in active_classes:
            reconciled.append(finalize_reconciliation(conn, int(row["class_id"])))
        # Kill the code and deactivate the session
        cursor.execute("UPDATE active_sessions SET is_active = 0, secret_code = NULL WHERE is_active = 1")
        conn.commit()
        for result in reconciled:
            await ws_manager.broadcast_teacher(result["class_id"], {"type": "CLASS_ENDED", "reconciliation": result})
        return {"status": "success", "message": "Class ended successfully", "reconciliation": reconciled}
    finally:
        conn.close()

@app.get("/validate_code")
async def validate_code(code: str):
    conn = get_db()
    try:
        try:
            payload = decode_jwt(code)
            session = conn.execute(
                "SELECT class_id FROM active_sessions WHERE class_id = ? AND is_active = 1",
                (int(payload["class_id"]),),
            ).fetchone()
            if not session:
                return {"status": "error", "message": "Class session is not active"}
            qr_session = conn.execute("""
                SELECT session_id FROM qr_sessions
                WHERE session_id = ? AND class_id = ? AND token_hash = ? AND expires_at > CURRENT_TIMESTAMP
            """, (payload["sid"], int(payload["class_id"]), hash_token(code))).fetchone()
            if not qr_session:
                return {"status": "error", "message": "QR expired or rotated"}
            return {
                "status": "success",
                "class_id": payload["class_id"],
                "session_id": payload["sid"],
                "expires_at": payload["exp"],
            }
        except ValueError as exc:
            # Backward compatibility for old CLASS_VERIFY codes already stored in DB.
            session = conn.execute("SELECT class_id FROM active_sessions WHERE secret_code = ? AND is_active = 1", (code,)).fetchone()
            if session:
                return {"status": "success", "class_id": session['class_id'], "legacy": True}
            return {"status": "error", "message": str(exc)}
    finally:
        conn.close()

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


@app.post("/ai_scan")
async def ai_scan(class_id: str = Form(...), detected_students: str = Form(""), confidence_json: str = Form("{}")):
    """
    Lightweight hook for the passive AI pipeline.
    detected_students: comma-separated student IDs detected in one scan.
    confidence_json: optional {"student_id": 0.91} map from the recognizer.
    """
    conn = get_db()
    try:
        resolved_class_id = int(class_id)
        active = conn.execute(
            "SELECT class_id FROM active_sessions WHERE class_id = ? AND is_active = 1",
            (resolved_class_id,),
        ).fetchone()
        if not active:
            return {"status": "error", "message": "Class session is not active"}

        detected = [item.strip() for item in detected_students.split(",") if item.strip()]
        try:
            confidence_by_student = json.loads(confidence_json or "{}")
        except Exception:
            confidence_by_student = {}

        engine = get_engine(resolved_class_id)
        engine.record_scan(detected, confidence_by_student)

        for sid in detected:
            conn.execute(
                "INSERT INTO attendance_logs (class_id, student_id, status, source, confidence_score) VALUES (?, ?, ?, ?, ?)",
                (resolved_class_id, sid, "AI Scan Detected", "AI_SCAN", float(confidence_by_student.get(sid, 0.67))),
            )
        conn.commit()

        roster = class_roster(conn, resolved_class_id)
        state = engine.state(roster)
        await ws_manager.broadcast_teacher(str(resolved_class_id), {"type": "AI_SCAN_UPDATE", "state": state})
        return {"status": "success", "state": state}
    finally:
        conn.close()


@app.get("/hybrid_status")
async def hybrid_status(class_id: str | None = None):
    conn = get_db()
    try:
        if class_id is None:
            session = conn.execute("SELECT class_id FROM active_sessions WHERE is_active = 1 LIMIT 1").fetchone()
            if not session:
                return {"status": "error", "message": "No active class"}
            resolved_class_id = int(session["class_id"])
        else:
            resolved_class_id = int(class_id)

        roster = class_roster(conn, resolved_class_id)
        engine = get_engine(resolved_class_id)
        qr_count = conn.execute("""
            SELECT COUNT(DISTINCT qs.student_id) AS total
            FROM qr_scans qs
            JOIN qr_sessions s ON s.session_id = qs.session_id
            WHERE s.class_id = ? AND qs.verified = 1 AND qs.consumed = 1
        """, (resolved_class_id,)).fetchone()["total"]
        state = engine.state(roster)
        state.update({
            "status": "success",
            "roster_count": len(roster),
            "qr_verified_count": qr_count,
            "hybrid_recovery_rate": round((qr_count / max(len(roster), 1)) * 100, 1),
        })
        return state
    finally:
        conn.close()


@app.post("/trigger_fallback")
async def trigger_fallback(class_id: str = Form(...)):
    conn = get_db()
    try:
        resolved_class_id = int(class_id)
        roster = class_roster(conn, resolved_class_id)
        engine = get_engine(resolved_class_id)
        low_confidence = engine.low_confidence(roster)
        for item in low_confidence:
            await ws_manager.send_student(item["student_id"], {
                "type": "FALLBACK_REQUIRED",
                "class_id": str(resolved_class_id),
                "message": FALLBACK_MESSAGE,
                "ai_confidence": item["confidence"],
                "detections": item["detections"],
            })
        await ws_manager.broadcast_teacher(str(resolved_class_id), {
            "type": "FALLBACK_ALERT_SENT",
            "count": len(low_confidence),
            "students": low_confidence,
        })
        return {"status": "success", "message": "Fallback alerts sent", "students": low_confidence}
    finally:
        conn.close()


@app.get("/hybrid_insight")
async def hybrid_insight(class_id: str):
    conn = get_db()
    try:
        resolved_class_id = int(class_id)
        roster = class_roster(conn, resolved_class_id)
        engine = get_engine(resolved_class_id)
        state = engine.state(roster)
        qr_count = conn.execute("""
            SELECT COUNT(DISTINCT qs.student_id) AS total
            FROM qr_scans qs
            JOIN qr_sessions s ON s.session_id = qs.session_id
            WHERE s.class_id = ? AND qs.verified = 1 AND qs.consumed = 1
        """, (resolved_class_id,)).fetchone()["total"]
        total = max(len(roster), 1)
        ai_pct = round((state["high_confidence_count"] / total) * 100, 1)
        qr_pct = round((qr_count / total) * 100, 1)
        unresolved = state["low_confidence_count"]
        if unresolved:
            recommendation = "Trigger fallback QR for low-confidence students before ending the class."
        else:
            recommendation = "No fallback intervention is currently required."
        return {
            "status": "success",
            "analytics": {
                "ai_only_attendance_pct": ai_pct,
                "qr_fallback_usage_pct": qr_pct,
                "unresolved_students": unresolved,
                "hybrid_recovery_count": qr_count,
                "average_confidence_score": round(sum(s["score"] for s in state["students"]) / total, 3),
            },
            "ai_insight": {
                "summary": f"AI has high confidence for {state['high_confidence_count']} of {len(roster)} enrolled students. QR fallback has verified {qr_count} students so far.",
                "detected_anomaly": "Low-confidence cases remain" if unresolved else "None detected",
                "recommendation": recommendation,
                "confidence": "HIGH",
            }
        }
    finally:
        conn.close()

@app.post("/verify")
async def verify(student_id: str = Form(...), secret_code: str = Form(...), photo: UploadFile = File(...), class_id: str = Form(None)):
    print(f"DEBUG: Starting Anti-Cheat Pipeline for ID: {student_id}, class_id: {class_id}")
    conn = get_db()
    temp_path = f"verify_{student_id}.jpg"
    try:
        # 0. Check deterministic QR validity first. JWT path is the new hybrid fallback.
        qr_verified = False
        try:
            token_preview = decode_jwt(secret_code)
            already_done = conn.execute(
                "SELECT id FROM attendance_logs WHERE student_id = ? AND class_id = ? AND status LIKE 'Present%' LIMIT 1",
                (student_id, int(token_preview["class_id"])),
            ).fetchone()
            if already_done:
                return {"status": "success", "message": "Already marked present! ✅"}
            qr_result = verify_qr_for_student(conn, secret_code, student_id)
            resolved_class_id = qr_result["class_id"]
            qr_verified = True
        except ValueError as qr_err:
            # Backward compatibility for any old active CLASS_VERIFY code.
            session = conn.execute("SELECT class_id FROM active_sessions WHERE (secret_code = ? OR class_id = ?) AND is_active = 1", (secret_code, class_id)).fetchone()
            if not session:
                return {"status": "error", "message": f"Invalid/Expired QR Code: {str(qr_err)}"}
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
        status = "Present - Hybrid QR+Face ✅" if is_match else "Rejected - Face Mismatch ❌"
        source = "HYBRID_RECONCILED" if qr_verified and is_match else "FACE_MISMATCH"
        
        conn.execute(
            "INSERT INTO attendance_logs (student_id, class_id, status, source, confidence_score) VALUES (?, ?, ?, ?, ?)",
            (student_id, resolved_class_id, status, source, max(0.0, round(1.0 - float(distance), 4))),
        )
        conn.commit()
        if is_match:
            await ws_manager.broadcast_teacher(str(resolved_class_id), {
                "type": "QR_VERIFIED",
                "student_id": student_id,
                "class_id": str(resolved_class_id),
                "source": source,
            })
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
