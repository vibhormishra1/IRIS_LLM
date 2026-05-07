-- Run: psql -U iris_user -d iris_db -f schema.sql

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS students (
    student_id   VARCHAR(50) PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    email        VARCHAR(150),
    class_id     VARCHAR(50),
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student_embeddings (
    embedding_id  SERIAL PRIMARY KEY,
    student_id    VARCHAR(50) NOT NULL REFERENCES students(student_id) ON DELETE CASCADE,
    embedding     vector(512) NOT NULL,
    angle_type    VARCHAR(20) CHECK (angle_type IN ('front', 'left', 'right', 'natural')),
    image_path    TEXT,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS classroom_scans (
    scan_id              SERIAL PRIMARY KEY,
    class_id             VARCHAR(50) NOT NULL,
    timestamp            TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_faces_detected INT DEFAULT 0,
    frame_path           TEXT,
    session_state        VARCHAR(40) DEFAULT 'AI_SCANNING'
);

CREATE TABLE IF NOT EXISTS attendance_logs (
    log_id           SERIAL PRIMARY KEY,
    student_id       VARCHAR(50) NOT NULL REFERENCES students(student_id),
    scan_id          INT NOT NULL REFERENCES classroom_scans(scan_id),
    similarity_score FLOAT NOT NULL,
    timestamp        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS daily_attendance (
    date        DATE NOT NULL,
    student_id  VARCHAR(50) NOT NULL REFERENCES students(student_id),
    class_id    VARCHAR(50) NOT NULL,
    status      VARCHAR(20) NOT NULL CHECK (status IN ('PRESENT', 'ABSENT')),
    resolution_source VARCHAR(40),
    ai_confidence VARCHAR(20),
    qr_verified BOOLEAN DEFAULT FALSE,
    anomaly_flag BOOLEAN DEFAULT FALSE,
    marked_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (date, student_id, class_id)
);

CREATE TABLE IF NOT EXISTS attendance_events (
    event_id     SERIAL PRIMARY KEY,
    class_id     VARCHAR(50) NOT NULL,
    student_id   VARCHAR(50) REFERENCES students(student_id),
    event_type   VARCHAR(40) NOT NULL,
    confidence_score FLOAT,
    metadata     JSONB DEFAULT '{}'::jsonb,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS qr_sessions (
    session_id   VARCHAR(80) PRIMARY KEY,
    class_id     VARCHAR(50) NOT NULL,
    token_hash   VARCHAR(128) NOT NULL,
    expires_at   TIMESTAMP NOT NULL,
    consumed     BOOLEAN DEFAULT FALSE,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS qr_scans (
    scan_id     SERIAL PRIMARY KEY,
    session_id  VARCHAR(80) NOT NULL REFERENCES qr_sessions(session_id),
    student_id  VARCHAR(50) NOT NULL REFERENCES students(student_id),
    scanned_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    verified    BOOLEAN DEFAULT FALSE,
    consumed    BOOLEAN DEFAULT FALSE,
    UNIQUE(session_id, student_id)
);

CREATE TABLE IF NOT EXISTS attendance_verification_log (
    verification_id SERIAL PRIMARY KEY,
    student_id      VARCHAR(50) NOT NULL REFERENCES students(student_id),
    class_id        VARCHAR(50) NOT NULL,
    ai_detected     BOOLEAN DEFAULT FALSE,
    ai_confidence   VARCHAR(20),
    qr_verified     BOOLEAN DEFAULT FALSE,
    final_status    VARCHAR(20) NOT NULL,
    resolution_source VARCHAR(40) NOT NULL,
    anomaly_flag    BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS attendance_snapshots (
    snapshot_id   SERIAL PRIMARY KEY,
    class_id      VARCHAR(50) NOT NULL,
    week_number   INT,
    snapshot_date DATE DEFAULT CURRENT_DATE,
    summary_text  TEXT NOT NULL,
    avg_attendance FLOAT,
    anomaly_flag  BOOLEAN DEFAULT FALSE,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS anomaly_logs (
    anomaly_id    SERIAL PRIMARY KEY,
    student_id    VARCHAR(50) REFERENCES students(student_id),
    class_id      VARCHAR(50),
    anomaly_type  VARCHAR(50),
    severity      VARCHAR(20),
    details       TEXT,
    resolved      BOOLEAN DEFAULT FALSE,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS alert_logs (
    alert_id      SERIAL PRIMARY KEY,
    student_id    VARCHAR(50),
    alert_type    VARCHAR(50),
    message       TEXT,
    sent_via      VARCHAR(20),
    status        VARCHAR(20),
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id  SERIAL PRIMARY KEY,
    user_id      VARCHAR(50),
    role         VARCHAR(20),
    text         TEXT NOT NULL,
    sentiment    VARCHAR(20),
    score        FLOAT,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_attendance_logs_student ON attendance_logs(student_id);
CREATE INDEX IF NOT EXISTS idx_daily_attendance_date ON daily_attendance(date);
CREATE INDEX IF NOT EXISTS idx_daily_attendance_student ON daily_attendance(student_id);
CREATE INDEX IF NOT EXISTS idx_anomaly_logs_student ON anomaly_logs(student_id);
CREATE INDEX IF NOT EXISTS idx_student_embeddings_student ON student_embeddings(student_id);
CREATE INDEX IF NOT EXISTS idx_attendance_events_class ON attendance_events(class_id);
CREATE INDEX IF NOT EXISTS idx_qr_sessions_class ON qr_sessions(class_id);
CREATE INDEX IF NOT EXISTS idx_qr_scans_student ON qr_scans(student_id);
CREATE INDEX IF NOT EXISTS idx_verification_class ON attendance_verification_log(class_id);
