import React, { useState, useRef } from "react";

const API_BASE = `http://${window.location.hostname}:8000`;

function Register({ onBack, initialId, showNotification }) {
  const [studentId] = useState(initialId || "");
  const [name, setName] = useState("");
  const [capturedPhoto, setCapturedPhoto] = useState(null);
  const [branch, setBranch] = useState("");
  const [semester, setSemester] = useState("");
  const [section, setSection] = useState("");
  const [isRegistering, setIsRegistering] = useState(false);
  const [hasStream, setHasStream] = useState(false);
  const videoRef = useRef(null);
  const canvasRef = useRef(null);

  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } }
      });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        setHasStream(true);
      }
    } catch (err) { showNotification("Camera Error: " + err.message, "error"); }
  };

  const takePhoto = () => {
    const canvas = canvasRef.current;
    const video = videoRef.current;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    setCapturedPhoto(canvas.toDataURL("image/jpeg"));
    const tracks = video.srcObject.getTracks();
    tracks.forEach((track) => track.stop());
  };

  const handleRegister = async () => {
    if (!studentId || !name || !capturedPhoto || !branch || !semester || !section) {
      showNotification("Please fill in all details including Branch/Section", "error");
      return;
    }
    
    if (!studentId.startsWith("0113-")) {
       showNotification("Access Denied: Your Student ID must start with '0113-'", "error");
       return;
    }

    setIsRegistering(true);
    const blob = await (await fetch(capturedPhoto)).blob();
    const formData = new FormData();
    formData.append("student_id", studentId);
    formData.append("name", name);
    formData.append("branch", branch);
    formData.append("semester", semester);
    formData.append("section", section);
    formData.append("photo", blob, "registration.jpg");

    try {
      const response = await fetch(`${API_BASE}/register_student`, { method: "POST", body: formData });
      const data = await response.json();
      if (data.status === "success") {
        showNotification("Registration successful!", "success");
        setTimeout(onBack, 1500); // Return to login after delay
      } else { showNotification("Error: " + data.message, "error"); }
    } catch (e) { showNotification("Server is unreachable", "error"); }
    finally { setIsRegistering(false); }
  };

  return (
    <div style={{ maxWidth: "500px", margin: "40px auto", padding: "20px" }} className="animate-fade">
      <div className="glass" style={{ padding: "50px", borderRadius: "40px", textAlign: "center" }}>
        
        {isRegistering && (
          <div style={{ position: "fixed", inset: 0, background: "rgba(5,5,5,0.95)", zIndex: 100, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
            <div style={{ width: "30px", height: "30px", border: "3px solid #111", borderTop: "3px solid var(--success)", borderRadius: "50%", animation: "spin 1s linear infinite" }}></div>
            <p style={{ marginTop: "20px", fontWeight: 800, fontSize: "0.8rem", color: "var(--success)", letterSpacing: '1px' }}>SAVING REGISTRATION...</p>
          </div>
        )}

        <h2 style={{ fontSize: "2rem", fontWeight: 800, marginBottom: "8px", letterSpacing: '-1px' }}>IRIS-LLM Enrollment</h2>
        <p style={{ color: "var(--text-muted)", fontSize: "0.75rem", fontWeight: 800, letterSpacing: '1px', marginBottom: "40px" }}>INTELLIGENT RECOGNITION SYSTEM</p>

        <div style={{ marginBottom: '10px', fontSize: '0.7rem', fontWeight: 800, color: 'var(--accent)', letterSpacing: '1px' }}>ID: {studentId}</div>
        <input type="text" placeholder="Full Legal Name" value={name} onChange={(e) => setName(e.target.value)} style={{ width: "100%", padding: "18px", background: "#000", border: "1px solid var(--border)", borderRadius: "16px", color: "#fff", fontSize: "1rem", fontWeight: 600, textAlign: "center", marginBottom: "15px" }} />
        
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px', marginBottom: '30px' }}>
           <select value={branch} onChange={(e) => setBranch(e.target.value)} style={{ padding: '15px', background: '#000', color: '#fff', border: '1px solid var(--border)', borderRadius: '12px', fontWeight: 600 }}>
              <option value="">Branch</option>
              <option value="CSE">CSE</option>
              <option value="ECE">ECE</option>
              <option value="ME">ME</option>
              <option value="CE">CE</option>
              <option value="IT">IT</option>
           </select>
           <select value={semester} onChange={(e) => setSemester(e.target.value)} style={{ padding: '15px', background: '#000', color: '#fff', border: '1px solid var(--border)', borderRadius: '12px', fontWeight: 600 }}>
              <option value="">Sem</option>
              {[1,2,3,4,5,6,7,8].map(s => <option key={s} value={s}>{s}</option>)}
           </select>
           <select value={section} onChange={(e) => setSection(e.target.value)} style={{ padding: '15px', background: '#000', color: '#fff', border: '1px solid var(--border)', borderRadius: '12px', fontWeight: 600, gridColumn: 'span 2' }}>
              <option value="">Select Section</option>
              {['A','B','C','D'].map(s => <option key={s} value={s}>Section {s}</option>)}
           </select>
        </div>

        {!capturedPhoto ? (
          <div>
            <div style={{ position: "relative", borderRadius: "32px", overflow: "hidden", background: "#000", minHeight: "250px", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", marginBottom: "30px" }}>
              <video ref={videoRef} autoPlay playsInline style={{ width: "100%", display: hasStream ? "block" : "none", transform: "scaleX(-1)" }}></video>
              {!hasStream && (
                <button onClick={startCamera} style={{ padding: "15px 30px", background: "var(--accent)", color: "#fff", border: "none", borderRadius: "12px", fontWeight: 600, cursor: "pointer" }}>Open Camera</button>
              )}
            </div>
            <canvas ref={canvasRef} style={{ display: "none" }}></canvas>
            {hasStream && (
              <button onClick={takePhoto} style={{ width: "100%", padding: "20px", background: "var(--error)", color: "#fff", border: "none", borderRadius: "12px", fontWeight: 600, cursor: "pointer" }}>Take Photo</button>
            )}
          </div>
        ) : (
          <div className="animate-fade">
            <img src={capturedPhoto} style={{ width: "100%", borderRadius: "32px", marginBottom: "30px", transform: "scaleX(-1)", border: "1px solid var(--border)" }} alt="Preview" />
            <div style={{ display: "flex", gap: "15px" }}>
              <button onClick={() => setCapturedPhoto(null)} style={{ flex: 1, padding: "15px", background: "var(--surface)", color: "#fff", border: "1px solid var(--border)", borderRadius: "12px", fontWeight: 600 }}>Retake</button>
              <button onClick={handleRegister} disabled={isRegistering} style={{ flex: 2, padding: "15px", background: "var(--success)", color: "#fff", border: "none", borderRadius: "12px", fontWeight: 600 }}>Save Registration</button>
            </div>
          </div>
        )}

        <button onClick={onBack} style={{ marginTop: "40px", background: "none", border: "none", color: "var(--border)", cursor: "pointer", fontSize: "0.85rem" }}>Cancel</button>
      </div>
    </div>
  );
}

export default Register;
