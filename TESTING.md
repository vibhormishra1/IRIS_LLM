# IRIS AI Attendance: Cross-Device Testing Guide

To test the camera and facial recognition on multiple devices (Mobile + Laptop) without deploying to a public server, follow these steps.

---

## 🚀 The Easiest Way: Using Ngrok (Instant HTTPS)
The camera **will not work** on mobile phones unless the site is served over **HTTPS**. Ngrok provides a secure tunnel for free.

1.  **Start your Backend**:
    ```bash
    uvicorn main:app --host 0.0.0.0 --port 8000
    ```
2.  **Start your Frontend**:
    ```bash
    npm start
    ```
3.  **Tunnel the Frontend**:
    Install [Ngrok](https://ngrok.com/) and run:
    ```bash
    ngrok http 3000
    ```
4.  **Open the URL**: Open the `https://...` link provided by Ngrok on your phone.

---

## 🛠️ The Manual Way: Local Network (WiFi)
If you don't want to use Ngrok, you must use your local IP, but you will need to bypass browser security for the camera.

### 1. Find your IP Address
Open CMD and type `ipconfig`. Look for `IPv4 Address` (e.g., `192.168.1.10`).

### 2. Start Services on 0.0.0.0
- **Backend**: `uvicorn main:app --host 0.0.0.0 --port 8000`
- **Frontend**: In `frontend/package.json`, update the start script:
  `"start": "set HOST=0.0.0.0 && react-scripts start"`

### 3. Access on Phone
Open `http://192.168.1.10:3000` on your mobile browser.

### 4. Enable Camera (Crucial)
Chrome/Safari block the camera on `http` (except localhost).
- **Android (Chrome)**: 
  1. Open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`
  2. Add `http://192.168.1.10:3000` to the list.
  3. Set to **Enabled** and Relaunch.
- **iOS**: iOS **strictly** requires HTTPS. You must use the **Ngrok** method above.

---

## 🔍 Troubleshooting
- **Connection Timed Out**: Ensure your Windows Firewall allows incoming connections on ports `8000` and `3000`.
- **Face Detection Slow**: The first verification might be slow as the AI models load into memory. Subsequent scans will be faster.
- **Backend Error**: Check the terminal logs for "DEBUG: Face distance". If it shows `0.0`, the face wasn't detected clearly.
