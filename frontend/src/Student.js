import React, { useState, useRef, useEffect, useCallback } from "react";
import { Html5Qrcode } from "html5-qrcode";
import Register from "./Register";

const API_BASE = `http://${window.location.hostname}:8000`;

function Student({ onBack, mode, onLogin, user: passedUser, showNotification }) {
  const [view, setView] = useState((mode === "module_only" || mode === "achievements") ? "menu" : "login");
  const [student, setStudent] = useState(passedUser || null);
  const [isLoading, setIsLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [scanResult, setScanResult] = useState(null);
  const [lockedClassId, setLockedClassId] = useState(null);
  const [analyticsData, setAnalyticsData] = useState(null);
  const [certificates, setCertificates] = useState([]);
  const [selectedCert, setSelectedCert] = useState(null);
  const [isMobile, setIsMobile] = useState(window.innerWidth <= 768);
  const [verifyTimer, setVerifyTimer] = useState(15);
  const [fallbackAlert, setFallbackAlert] = useState(null);

  const PrettyNames = {
    "AI_ML": "AI & Machine Learning",
    "DATA_MINING": "Data Mining",
    "NETWORK_SEC": "Network Security",
    "SOFT_ENG": "Software Engineering",
    "OS": "Operating Systems",
    "CSE": "Computer Science",
    "ECE": "Electronics",
    "ME": "Mechanical",
    "CE": "Civil",
    "IT": "Information Tech"
  };
  const apiCall = useCallback(async (endpoint, method = "GET", body = null) => {
    try {
      const options = { method };
      if (body) options.body = body;
      const res = await fetch(`${API_BASE}${endpoint}`, options);
      return await res.json();
    } catch (e) {
      return { status: "error", message: "Network error" };
    }
  }, []);


  const fetchAnalytics = useCallback(async () => {
    if (!student) return;
    setIsLoading(true);
    const data = await apiCall(`/get_student_analytics?student_id=${student.id}`);
    console.log("Analytics Data:", data);
    if (data.status === "success") {
      setAnalyticsData(data);
      setView("analytics");
    } else {
      console.error("Analytics Load Error:", data);
      showNotification("Failed to load analytics: " + (data.message || "Unknown error"), "error");
    }
    setIsLoading(false);
  }, [student, apiCall, showNotification]);
   const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const timerRef = useRef(null);

  useEffect(() => {
    const handleResize = () => setIsMobile(window.innerWidth <= 768);
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);



  const handleLogin = async (e) => {
    e.preventDefault();
    const studentId = e.target.studentId.value;
    if (!studentId || isLoading) return;
    setIsLoading(true);
    setStatusMsg("Verifying ID...");
    const data = await apiCall(`/check_id?student_id=${studentId}`);
    if (data.exists) {
      const loggedInUser = { id: studentId, name: data.name };
      setStudent(loggedInUser);
      onLogin(loggedInUser);
    } else {
      setStudent({ id: studentId });
      setView("register");
    }
    setIsLoading(false);
  };

  const scannerRef = useRef(null);

  useEffect(() => {
    if (!student?.id) return;
    const wsProtocol = window.location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${wsProtocol}://${window.location.hostname}:8000/ws/student/${student.id}`);
    socket.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.type === "FALLBACK_REQUIRED") {
          setFallbackAlert(payload);
          showNotification(payload.message || "Backup QR required", "error");
        }
      } catch (err) {
        console.warn("Student websocket parse failed", err);
      }
    };
    return () => socket.close();
  }, [student, showNotification]);

  useEffect(() => {
    let html5QrCode = null;

    if (view === "scanner" && !scanResult) {
      html5QrCode = new Html5Qrcode("reader");
      scannerRef.current = html5QrCode;
      const config = { fps: 10, qrbox: { width: 250, height: 250 } };

      const startScanner = async () => {
        try {
          await html5QrCode.start(
            { facingMode: "environment" }, 
            config,
            async (result) => {
              // Lock scanner logic immediately to prevent "already under transition"
              if (isLoading) return;
              setIsLoading(true);
              
              const data = await apiCall(`/validate_code?code=${encodeURIComponent(result)}`);
              if (data.status === "success") {
                setScanResult(result);
                setLockedClassId(data.class_id);
                if (html5QrCode && html5QrCode.isScanning) {
                  await html5QrCode.stop().catch(e => console.warn("Stop failed:", e));
                }
              } else { 
                showNotification(data.message || "Invalid session code", "error"); 
              }
              setIsLoading(false);
            }
          );
        } catch (err) {
          console.error("Scanner failed to start:", err);
        }
      };

      startScanner();
    }

    return () => {
      if (html5QrCode) {
        if (html5QrCode.isScanning) {
          html5QrCode.stop().catch(e => console.warn("Cleanup stop failed:", e));
        }
      }
    };
  // Scanner lifecycle is intentionally keyed only to view/result; adding callback deps restarts the camera mid-scan.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, scanResult]);

  const verify = useCallback(async () => {
    if (isLoading) return;
    const canvas = canvasRef.current;
    const video = videoRef.current;
    
    if (!video || video.videoWidth === 0) {
      showNotification("Camera not ready. Please wait.", "error");
      return;
    }

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    
    // Stop the countdown timer immediately
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    
    setIsLoading(true);
    setStatusMsg("Matching your face...");
    
    const blob = await new Promise(res => canvas.toBlob(res, "image/jpeg", 0.8));
    if (!blob) {
      showNotification("Failed to capture image. Try again.", "error");
      setIsLoading(false);
      return;
    }

    const formData = new FormData();
    formData.append("student_id", student.id);
    formData.append("secret_code", scanResult);
    formData.append("photo", blob, "v.jpg");
    if (lockedClassId) formData.append("class_id", String(lockedClassId));

    const data = await apiCall("/verify", "POST", formData);
    if (data.status === "error" || !data.message) {
      showNotification(data.message || data.detail?.[0]?.msg || "Verification Failed", "error");
      console.error("Verification Error:", data);
    } else {
      showNotification(data.message, "success");
      setStatusMsg("Verified");
    }
    setScanResult(null);
    setLockedClassId(null);
    // Brief delay so user sees the notification before navigating away
    setTimeout(() => {
      setView("menu");
      setIsLoading(false);
    }, 1500);
  }, [apiCall, student, scanResult, lockedClassId, showNotification, isLoading]);

  useEffect(() => {
    if ((mode === "achievements" || view === "achievements") && student) {
      apiCall(`/get_certificates?student_id=${student.id}`).then(data => {
        setCertificates(data.certificates || []);
      });
    }
  }, [mode, view, student, apiCall]);

  useEffect(() => {
    let streamObj = null;

    if (view === "verify") {
      setVerifyTimer(15);
      
      // Start Camera
      navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } })
        .then(stream => { 
          streamObj = stream;
          if(videoRef.current) videoRef.current.srcObject = stream; 
        })
        .catch(err => showNotification("Camera error: " + err.message, "error"));

      // Start Countdown
      timerRef.current = setInterval(() => {
        setVerifyTimer(prev => {
          if (prev <= 1) {
            if (timerRef.current) clearInterval(timerRef.current);
            timerRef.current = null;
            showNotification("Security Timeout: Window expired", "error");
            setScanResult(null);
            setView("scanner");
            return 0;
          }
          return prev - 1;
        });
      }, 1000);
    }

    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      if (streamObj) {
        streamObj.getTracks().forEach(track => track.stop());
      }
    };
  }, [view, showNotification]);

  const Header = ({ title, subtitle }) => (
    <div style={{ padding: isMobile ? '20px' : '30px', paddingBottom: '20px' }}>
       <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
         <button onClick={onBack} style={{ background: 'none', border: 'none', color: 'var(--accent)', fontWeight: 600, fontSize: '0.9rem', padding: 0, cursor: 'pointer' }}>← Back</button>
         <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--accent)' }}></div>
       </div>
       <h2 style={{ fontSize: isMobile ? '1.5rem' : '1.8rem', fontWeight: 800, margin: 0 }}>{title}</h2>
       <p style={{ color: 'var(--text-muted)', fontWeight: 500, fontSize: '0.85rem', margin: '4px 0 0' }}>{subtitle}</p>
    </div>
  );

  if (view === "register") return <Register onBack={() => setView("login")} initialId={student.id} showNotification={showNotification} />;

  if (view === "login") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', padding: '40px', alignItems: 'center', justifyContent: 'center' }} className="animate-fade">
      {isLoading && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.9)', zIndex: 1000, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }} className="loading-hud">
          <div style={{ width: '80px', height: '80px', border: '2px solid rgba(255,255,255,0.1)', borderTop: '2px solid var(--accent)', borderRadius: '50%', animation: 'spin 0.8s cubic-bezier(0.4, 0, 0.2, 1) infinite', boxShadow: '0 0 30px rgba(99, 102, 241, 0.3)' }}></div>
          <div style={{ marginTop: '25px', fontWeight: 900, letterSpacing: '4px', fontSize: '0.7rem', color: 'var(--accent)', opacity: 0.8 }}>INITIALIZING...</div>
        </div>
      )}
      
      <div style={{ 
        maxWidth: '440px', 
        width: '100%', 
        padding: isMobile ? '30px 20px' : '50px', 
        borderRadius: isMobile ? '32px' : '52px',
        background: 'var(--glass)',
        backdropFilter: 'blur(50px)',
        WebkitBackdropFilter: 'blur(50px)',
        border: 'none',
        boxShadow: '0 40px 100px rgba(0,0,0,0.5)',
        textAlign: 'center'
      }}>
        <h1 style={{ fontSize: isMobile ? '2.5rem' : '2.8rem', fontWeight: 950, marginBottom: '8px', letterSpacing: '-1.5px', lineHeight: 1 }}>Student Login</h1>
        <p style={{ color: 'var(--text-muted)', marginBottom: '40px', fontWeight: 600, fontSize: '0.95rem' }}>Enter your campus ID to continue</p>
        
        <form onSubmit={handleLogin}>
          <input name="studentId" type="text" placeholder="Campus ID" required style={{ width: "100%", padding: "20px", background: "var(--surface)", border: "1px solid var(--border)", borderRadius: "16px", color: "var(--text-main)", fontSize: "1.1rem", fontWeight: 700, marginBottom: "20px", textAlign: 'center' }} />
          <button type="submit" disabled={isLoading} style={{ width: "100%", padding: "20px", background: "var(--accent)", color: "#fff", border: "none", borderRadius: "16px", fontWeight: 900, fontSize: "1rem", cursor: isLoading ? 'not-allowed' : 'pointer', opacity: isLoading ? 0.5 : 1 }}>Continue</button>
        </form>
        
        <button onClick={onBack} style={{ marginTop: "40px", background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", fontSize: "0.85rem", fontWeight: 800, letterSpacing: '1px' }}>← BACK TO GATEWAY</button>
      </div>
    </div>
  );

  if (mode === "achievements" || view === "achievements") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }} className="animate-fade">
      <Header title="My Certificates" subtitle="Your verified digital certifications" />
      
      <main style={{ flex: 1, padding: '20px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
        {/* Upload Section */}
        <div className="glass" style={{ padding: '30px', borderRadius: '32px', border: '1px dashed var(--border)' }}>
          <h3 style={{ fontSize: '1.2rem', fontWeight: 900, marginBottom: '20px' }}>UPLOAD NEW</h3>
          <form onSubmit={async (e) => {
            e.preventDefault();
            const file = e.target.file.files[0];
            const title = e.target.title.value;
            if (!file || !title) return;
            
            setIsLoading(true);
            setStatusMsg("Processing...");
            const formData = new FormData();
            formData.append("student_id", student.id);
            formData.append("title", title);
            formData.append("file", file);
            
            const data = await apiCall("/upload_certificate", "POST", formData);
            if (data.status === "success") {
              showNotification(`Verified: ${data.verification}`, "success");
              // Refresh list
              const certs = await apiCall(`/get_certificates?student_id=${student.id}`);
              setCertificates(certs.certificates || []);
            }
            setIsLoading(false);
          }}>
            <input name="title" type="text" placeholder="Certificate Title (e.g. Google Cloud)" required style={{ width: '100%', padding: '15px', background: 'rgba(255,255,255,0.05)', border: '1px solid var(--border)', borderRadius: '12px', color: '#fff', marginBottom: '15px' }} />
            <input name="file" type="file" accept="image/*" required style={{ marginBottom: '20px', display: 'block' }} />
            <button type="submit" disabled={isLoading} style={{ width: '100%', padding: '18px', background: 'var(--accent)', color: '#000', border: 'none', borderRadius: '12px', fontWeight: 900, cursor: isLoading ? 'not-allowed' : 'pointer', opacity: isLoading ? 0.7 : 1 }}>VERIFY CERTIFICATE</button>
          </form>
        </div>

        {/* List Section */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <h3 style={{ fontSize: '0.8rem', fontWeight: 900, letterSpacing: '2px', opacity: 0.5, marginLeft: '10px' }}>MY CREDENTIALS</h3>
          {certificates.length === 0 ? (
             <div style={{ textAlign: 'center', padding: '40px', opacity: 0.3 }}>No certificates found</div>
          ) : certificates.map(cert => (
            <div key={cert.id} onClick={() => setSelectedCert(cert)} className="glass hud-border" style={{ padding: '20px 25px', borderRadius: '24px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer' }}>
               <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: cert.status === 'Verified' ? 'var(--accent-green)' : 'var(--accent-orange)' }}></div>
                    <span style={{ fontSize: '0.7rem', fontWeight: 900, opacity: 0.6 }}>{cert.status.toUpperCase()}</span>
                  </div>
                  <h4 style={{ margin: '5px 0 0', fontSize: '1.1rem', fontWeight: 800 }}>{cert.title}</h4>
               </div>
               <div style={{ fontSize: '1.5rem', opacity: 0.2 }}>→</div>
            </div>
          ))}
        </div>
      </main>

      {/* Detail Modal */}
      {selectedCert && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.95)', zIndex: 1000, padding: '40px', overflowY: 'auto' }}>
           <button onClick={() => setSelectedCert(null)} style={{ background: 'none', border: 'none', color: '#fff', fontSize: '1rem', fontWeight: 900, cursor: 'pointer', marginBottom: '30px' }}>[ CLOSE ]</button>
           <div style={{ maxWidth: '600px', margin: '0 auto' }}>
              <h2 style={{ fontSize: '2.5rem', fontWeight: 950, letterSpacing: '-1.5px', marginBottom: '10px' }}>{selectedCert.title}</h2>
              <p style={{ opacity: 0.5, fontWeight: 700, marginBottom: '40px' }}>Credential ID: {selectedCert.id}</p>
              
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px', marginBottom: '40px' }}>
                 <div className="glass" style={{ padding: '25px', borderRadius: '24px' }}>
                    <div style={{ fontSize: '0.7rem', fontWeight: 900, opacity: 0.5, marginBottom: '10px' }}>CONFIDENCE</div>
                    <div style={{ fontSize: '2rem', fontWeight: 950, color: 'var(--accent)' }}>{Math.round(selectedCert.confidence_score * 100)}%</div>
                 </div>
                 <div className="glass" style={{ padding: '25px', borderRadius: '24px' }}>
                    <div style={{ fontSize: '0.7rem', fontWeight: 900, opacity: 0.5, marginBottom: '10px' }}>AI_STATUS</div>
                    <div style={{ fontSize: '1.5rem', fontWeight: 950 }}>{selectedCert.status.toUpperCase()}</div>
                 </div>
              </div>

              <div className="glass" style={{ padding: '35px', borderRadius: '40px', background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.05)' }}>
                 <h3 style={{ fontSize: '0.8rem', fontWeight: 900, marginBottom: '25px', letterSpacing: '3px', opacity: 0.6 }}>VERIFICATION LOG</h3>
                 <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
                    {(() => {
                      try {
                        const report = JSON.parse(selectedCert.verification_report.replace(/'/g, '"'));
                        return Object.entries(report).map(([key, val]) => (
                          <div key={key} style={{ display: 'flex', alignItems: 'center', gap: '20px', padding: '15px', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: '16px' }}>
                             <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: val.includes('Mismatch') || val.includes('No') ? 'var(--accent-orange)' : 'var(--accent-green)', boxShadow: `0 0 15px ${val.includes('Mismatch') || val.includes('No') ? 'var(--accent-orange)' : 'var(--accent-green)'}` }}></div>
                             <div style={{ flex: 1 }}>
                                <div style={{ fontSize: '0.65rem', fontWeight: 900, opacity: 0.5, letterSpacing: '1px' }}>{key.toUpperCase()}</div>
                                <div style={{ fontSize: '0.95rem', fontWeight: 700, color: 'var(--text-main)' }}>{val}</div>
                             </div>
                          </div>
                        ));
                      } catch(e) {
                        return <pre style={{ fontSize: '0.8rem', opacity: 0.5 }}>{selectedCert.verification_report}</pre>;
                      }
                    })()}
                 </div>
              </div>

              <div style={{ marginTop: '40px', textAlign: 'center' }}>
                 <a href={`http://localhost:8000/${selectedCert.file_path}`} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)', textDecoration: 'none', fontWeight: 900, fontSize: '0.9rem' }}>VIEW ORIGINAL DOCUMENT ↗</a>
              </div>
           </div>
        </div>
       )}
      <nav style={{ position: 'fixed', bottom: '20px', left: '20px', right: '20px', background: 'rgba(0,0,0,0.8)', backdropFilter: 'blur(20px)', borderRadius: '24px', padding: '10px', display: 'flex', gap: '10px', zIndex: 100, border: '1px solid rgba(255,255,255,0.1)' }}>
         <button onClick={() => setView('menu')} style={{ flex: 1, padding: '15px', background: 'none', border: 'none', color: '#fff', fontWeight: 900, fontSize: '0.7rem', opacity: 0.5 }}>SCAN</button>
         <button onClick={fetchAnalytics} style={{ flex: 1, padding: '15px', background: 'none', border: 'none', color: '#fff', fontWeight: 900, fontSize: '0.7rem', opacity: 0.5 }}>INSIGHTS</button>
         <button onClick={() => setView('achievements')} style={{ flex: 1, padding: '15px', background: 'var(--accent)', border: 'none', color: '#fff', borderRadius: '16px', fontWeight: 900, fontSize: '0.7rem' }}>SKILLS</button>
      </nav>
    </div>
  );






  if (view === "analytics" && analyticsData) return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }} className="animate-fade">
      <Header title="Analytics" subtitle="Detailed Attendance Insights" />
      <main style={{ flex: 1, padding: '20px', display: 'flex', flexDirection: 'column', gap: '20px', paddingBottom: '100px' }}>
        
        {/* Progress Ring Card */}
        <div className="glass hud-border" style={{ padding: '30px', borderRadius: '32px', textAlign: 'center', background: 'var(--surface)' }}>
           <div style={{ position: 'relative', width: '150px', height: '150px', margin: '0 auto 20px' }}>
              <svg width="150" height="150" viewBox="0 0 150 150">
                 <circle cx="75" cy="75" r="65" fill="none" stroke="rgba(255,255,255,0.05)" strokeWidth="12" />
                 <circle cx="75" cy="75" r="65" fill="none" stroke="var(--accent)" strokeWidth="12" 
                         strokeDasharray={408} 
                         strokeDashoffset={408 - (408 * analyticsData.stats.percentage / 100)} 
                         strokeLinecap="round"
                         style={{ transition: 'stroke-dashoffset 1s ease-out' }}
                 />
              </svg>
              <div style={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
                 <div style={{ fontSize: '2rem', fontWeight: 950 }}>{analyticsData.stats.percentage}%</div>
                 <div style={{ fontSize: '0.6rem', fontWeight: 900, opacity: 0.5, letterSpacing: '2px' }}>OVERALL</div>
              </div>
           </div>
           
           <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '15px' }}>
              <div style={{ padding: '15px', background: 'rgba(255,255,255,0.02)', borderRadius: '16px' }}>
                 <div style={{ fontSize: '0.6rem', opacity: 0.5, fontWeight: 900 }}>TOTAL CLASSES</div>
                 <div style={{ fontSize: '1.2rem', fontWeight: 950 }}>{analyticsData.stats.total_classes}</div>
              </div>
              <div style={{ padding: '15px', background: 'rgba(99,102,241,0.1)', borderRadius: '16px' }}>
                 <div style={{ fontSize: '0.6rem', color: 'var(--accent)', fontWeight: 900 }}>ATTENDED</div>
                 <div style={{ fontSize: '1.2rem', fontWeight: 950, color: 'var(--accent)' }}>{analyticsData.stats.attended}</div>
              </div>
           </div>
        </div>

        {/* Profile Info */}
        <div style={{ display: 'flex', gap: '10px' }}>
           {['branch', 'semester', 'section'].map(key => (
             <div key={key} style={{ flex: 1, padding: '12px', background: 'var(--surface)', borderRadius: '12px', border: '1px solid var(--border)', textAlign: 'center' }}>
                <div style={{ fontSize: '0.5rem', opacity: 0.5, fontWeight: 900 }}>{key.toUpperCase()}</div>
                <div style={{ fontWeight: 900, fontSize: '0.9rem' }}>{analyticsData.profile[key] || 'N/A'}</div>
             </div>
           ))}
        </div>

        {/* History List */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
           <h3 style={{ fontSize: '0.75rem', fontWeight: 900, opacity: 0.5, letterSpacing: '2px', marginLeft: '10px' }}>RECENT SESSIONS</h3>
           {analyticsData.history.length === 0 ? (
             <div style={{ textAlign: 'center', padding: '40px', opacity: 0.3 }}>No history found for your profile</div>
           ) : analyticsData.history.map((item, i) => (
             <div key={i} className="glass hud-border" style={{ padding: '20px', borderRadius: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div style={{ flex: 1 }}>
                   <div style={{ fontSize: '0.6rem', fontWeight: 900, background: 'rgba(255,255,255,0.05)', padding: '4px 8px', borderRadius: '4px', width: 'fit-content', marginBottom: '8px' }}>{PrettyNames[item.subject] || item.subject}</div>
                   <div style={{ fontWeight: 800 }}>{item.name}</div>
                   <div style={{ fontSize: '0.65rem', opacity: 0.4 }}>{new Date(item.date).toLocaleDateString()}</div>
                </div>
                <div style={{ 
                  padding: '8px 12px', 
                  borderRadius: '10px', 
                  fontSize: '0.65rem', 
                  fontWeight: 950,
                  background: item.status === 'Present' ? 'rgba(16,185,129,0.1)' : 'rgba(239,68,68,0.1)',
                  color: item.status === 'Present' ? 'var(--accent-green)' : 'var(--error)',
                  border: `1px solid ${item.status === 'Present' ? 'rgba(16,185,129,0.2)' : 'rgba(239,68,68,0.2)'}`
                }}>
                   {item.status.toUpperCase()}
                </div>
             </div>
           ))}
        </div>
      </main>
      
      {/* Navigation Footer */}
      <nav style={{ position: 'fixed', bottom: '20px', left: '20px', right: '20px', background: 'rgba(0,0,0,0.8)', backdropFilter: 'blur(20px)', borderRadius: '24px', padding: '10px', display: 'flex', gap: '10px', zIndex: 100, border: '1px solid rgba(255,255,255,0.1)' }}>
         <button onClick={() => setView('menu')} style={{ flex: 1, padding: '15px', background: 'none', border: 'none', color: '#fff', fontWeight: 900, fontSize: '0.7rem', opacity: 0.5 }}>SCAN</button>
         <button onClick={() => setView('analytics')} style={{ flex: 1, padding: '15px', background: 'var(--accent)', border: 'none', color: '#fff', borderRadius: '16px', fontWeight: 900, fontSize: '0.7rem' }}>INSIGHTS</button>
         <button onClick={() => setView('achievements')} style={{ flex: 1, padding: '15px', background: 'none', border: 'none', color: '#fff', fontWeight: 900, fontSize: '0.7rem', opacity: 0.5 }}>SKILLS</button>
      </nav>
    </div>
  );



  if (view === "scanner") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }} className="animate-fade">
      <Header title="Scanner" subtitle="Point your camera at the QR code" />
      <main style={{ flex: 1, padding: '20px', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
         <div id="reader" style={{ width: '100%', maxWidth: '400px', borderRadius: '24px', overflow: 'hidden' }}></div>
         {scanResult && (
           <div style={{ marginTop: '20px', textAlign: 'center' }}>
             <p style={{ fontWeight: 800 }}>Code Detected: {scanResult}</p>
             <button onClick={() => setView("verify")} disabled={isLoading} style={{ padding: '15px 30px', background: 'var(--accent)', color: '#000', border: 'none', borderRadius: '12px', fontWeight: 900, cursor: isLoading ? 'not-allowed' : 'pointer' }}>PROCEED TO VERIFY</button>
           </div>
         )}
      </main>
      <footer style={{ padding: '20px' }}>
         <button onClick={() => setView("menu")} style={{ width: '100%', padding: '20px', background: 'var(--surface)', color: '#fff', border: '1px solid var(--border)', borderRadius: '16px', fontWeight: 900, cursor: 'pointer' }}>CANCEL</button>
      </footer>
    </div>
  );

  if (view === "verify") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }} className="animate-fade">
      <Header title="Face Verification" subtitle="Take a selfie to confirm attendance" />
      <main style={{ flex: 1, padding: '20px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '20px' }}>
         <div style={{ position: 'relative', width: '100%', maxWidth: '400px' }}>
            <video ref={videoRef} autoPlay playsInline style={{ width: '100%', borderRadius: '24px', background: '#000', border: '4px solid var(--border)', transform: 'scaleX(-1)' }}></video>
            <div style={{ position: 'absolute', top: '20px', right: '20px', padding: '10px 20px', background: 'rgba(0,0,0,0.7)', backdropFilter: 'blur(10px)', borderRadius: '20px', color: verifyTimer < 5 ? 'var(--error)' : '#fff', fontWeight: 900, border: '1px solid rgba(255,255,255,0.1)' }}>
               00:{verifyTimer.toString().padStart(2, '0')}
            </div>
         </div>
          <canvas ref={canvasRef} style={{ display: 'none' }}></canvas>
          {statusMsg.includes('Verified') && (
            <div className="animate-fade" style={{ position: 'fixed', inset: 0, zIndex: 20000, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', background: 'rgba(16,185,129,0.9)', backdropFilter: 'blur(20px)', padding: '20px', textAlign: 'center' }}>
               <div style={{ fontSize: isMobile ? '3rem' : '10rem', color: '#fff', textShadow: '0 0 50px rgba(255,255,255,0.5)', lineHeight: 1, fontWeight: 950 }}>Confirmed</div>
               <div style={{ fontWeight: 950, fontSize: isMobile ? '1rem' : '2rem', color: '#fff', letterSpacing: isMobile ? '2px' : '4px', marginTop: '20px' }}>ATTENDANCE RECORDED</div>
            </div>
          )}
          <div style={{ textAlign: 'center' }}>
            <button onClick={verify} disabled={isLoading} style={{ padding: '20px 40px', background: '#fff', color: '#000', border: 'none', borderRadius: '50px', fontWeight: 900, fontSize: '1.1rem', cursor: isLoading ? 'not-allowed' : 'pointer', boxShadow: '0 20px 40px rgba(255,255,255,0.1)' }}>{isLoading ? 'VERIFYING...' : 'VERIFY IDENTITY'}</button>
            <p style={{ marginTop: '15px', fontSize: '0.75rem', fontWeight: 900, opacity: 0.5, letterSpacing: '2px' }}>IDENTITY VERIFICATION ACTIVE</p>
         </div>
      </main>
      <footer style={{ padding: '20px' }}>
         <button onClick={() => setView("scanner")} style={{ width: '100%', padding: '20px', background: 'var(--surface)', color: '#fff', border: '1px solid var(--border)', borderRadius: '16px', fontWeight: 900, cursor: 'pointer' }}>BACK TO SCANNER</button>
      </footer>
    </div>
  );

  if (view === "menu") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }} className="animate-fade">
      <Header title="IRIS-LLM Student" subtitle={`Authenticated: ${student.name}`} />
      <main style={{ flex: 1, padding: '20px', display: 'flex', flexDirection: 'column', gap: '20px', paddingBottom: '100px' }}>
         {fallbackAlert && (
           <div className="glass hud-border" style={{ padding: '24px', borderRadius: '28px', background: 'rgba(245,158,11,0.14)', border: '1px solid rgba(245,158,11,0.35)' }}>
             <div style={{ fontSize: '0.62rem', fontWeight: 950, letterSpacing: '2px', color: 'var(--accent-orange)', marginBottom: '8px' }}>BACKUP VERIFICATION REQUIRED</div>
             <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 950 }}>AI verification incomplete</h3>
             <p style={{ margin: '8px 0 18px', opacity: 0.75, fontSize: '0.85rem', fontWeight: 700 }}>{fallbackAlert.message}</p>
             <button onClick={() => { setFallbackAlert(null); setView('scanner'); }} style={{ width: '100%', padding: '16px', background: 'var(--accent-orange)', color: '#000', border: 'none', borderRadius: '14px', fontWeight: 950, cursor: 'pointer' }}>SCAN BACKUP QR</button>
           </div>
         )}
         <div onClick={() => setView('scanner')} className="glass hud-border" style={{ padding: '40px 30px', borderRadius: '32px', textAlign: 'center', cursor: 'pointer', background: 'linear-gradient(135deg, var(--accent), #4f46e5)', color: '#fff' }}>

            <h2 style={{ fontSize: '1.5rem', fontWeight: 950, margin: 0 }}>SCAN QR</h2>
            <p style={{ opacity: 0.8, fontWeight: 700, fontSize: '0.8rem' }}>TAP TO START HYBRID QR VERIFICATION</p>
         </div>

         <div onClick={fetchAnalytics} className="glass hud-border" style={{ padding: '30px', borderRadius: '24px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '20px' }}>

            <div style={{ flex: 1 }}>
               <h3 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 900 }}>View Analytics</h3>
               <p style={{ margin: 0, opacity: 0.5, fontSize: '0.75rem', fontWeight: 700 }}>Track your performance and trends</p>
            </div>
            <div style={{ fontSize: '1.5rem', opacity: 0.2 }}>→</div>
         </div>

         <div onClick={() => setView('achievements')} className="glass hud-border" style={{ padding: '30px', borderRadius: '24px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '20px' }}>

            <div style={{ flex: 1 }}>
               <h3 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 900 }}>My Skills</h3>
               <p style={{ margin: 0, opacity: 0.5, fontSize: '0.75rem', fontWeight: 700 }}>Verified certifications and records</p>
            </div>
            <div style={{ fontSize: '1.5rem', opacity: 0.2 }}>→</div>
         </div>
      </main>

      <nav style={{ position: 'fixed', bottom: '20px', left: '20px', right: '20px', background: 'rgba(0,0,0,0.8)', backdropFilter: 'blur(20px)', borderRadius: '24px', padding: '10px', display: 'flex', gap: '10px', zIndex: 100, border: '1px solid rgba(255,255,255,0.1)' }}>
         <button onClick={() => setView('menu')} style={{ flex: 1, padding: '15px', background: 'var(--accent)', border: 'none', color: '#fff', borderRadius: '16px', fontWeight: 900, fontSize: '0.7rem' }}>SCAN</button>
         <button onClick={fetchAnalytics} style={{ flex: 1, padding: '15px', background: 'none', border: 'none', color: '#fff', fontWeight: 900, fontSize: '0.7rem', opacity: 0.5 }}>INSIGHTS</button>
         <button onClick={() => setView('achievements')} style={{ flex: 1, padding: '15px', background: 'none', border: 'none', color: '#fff', fontWeight: 900, fontSize: '0.7rem', opacity: 0.5 }}>SKILLS</button>
      </nav>
    </div>
  );

  return null;
}

export default Student;
