# IRIS AI Attendance System: Deployment Guide

This guide covers the steps required to deploy the IRIS AI Attendance System in a production-ready environment.

---

## 1. Prerequisites
- **Python 3.10+** (Recommended)
- **Node.js 18+**
- **Hardware**: CPU with AVX support (for DeepFace/TensorFlow) or NVIDIA GPU for faster inference.
- **Network**: All devices must be on the same local network for local testing, or a domain/public IP for wide-area deployment.

---

## 2. Backend Deployment (Python/FastAPI)

### Step 1: Install Dependencies
```bash
cd backend-server
pip install -r requirements.txt
```

### Step 2: Configure Environment
Ensure the following directories exist:
- `registered_faces/` (Stores student biometric data)
- `certificates/` (Stores uploaded/verified documents)

### Step 3: Run with Gunicorn (Production)
For production, use a process manager like `Gunicorn` with `Uvicorn` workers.
```bash
pip install gunicorn uvicorn
gunicorn main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

---

## 3. Frontend Deployment (React)

### Step 1: Set API Base URL
The frontend automatically detects the server's IP via `window.location.hostname`. Ensure the backend is listening on `0.0.0.0` to be reachable.

### Step 2: Build for Production
```bash
cd frontend
npm install
npm run build
```

### Step 3: Serve the Build
Use `serve` or a web server like `Nginx`.
```bash
npm install -g serve
serve -s build -l 3000
```

---

## 4. Production Security Checklist
- [ ] **Restrict CORS**: In `main.py`, change `allow_origins=["*"]` to your specific frontend domain.
- [ ] **Database Backup**: Regularly back up `attendance.db`.
- [ ] **SSL/HTTPS**: Deploy behind a reverse proxy (Nginx/Apache) with SSL certificates to encrypt biometric data and video streams.
- [ ] **Face Detection Backend**: For production speed, we are currently using `opencv`. For higher accuracy (but slower), switch back to `retinaface` in `main.py` if hardware allows.

---

## 5. Maintenance
- **Temp Files**: The system now automatically deletes temporary verification photos.
- **Logs**: Monitor `stdout/stderr` for "CRITICAL_SYSTEM_ERROR" logs.
- **AI Performance**: If verification takes >5s, consider upgrading to a GPU or increasing the `gunicorn` worker count.
