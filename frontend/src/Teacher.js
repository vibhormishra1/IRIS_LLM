import React, { useState, useEffect, useCallback } from "react";
import { QRCodeSVG } from "qrcode.react";

const API_BASE = `http://${window.location.hostname}:8000`;

function Teacher({ onBack, mode, onLogin, user: passedUser, showNotification }) {
  const [modeState, setModeState] = useState(mode === "module_only" ? "menu" : "auth");
  const [authMode, setAuthMode] = useState("login");
  const [teacher, setTeacher] = useState(passedUser || null);
  const [isLoading, setIsLoading] = useState(false);
  const [activeClass, setActiveClass] = useState(null);
  const [qrCode, setQrCode] = useState("");
  const [attendance, setAttendance] = useState([]);
  const [pastClasses, setPastClasses] = useState([]);
  const [timeLeft, setTimeLeft] = useState(30);
  const [qrTtl, setQrTtl] = useState(30);
  const [hybridStatus, setHybridStatus] = useState(null);
  const [hybridInsight, setHybridInsight] = useState(null);
  const [isMobile, setIsMobile] = useState(window.innerWidth <= 768);

  useEffect(() => {
    const handleResize = () => setIsMobile(window.innerWidth <= 768);
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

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

  const handleAuth = async (e) => {
    e.preventDefault();
    const email = e.target.email.value;
    const password = e.target.password.value;
    const name = e.target.name?.value;
    if (authMode === "register" && !email.endsWith("@faculty.com")) {
      showNotification("Registration Denied: Please use your @faculty.com faculty email.", "error");
      return;
    }
    setIsLoading(true);
    const formData = new FormData();
    formData.append("email", email);
    formData.append("password", password);
    if (name) formData.append("name", name);
    const data = await apiCall(authMode === "login" ? "/teacher_login" : "/register_teacher", "POST", formData);
    if (data.status === "success") {
      if (authMode === "login") {
        const loggedInUser = { id: data.teacher_id, name: data.name };
        setTeacher(loggedInUser);
        onLogin(loggedInUser);
      } else {
        showNotification("Registration successful. Please log in.", "success");
        setAuthMode("login");
      }
    } else { showNotification(data.message, "error"); }
    setIsLoading(false);
  };

  const startClass = async (e) => {
    e.preventDefault();
    const branch = e.target.branch.value;
    const semester = e.target.semester.value;
    const section = e.target.section.value;
    const subject = e.target.subject.value;
    
    // Generate a display name from the metadata
    const generatedName = `${subject} (${branch} - S${semester}${section})`;

    setIsLoading(true);
    const formData = new FormData();
    formData.append("teacher_id", teacher.id);
    formData.append("class_name", generatedName);
    formData.append("branch", branch);
    formData.append("semester", semester);
    formData.append("section", section);
    formData.append("subject", subject);

    const data = await apiCall("/start_class", "POST", formData);
    if (data.status === "success") {
      setActiveClass({ id: data.class_id, name: generatedName });
      setQrCode(data.code);
      setQrTtl(data.qr_ttl || 30);
      setTimeLeft(data.qr_ttl || 30);
      setModeState("active_class");
    } else {
      showNotification(data.message || "Failed to start session. Check backend logs.", "error");
    }
    setIsLoading(false);
  };

  const fetchHistory = useCallback(async () => {
    if (!teacher) return;
    const data = await apiCall(`/get_teacher_classes?teacher_id=${teacher.id}`);
    if (data.classes) setPastClasses(data.classes);
  }, [teacher, apiCall]);

  useEffect(() => {
    if (modeState === "menu") fetchHistory();
  }, [modeState, fetchHistory]);

  useEffect(() => {
    if (modeState !== "active_class") return;
    
    const timer = setInterval(() => {
      setTimeLeft(prev => {
        if (prev <= 1) {
          // Trigger refresh
          const refresh = async () => {
            const [attData, qrData] = await Promise.all([
              apiCall("/get_attendance"),
              apiCall("/generate_code")
            ]);
            if (attData.logs) setAttendance(attData.logs);
            if (qrData.code) {
              setQrCode(qrData.code);
              setQrTtl(qrData.ttl || 30);
            }
          };
          refresh();
          return qrTtl || 30;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, [modeState, apiCall, qrTtl]);

  const refreshHybridStatus = useCallback(async () => {
    if (!activeClass) return;
    const [status, insight] = await Promise.all([
      apiCall(`/hybrid_status?class_id=${activeClass.id}`),
      apiCall(`/hybrid_insight?class_id=${activeClass.id}`)
    ]);
    if (status.status === "success") setHybridStatus(status);
    if (insight.status === "success") setHybridInsight(insight);
  }, [activeClass, apiCall]);

  useEffect(() => {
    if (modeState !== "active_class" || !activeClass) return;
    refreshHybridStatus();
    const wsProtocol = window.location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${wsProtocol}://${window.location.hostname}:8000/ws/class/${activeClass.id}`);
    socket.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.type === "QR_VERIFIED") {
          showNotification(`Fallback verified: ${payload.student_id}`, "success");
        }
        refreshHybridStatus();
      } catch (err) {
        console.warn("Hybrid websocket parse failed", err);
      }
    };
    return () => socket.close();
  }, [modeState, activeClass, refreshHybridStatus, showNotification]);

  const triggerFallback = async () => {
    if (!activeClass) return;
    const formData = new FormData();
    formData.append("class_id", activeClass.id);
    const data = await apiCall("/trigger_fallback", "POST", formData);
    if (data.status === "success") {
      showNotification(`Fallback sent to ${data.students.length} students`, "success");
      refreshHybridStatus();
    } else {
      showNotification(data.message || "Fallback trigger failed", "error");
    }
  };

  const Header = ({ title, subtitle }) => (
    <div style={{ padding: '30px', paddingBottom: '20px' }}>
       <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
         <button onClick={onBack} style={{ background: 'none', border: 'none', color: 'var(--accent)', fontWeight: 600, fontSize: '0.9rem', padding: 0, cursor: 'pointer' }}>← Back</button>
         <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--accent)' }}></div>
       </div>
       <h2 style={{ fontSize: '1.8rem', fontWeight: 800, margin: 0 }}>{title}</h2>
       <p style={{ color: 'var(--text-muted)', fontWeight: 500, fontSize: '0.85rem', margin: '4px 0 0' }}>{subtitle}</p>
    </div>
  );

  if (modeState === "auth") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', padding: '40px', alignItems: 'center', justifyContent: 'center' }} className="animate-fade">
      {isLoading && <div style={{ position: 'fixed', inset: 0, background: 'rgba(5,5,5,0.9)', zIndex: 100, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}><div style={{ width: '30px', height: '30px', border: '3px solid #111', borderTop: '3px solid var(--accent)', borderRadius: '50%', animation: 'spin 1s linear infinite' }}></div></div>}
      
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
        <h1 style={{ fontSize: isMobile ? '2.5rem' : '2.8rem', fontWeight: 950, marginBottom: '8px', letterSpacing: '-1.5px', lineHeight: 1 }}>Faculty Portal</h1>
        <p style={{ color: 'var(--text-muted)', marginBottom: '40px', fontWeight: 600, fontSize: '0.95rem' }}>Sign in with your faculty credentials</p>
        
        <form onSubmit={handleAuth}>
          {authMode === "register" && <input name="name" placeholder="Full Name" required style={{ width: "100%", padding: "20px", marginBottom: "15px", borderRadius: "16px", background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text-main)", fontSize: "1.1rem" }} />}
          <input name="email" type="email" placeholder="Faculty Email (@faculty.com)" required style={{ width: "100%", padding: "20px", marginBottom: "15px", borderRadius: "16px", background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text-main)", fontSize: "1.1rem" }} />
          <input name="password" type="password" placeholder="Password" required style={{ width: "100%", padding: "20px", marginBottom: "30px", borderRadius: "16px", background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text-main)", fontSize: "1.1rem" }} />
          <button type="submit" disabled={isLoading} style={{ width: "100%", padding: "20px", background: "var(--accent)", color: "#fff", border: "none", borderRadius: "16px", fontWeight: 900, fontSize: '1rem', cursor: isLoading ? 'not-allowed' : 'pointer', opacity: isLoading ? 0.7 : 1 }}>{authMode === "login" ? "SIGN IN" : "REGISTER"}</button>
        </form>
        
        <p onClick={() => setAuthMode(authMode === "login" ? "register" : "login")} style={{ marginTop: "30px", color: "var(--text-muted)", cursor: "pointer", fontSize: "0.85rem", textAlign: 'center', fontWeight: 700 }}>{authMode === "login" ? "Need an account? Sign up" : "Already have an account? Log in"}</p>
        <button onClick={onBack} style={{ marginTop: "40px", background: "none", border: "none", color: "var(--text-muted)", cursor: "pointer", fontSize: "0.85rem", fontWeight: 800, letterSpacing: '1px' }}>← BACK TO GATEWAY</button>
      </div>
    </div>
  );

  if (modeState === "active_class") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }} className="animate-fade">
      <Header title={activeClass.name} subtitle="Class Control Center" />
      
      <main style={{ flex: 1, padding: isMobile ? '10px' : '20px', display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1.5fr', gap: isMobile ? '15px' : '25px' }}>
        {/* QR Section */}
        <div className="glass hud-border" style={{ padding: isMobile ? '25px 15px' : '40px', borderRadius: '40px', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
          <div style={{ background: '#fff', padding: '20px', borderRadius: '24px', boxShadow: '0 0 50px rgba(255,255,255,0.1)' }}>
            <QRCodeSVG value={qrCode} size={isMobile ? 200 : 280} level="H" includeMargin={true} />
          </div>
          <div style={{ marginTop: '30px' }}>
             <div style={{ fontSize: '0.7rem', fontWeight: 900, letterSpacing: '4px', opacity: 0.5, marginBottom: '10px' }}>EXPIRES IN: {timeLeft}s</div>
             <div style={{ width: '100px', height: '4px', background: 'rgba(255,255,255,0.05)', borderRadius: '2px', margin: '0 auto 15px', position: 'relative', overflow: 'hidden' }}>
                <div style={{ position: 'absolute', top: 0, left: 0, height: '100%', background: 'var(--accent)', width: `${(timeLeft/(qrTtl || 30))*100}%`, transition: 'width 1s linear' }}></div>
             </div>
             <div style={{ fontSize: '0.65rem', fontWeight: 900, letterSpacing: '2px', color: 'var(--accent)', maxWidth: '280px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>SIGNED HYBRID QR</div>
          </div>
          <div style={{ width: '100%', marginTop: '24px', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
            <button onClick={triggerFallback} style={{ padding: '14px', background: 'rgba(245,158,11,0.14)', color: 'var(--accent-orange)', border: '1px solid rgba(245,158,11,0.35)', borderRadius: '14px', fontWeight: 950, fontSize: '0.7rem', cursor: 'pointer' }}>SEND FALLBACK</button>
            <button onClick={refreshHybridStatus} style={{ padding: '14px', background: 'rgba(99,102,241,0.14)', color: 'var(--accent)', border: '1px solid rgba(99,102,241,0.35)', borderRadius: '14px', fontWeight: 950, fontSize: '0.7rem', cursor: 'pointer' }}>REFRESH AI</button>
          </div>
          {hybridStatus && (
            <div style={{ width: '100%', marginTop: '18px', display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px' }}>
              {[
                ['AI HIGH', hybridStatus.high_confidence_count],
                ['LOW', hybridStatus.low_confidence_count],
                ['QR', hybridStatus.qr_verified_count]
              ].map(([label, value]) => (
                <div key={label} style={{ padding: '12px 8px', background: 'rgba(255,255,255,0.04)', borderRadius: '14px', border: '1px solid var(--border)' }}>
                  <div style={{ fontSize: '0.5rem', opacity: 0.5, fontWeight: 950 }}>{label}</div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 950 }}>{value || 0}</div>
                </div>
              ))}
            </div>
          )}
          {hybridInsight?.ai_insight && (
            <div style={{ width: '100%', marginTop: '14px', textAlign: 'left', padding: '16px', background: 'rgba(255,255,255,0.035)', border: '1px solid var(--border)', borderRadius: '18px' }}>
              <div style={{ fontSize: '0.55rem', fontWeight: 950, letterSpacing: '2px', opacity: 0.5, marginBottom: '8px' }}>IRIS-LLM AI SUMMARY</div>
              <div style={{ fontSize: '0.78rem', lineHeight: 1.45, fontWeight: 700 }}>{hybridInsight.ai_insight.summary}</div>
              <div style={{ marginTop: '8px', color: 'var(--accent)', fontSize: '0.72rem', fontWeight: 900 }}>{hybridInsight.ai_insight.recommendation}</div>
            </div>
          )}
        </div>

        {/* Live Logs */}
        <div className="glass" style={{ borderRadius: '40px', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          <div style={{ padding: '25px', borderBottom: '1px solid var(--border)', background: 'rgba(255,255,255,0.02)' }}>
            <h3 style={{ margin: 0, fontSize: '0.9rem', fontWeight: 900, letterSpacing: '2px' }}>LIVE ATTENDANCE ({attendance.length})</h3>
          </div>
          <div style={{ flex: 1, overflowY: 'auto', padding: '15px' }}>
            {attendance.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '60px', opacity: 0.3, fontWeight: 700 }}>WAITING FOR CONNECTIONS...</div>
            ) : attendance.map((log, i) => (
              <div key={i} className="animate-fade" style={{ display: 'flex', justifyContent: 'space-between', padding: '15px 20px', background: 'var(--surface)', borderLeft: '4px solid var(--accent)', borderRadius: '16px', marginBottom: '10px', alignItems: 'center' }}>
                <div>
                   <div style={{ fontWeight: 900, fontSize: '1rem' }}>{log.student_id}</div>
                   <div style={{ fontSize: '0.7rem', opacity: 0.5 }}>{new Date(log.timestamp).toLocaleTimeString()}</div>
                </div>
                <div style={{ fontSize: '0.75rem', fontWeight: 950, color: log.status.includes('Present') ? 'var(--accent-green)' : 'var(--accent-orange)' }}>
                   {log.status.toUpperCase()}
                </div>
              </div>
            ))}
          </div>
          <footer style={{ padding: '20px', borderTop: '1px solid var(--border)' }}>
             <button 
               onClick={async (e) => {
                 e.currentTarget.disabled = true;
                 e.currentTarget.textContent = "FINALIZING...";
                 setIsLoading(true);
                 await apiCall("/end_class", "POST");
                 setIsLoading(false);
                 setModeState('menu'); 
                 setActiveClass(null); 
               }} 
               disabled={isLoading} 
               style={{ width: '100%', padding: '18px', background: 'rgba(255,255,255,0.05)', color: 'var(--error)', border: '1px solid var(--border)', borderRadius: '12px', fontWeight: 900, cursor: isLoading ? 'not-allowed' : 'pointer', transition: 'all 0.2s' }}
             >
               {isLoading ? 'FINALIZING...' : 'FINALIZE CLASS'}
             </button>
          </footer>
        </div>
      </main>
    </div>
  );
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

  if (modeState === "menu") return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }} className="animate-fade">
      <Header title="Faculty Hub" subtitle={`Institutional Access: Prof. ${teacher.name.split(' ')[0]}`} />
      <main style={{ flex: 1, padding: isMobile ? '10px' : '20px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
        <div className="glass hud-border" style={{ padding: isMobile ? '30px 20px' : '40px', borderRadius: '40px', border: '1px dashed var(--border)' }}>
          <h3 style={{ fontSize: '1.2rem', fontWeight: 900, marginBottom: '25px', letterSpacing: '1px' }}>LAUNCH SESSION</h3>
          <form onSubmit={startClass}>
            <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr', gap: '15px', marginBottom: '25px' }}>
               <select name="branch" required style={{ padding: '18px', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: '12px', color: '#fff', fontWeight: 600 }}>
                  <option value="">Select Branch</option>
                  <option value="CSE">Computer Science</option>
                  <option value="ECE">Electronics</option>
                  <option value="ME">Mechanical</option>
                  <option value="CE">Civil</option>
                  <option value="IT">Information Tech</option>
               </select>
               <select name="semester" required style={{ padding: '18px', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: '12px', color: '#fff', fontWeight: 600 }}>
                  <option value="">Select Semester</option>
                  {[1,2,3,4,5,6,7,8].map(s => <option key={s} value={s}>Semester {s}</option>)}
               </select>
               <select name="section" required style={{ padding: '18px', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: '12px', color: '#fff', fontWeight: 600 }}>
                  <option value="">Select Section</option>
                  {['A','B','C','D'].map(s => <option key={s} value={s}>Section {s}</option>)}
               </select>
               <select name="subject" required style={{ padding: '18px', background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: '12px', color: '#fff', fontWeight: 600 }}>
                  <option value="">Select Subject</option>
                  <option value="AI_ML">AI & Machine Learning</option>
                  <option value="DATA_MINING">Data Mining</option>
                  <option value="NETWORK_SEC">Network Security</option>
                  <option value="SOFT_ENG">Software Engineering</option>
                  <option value="OS">Operating Systems</option>
               </select>
            </div>

            <button type="submit" disabled={isLoading} style={{ width: "100%", padding: "20px", background: "var(--accent)", color: "#fff", border: "none", borderRadius: "16px", fontWeight: 900, fontSize: '1rem', cursor: isLoading ? 'not-allowed' : 'pointer', boxShadow: '0 10px 30px rgba(99, 102, 241, 0.3)' }}>{isLoading ? 'LAUNCHING...' : 'START SESSION'}</button>
          </form>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
           <h3 style={{ fontSize: '0.75rem', fontWeight: 900, opacity: 0.5, letterSpacing: '2px', marginLeft: '10px' }}>SESSION HISTORY</h3>
           
           <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr', gap: '20px' }}>
             {pastClasses.length === 0 ? (
               <div style={{ gridColumn: '1/-1', textAlign: 'center', padding: '40px', opacity: 0.2, fontWeight: 700 }}>NO PAST DATA IN CURRENT CACHE</div>
             ) : pastClasses.map(cls => (
               <div key={cls.id} className="glass hud-border" style={{ padding: '25px', borderRadius: '24px', display: 'flex', flexDirection: 'column', gap: '15px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                    <div style={{ fontSize: '0.6rem', fontWeight: 900, background: 'var(--accent)', color: '#000', padding: '4px 10px', borderRadius: '4px' }}>{PrettyNames[cls.subject] || cls.subject || 'Unknown Subject'}</div>
                    <div style={{ fontSize: '0.65rem', opacity: 0.5 }}>{new Date(cls.start_time).toLocaleDateString()}</div>
                  </div>
                  <div style={{ fontWeight: 950, fontSize: '1.2rem' }}>{PrettyNames[cls.branch] || cls.branch} S{cls.semester}{cls.section}</div>
                  <div style={{ display: 'flex', gap: '10px' }}>
                     <div style={{ flex: 1, padding: '10px', background: 'rgba(255,255,255,0.03)', borderRadius: '12px', textAlign: 'center' }}>
                        <div style={{ fontSize: '0.55rem', opacity: 0.5, fontWeight: 900 }}>SECTION</div>
                        <div style={{ fontWeight: 900 }}>{cls.section}</div>
                     </div>
                     <div style={{ flex: 1, padding: '10px', background: 'rgba(255,255,255,0.03)', borderRadius: '12px', textAlign: 'center' }}>
                        <div style={{ fontSize: '0.55rem', opacity: 0.5, fontWeight: 900 }}>SEM</div>
                        <div style={{ fontWeight: 900 }}>{cls.semester}</div>
                     </div>
                     <div style={{ flex: 1.5, padding: '10px', background: 'rgba(99,102,241,0.1)', border: '1px solid rgba(99,102,241,0.2)', borderRadius: '12px', textAlign: 'center' }}>
                        <div style={{ fontSize: '0.55rem', opacity: 0.5, fontWeight: 900, color: 'var(--accent)' }}>ATTENDANCE</div>
                        <div style={{ fontWeight: 950, fontSize: '1.1rem', color: 'var(--accent)' }}>{cls.student_count || 0}</div>
                     </div>
                  </div>
               </div>
             ))}
           </div>
        </div>
      </main>
      <footer style={{ padding: '20px' }}>
         <button onClick={onBack} style={{ width: '100%', padding: '20px', background: 'var(--surface)', color: 'var(--error)', border: '1px solid var(--border)', borderRadius: '16px', fontWeight: 900, cursor: 'pointer' }}>LOGOUT</button>
      </footer>
    </div>
  );

  return null;
}

export default Teacher;
