# Tech Stack & Algorithmic Architecture - IRIS AI

This document details the core technologies and algorithms powering IRIS, providing the technical justification for each architectural choice.

## 1. Vision & Identity Algorithms (The Core Brain)

### 1.1 VGG-Face (Facial Recognition)
- **Algorithm**: Deep Convolutional Neural Network (DCNN).
- **Library**: `DeepFace`
- **Why**: 
    - **High Dimensionality**: Extracts a 4096-dimensional embedding from a face, allowing for extremely precise comparison.
    - **Robustness**: VGG-Face is highly resilient to variations in lighting, expression, and slight head tilts, which are common in classroom environments.
    - **Optimization**: We use the OpenCV backend for faster face detection before passing the frame to the VGG-Face model for verification.

### 1.2 Liveness Detection (Anti-Spoofing)
- **Algorithm**: Texture and Reflectance Analysis.
- **Why**: 
    - **Fraud Prevention**: Traditional facial recognition can be bypassed by showing a photo or a video on a smartphone screen. 
    - **Implementation**: The system analyzes the "Moire patterns" and pixel distributions characteristic of digital screens. If the "is_real" flag is false, attendance is rejected instantly.

### 1.3 Error Level Analysis (ELA - Digital Forensics)
- **Algorithm**: Forensic Compression Analysis.
- **Why**: 
    - **Tamper Detection**: Used in the Achievement/Certificate module. When an image is modified (e.g., changing a name in Photoshop), that specific area is re-saved at a different compression level than the rest of the original document.
    - **How it works**: IRIS re-saves the certificate at 90% quality and calculates the pixel-by-pixel difference (ImageChops). High-intensity spots in the resulting ELA map indicate likely manipulation.

### 1.4 CRAFT & CRNN (OCR for Certificates)
- **Algorithm**: Character Region Awareness for Text Detection (CRAFT) + Convolutional Recurrent Neural Network (CRNN).
- **Library**: `EasyOCR`
- **Why**: 
    - **Semantic Validation**: It's not enough to verify a certificate's integrity; we must ensure it belongs to the student. 
    - **Process**: The system extracts all text from the certificate and performs a substring match against the student's registered name in our SQLite database.

---

## 2. System Architecture & Performance

### 2.1 Backend: FastAPI with Asynchronous I/O
- **Why**: 
    - **Concurrency**: Attendance is often taken by 60+ students simultaneously. FastAPI's `async/await` architecture allows the server to handle multiple "Face Verify" requests without blocking the thread.
    - **Speed**: Built on Starlette and Pydantic, it is one of the fastest Python frameworks available, rivaling Node.js and Go in throughput.

### 2.2 Database: SQLite with WAL (Write-Ahead Logging)
- **Why**: 
    - **Atomic Operations**: Prevents database corruption during high-frequency writes (logging attendance) and reads (verifying identities).
    - **WAL Mode**: Allows multiple readers and one writer to operate simultaneously, which is critical when a teacher is viewing a "Live Log" while 50 students are scanning.

---

## 3. Frontend: Premium HUD Interface

### 3.1 React 19 (Single Page Application)
- **Why**: 
    - **Virtual DOM**: Ensures the UI remains fluid even during heavy video processing (webcam stream).
    - **Component-Based**: Allows for the complex, modular HUD (Heads-Up Display) layout used in the Teacher and Student portals.

### 3.2 Dynamic QR Encryption
- **Algorithm**: Time-Based Randomization + Secret Salting.
- **Why**: 
    - **Zero Trust**: Every 20 seconds, the server rotates the `secret_code`. The frontend re-generates the QR code instantly.
    - **Proxy Prevention**: Even if a student sends a photo of the QR to a friend outside the class, the code will likely expire before the friend can use it.

---

## 4. Tech Stack Summary Table

| Layer | Technology | Key Feature |
| :--- | :--- | :--- |
| **Framework** | FastAPI (Python) | High-performance Async API |
| **Identity** | DeepFace (VGG-Face) | DCNN-based Face Verification |
| **Forensics** | PIL (ELA) | Tamper detection in certificates |
| **Text AI** | EasyOCR | CRAFT-based text extraction |
| **Storage** | SQLite + WAL | High-concurrency local storage |
| **Interface** | React + CSS Variables | Premium HUD Aesthetics |
| **Real-time** | QR Rotation | 20s dynamic token expiry |
