import React, { useState, useEffect, useCallback } from 'react';
import Student from './Student';
import Teacher from './Teacher';

function App() {
  const [role, setRole] = useState(null);
  const [user, setUser] = useState(null);
  const [view, setView] = useState('gateway');
  const [time, setTime] = useState(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));
  const [isMobile, setIsMobile] = useState(window.innerWidth <= 768);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });
  const [notification, setNotification] = useState(null);

  const showNotification = useCallback((msg, type = "info") => {
    setNotification({ msg: String(msg || "Unknown error"), type });
    setTimeout(() => setNotification(null), 4000);
  }, []);

  useEffect(() => {
    const handleResize = () => setIsMobile(window.innerWidth <= 768);
    const handleMouseMove = (e) => {
      setMousePos({ x: e.clientX, y: e.clientY });
    };

    window.addEventListener('resize', handleResize);
    window.addEventListener('mousemove', handleMouseMove);
    
    const timer = setInterval(() => {
      setTime(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }));
    }, 1000);

    return () => {
      clearInterval(timer);
      window.removeEventListener('resize', handleResize);
      window.removeEventListener('mousemove', handleMouseMove);
    };
  }, []);

  const logout = () => {
    setRole(null);
    setUser(null);
    setView('gateway');
  };

  const StatusBar = () => (
    <div style={{ height: '35px', background: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(10px)', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0 20px', zIndex: 100, fontSize: '0.65rem', fontWeight: 900, letterSpacing: '2px', color: 'var(--accent)' }}>
      <div style={{ display: 'flex', gap: '20px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <div style={{ width: '6px', height: '6px', borderRadius: '50%', background: 'var(--accent)', boxShadow: '0 0 10px var(--accent)' }}></div>
          <span>SYSTEM ACTIVE</span>
        </div>
        <div style={{ opacity: 0.5 }}>HOST: {window.location.hostname}</div>
      </div>
      <div style={{ display: 'flex', gap: '20px', alignItems: 'center' }}>
        <div style={{ display: 'flex', gap: '20px', opacity: 0.7 }}>
          <span>UPTIME: {time}</span>
          <span>SECURE MODE</span>
        </div>
      </div>
    </div>
  );

  const SingleWatermark = () => {
    if (view === 'gateway') return null;
    return (
      <div style={{ 
        position: 'fixed', 
        inset: 0, 
        pointerEvents: 'none', 
        zIndex: 0, 
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        opacity: 0.02, 
        userSelect: 'none',
        overflow: 'hidden'
      }}>
        <div style={{ 
          fontSize: 'min(35vw, 500px)', 
          fontWeight: 950, 
          letterSpacing: '-15px', 
          color: '#fff',
          fontFamily: 'system-ui',
          lineHeight: 1,
          textAlign: 'center'
        }}>IRIS-LLM</div>
      </div>
    );
  };

  const LiquidBackground = () => {
    if (isMobile) return null;
    return (
      <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none', zIndex: 0 }}>
        <div style={{ position: 'absolute', top: mousePos.y - 60, left: mousePos.x - 60, width: '120px', height: '120px', background: 'var(--accent-blue)', borderRadius: '50%', filter: 'blur(50px)', transition: 'top 0.2s ease-out, left 0.2s ease-out', opacity: 0.5 }}></div>
        <div style={{ position: 'absolute', top: mousePos.y - 40, left: mousePos.x - 40, width: '80px', height: '80px', background: 'var(--accent-pink)', borderRadius: '50%', filter: 'blur(60px)', transition: 'top 0.5s ease-out, left 0.5s ease-out', opacity: 0.43 }}></div>
        <div style={{ position: 'absolute', top: mousePos.y - 30, left: mousePos.x - 30, width: '60px', height: '60px', background: 'var(--accent-orange)', borderRadius: '50%', filter: 'blur(70px)', transition: 'top 0.8s ease-out, left 0.8s ease-out', opacity: 0.4 }}></div>
        <div style={{ position: 'absolute', top: mousePos.y - 15, left: mousePos.x - 15, width: '30px', height: '30px', background: 'var(--accent-green)', borderRadius: '50%', filter: 'blur(30px)', transition: 'top 0.4s ease-out, left 0.4s ease-out', opacity: 0.43 }}></div>
      </div>
    );
  };

  const VibrantIsolatedShapes = () => (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none', zIndex: 0 }}>
      <div style={{ position: 'absolute', top: '-100px', left: '10%', width: '350px', height: '350px', background: 'var(--accent)', opacity: 0.26, borderRadius: '50%', animation: 'rotate-slow 50s linear infinite' }}></div>
      <div style={{ position: 'absolute', bottom: '5%', right: '-100px', width: '400px', height: '400px', background: 'var(--accent-pink)', opacity: 0.24, borderRadius: '50%', animation: 'rotate-slow 60s linear reverse infinite' }}></div>
      <div style={{ position: 'absolute', top: '15%', right: '12%', width: '130px', height: '130px', background: 'var(--accent-yellow)', opacity: 0.31, borderRadius: '40px', animation: 'float-subtle 14s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', bottom: '25%', left: '5%', width: '15px', height: '15px', background: 'var(--accent-pink)', borderRadius: '50%', opacity: 0.45, animation: 'shimmer 4s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', bottom: '-40px', left: '18%', width: '100px', height: '300px', background: 'var(--accent-blue)', opacity: 0.26, borderRadius: '35px', animation: 'float-subtle-reverse 18s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', top: '55%', left: '8%', width: '150px', height: '150px', backgroundImage: 'radial-gradient(rgba(255,255,255,0.18) 2px, transparent 2px)', backgroundSize: '30px 30px', animation: 'shimmer 9s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', top: '10%', left: '42%', width: '120px', height: '120px', backgroundImage: 'radial-gradient(var(--accent-yellow) 2px, transparent 2px)', backgroundSize: '20px 20px', opacity: 0.26, animation: 'shimmer 11s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', bottom: '40%', right: '5%', width: '100px', height: '100px', backgroundImage: 'radial-gradient(var(--accent-blue) 2px, transparent 2px)', backgroundSize: '25px 25px', opacity: 0.24, animation: 'shimmer 13s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', bottom: '15%', left: '8%', width: '60px', height: '60px', border: '8px solid var(--accent-green)', borderRadius: '12px', opacity: 0.36, animation: 'float-subtle 16s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', top: '42%', left: '-30px', width: '230px', height: '20px', background: 'var(--accent-green)', opacity: 0.43, borderRadius: '10px', animation: 'float-subtle 12s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', top: '5%', right: '35%', width: '18px', height: '18px', background: 'var(--accent-pink)', borderRadius: '50%', opacity: 0.5, animation: 'shimmer 7s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', top: '30%', left: '30%', width: '40px', height: '6px', background: 'var(--accent-blue)', opacity: 0.36, borderRadius: '3px', animation: 'float-subtle 15s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', bottom: '8%', right: '25%', width: '80px', height: '12px', background: 'var(--accent-yellow)', opacity: 0.31, borderRadius: '6px', animation: 'float-subtle-reverse 13s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', top: '65%', right: '18%', width: '50px', height: '50px', border: '5px solid var(--accent-pink)', borderRadius: '50%', opacity: 0.29, animation: 'shimmer 10s ease-in-out infinite' }}></div>
      <div style={{ position: 'absolute', top: '20%', left: '15%', width: '25px', height: '25px', background: 'var(--accent-orange)', opacity: 0.43, borderRadius: '4px', animation: 'rotate-slow 10s linear infinite' }}></div>
    </div>
  );

  const NotificationBanner = () => notification ? (
    <div style={{ 
      position: 'fixed', 
      top: isMobile ? '20px' : '40px', 
      left: '50%', 
      transform: 'translateX(-50%)',
      zIndex: 10001, 
      pointerEvents: 'none',
      width: isMobile ? '90%' : 'auto',
      maxWidth: isMobile ? '350px' : '600px'
    }} className="notification-hud">
       <div style={{ 
         background: notification.type === 'success' ? 'rgba(16,185,129,0.95)' : notification.type === 'error' ? 'rgba(239,68,68,0.95)' : 'rgba(99,102,241,0.95)', 
         backdropFilter: 'blur(30px)', 
         padding: isMobile ? '15px 25px' : '25px 60px', 
         borderRadius: isMobile ? '20px' : '30px', 
         border: `2px solid #fff`,
         boxShadow: notification.type === 'success' ? '0 0 80px rgba(16,185,129,0.4)' : '0 0 80px rgba(239,68,68,0.4)',
         display: 'flex', 
         flexDirection: 'column',
         alignItems: 'center', 
         gap: '4px' 
       }}>
          <div style={{ fontSize: isMobile ? '0.6rem' : '0.7rem', fontWeight: 900, letterSpacing: '4px', color: 'rgba(255,255,255,0.7)', textTransform: 'uppercase' }}>
            {notification.type === 'success' ? 'Verified' : 'Alert'}
          </div>
          <div style={{ fontWeight: 950, fontSize: isMobile ? '0.9rem' : '1.4rem', letterSpacing: '0.5px', color: '#fff', textAlign: 'center', lineHeight: 1.2, width: '100%', wordBreak: 'break-word' }}>
            {notification.msg.toUpperCase()}
          </div>
       </div>
    </div>
  ) : null;

  return (
    <div style={{ position: 'relative', width: '100%', minHeight: '100vh', overflow: 'hidden' }}>
      <StatusBar />
      <LiquidBackground />
      <VibrantIsolatedShapes />
      <SingleWatermark />
      <NotificationBanner />
      
      {(view === 'active_module' || view === 'attendance' || view === 'achievements') && (
        <div className="animate-fade" style={{ flex: 1, zIndex: 1, display: 'flex', flexDirection: 'column' }}>
           {role === 'student' ? (
             <Student mode={view === 'achievements' ? 'achievements' : 'module_only'} user={user} onBack={() => setView('dashboard')} showNotification={showNotification} />
           ) : (
             <Teacher mode="module_only" user={user} onBack={() => setView('dashboard')} showNotification={showNotification} />
           )}
        </div>
      )}
      
      {view === 'gateway' && (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '40px', zIndex: 1 }} className="animate-fade">
          <div style={{ textAlign: 'center', maxWidth: '850px', width: '100%' }}>
            <h1 style={{ fontSize: isMobile ? 'clamp(3.5rem, 15vw, 5.5rem)' : '8.5rem', fontWeight: 950, letterSpacing: isMobile ? '-1px' : '-2px', marginBottom: '10px', color: 'var(--text-main)', lineHeight: 0.8 }}>IRIS-LLM</h1>
            <p style={{ color: 'var(--text-main)', fontSize: isMobile ? '0.7rem' : '1.1rem', fontWeight: 900, letterSpacing: isMobile ? '4px' : '8px', marginBottom: '60px', opacity: 0.9 }}>INTELLIGENT RECOGNITION SYSTEM</p>
            
            <div style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', gap: '25px', width: '100%', justifyContent: 'center' }}>
              <button onClick={() => { setRole('student'); setView('login'); }} className="glass" style={{ padding: '25px 50px', borderRadius: '24px', border: '1px solid var(--border)', color: 'var(--text-main)', fontSize: '1rem', fontWeight: 900, cursor: 'pointer', background: 'var(--surface)', boxShadow: 'var(--glass-shadow)' }}>STUDENT ACCESS</button>
              <button onClick={() => { setRole('faculty'); setView('login'); }} className="glass" style={{ padding: '25px 50px', borderRadius: '24px', border: '1px solid var(--border)', color: 'var(--text-main)', fontSize: '1rem', fontWeight: 900, cursor: 'pointer', background: 'var(--surface)', boxShadow: 'var(--glass-shadow)' }}>FACULTY ACCESS</button>
            </div>
          </div>
        </div>
      )}

      {view === 'login' && (
        <div className="animate-fade" style={{ flex: 1, zIndex: 1 }}>
          {role === 'student' ? (
            <Student mode="login_only" onLogin={(u) => { setUser(u); setView('dashboard'); }} onBack={() => setView('gateway')} showNotification={showNotification} />
          ) : (
            <Teacher mode="login_only" onLogin={(u) => { setUser(u); setView('dashboard'); }} onBack={() => setView('gateway')} showNotification={showNotification} />
          )}
        </div>
      )}

      {view === 'dashboard' && (
        <div className="animate-fade" style={{ maxWidth: '1200px', width: '100%', margin: '0 auto', flex: 1, display: 'flex', flexDirection: 'column', zIndex: 1 }}>
          <header style={{ padding: isMobile ? '40px 30px 20px' : '60px 30px 40px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <div>
                <h2 style={{ fontSize: isMobile ? '2.5rem' : '4rem', fontWeight: 950, margin: 0, letterSpacing: '-3px', lineHeight: 1 }}>Hi, {user.name.split(' ')[0]}!</h2>
                <div style={{ display: 'flex', gap: '10px', marginTop: '15px' }}>
                   <div style={{ width: '40px', height: '8px', background: 'var(--accent)', borderRadius: '2px' }}></div>
                   <div style={{ width: '15px', height: '8px', background: 'var(--accent-pink)', borderRadius: '2px' }}></div>
                </div>
              </div>
              <button onClick={logout} style={{ padding: '15px 30px', borderRadius: '24px', background: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--text-main)', fontWeight: 950, cursor: 'pointer', fontSize: '0.8rem', letterSpacing: '1px' }}>LOGOUT</button>
            </div>
          </header>

          <main style={{ flex: 1, padding: isMobile ? '10px 20px' : '20px 30px' }}>
            <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr' : 'repeat(3, 1fr)', gap: isMobile ? '15px' : '30px' }}>
              {(role === 'student' ? [
                { id: 'attendance', name: 'Take Attendance', active: true, color: 'var(--accent)' },
                { id: 'achievements', name: 'My Certificates', active: true, color: 'var(--accent-orange)' },
                { id: 'grades', name: 'My Grades', active: false, color: 'var(--accent-pink)' },
                { id: 'schedule', name: 'Class Schedule', active: false, color: 'var(--accent-yellow)' },
                { id: 'library', name: 'Digital Library', active: false, color: 'var(--accent-blue)' },
                { id: 'fees', name: 'Fee Status', active: false, color: 'var(--accent-green)' },
                { id: 'profile', name: 'Settings', active: false, color: 'var(--accent-pink)' }
              ] : [
                { id: 'attendance', name: 'Class Manager', active: true, color: 'var(--accent)' },
                { id: 'analytics', name: 'Class Insights', active: false, color: 'var(--accent-pink)' },
                { id: 'schedule', name: 'My Schedule', active: false, color: 'var(--accent-yellow)' },
                { id: 'registry', name: 'Student List', active: false, color: 'var(--accent-blue)' },
                { id: 'profile', name: 'Settings', active: false, color: 'var(--accent-pink)' }
              ]).map(mod => (
                <div 
                  key={mod.id}
                  onClick={() => mod.active && setView(mod.id)}
                  className="glass hud-border"
                  style={{ 
                    aspectRatio: '1.2/1',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'flex-start',
                    justifyContent: 'space-between',
                    padding: '30px',
                    borderRadius: '48px',
                    opacity: mod.active ? 1 : 0.25,
                    cursor: mod.active ? 'pointer' : 'not-allowed',
                    overflow: 'hidden',
                    position: 'relative',
                    background: 'var(--glass)',
                    color: 'var(--text-main)',
                    border: '1px solid var(--border)',
                    boxShadow: 'var(--glass-shadow)'
                  }}>
                  <div style={{ position: 'absolute', top: '20px', right: '20px', width: '15px', height: '15px', background: mod.active ? mod.color : 'transparent', borderRadius: '50%' }}></div>
                  <div style={{ width: '50px', height: '10px', background: mod.active ? mod.color : 'var(--border)', borderRadius: '3px' }}></div>
                  <div style={{ fontWeight: 950, fontSize: '1.2rem', letterSpacing: '-0.5px' }}>{mod.name.toUpperCase()}</div>
                </div>
              ))}
            </div>
          </main>
        </div>
      )}

      <footer style={{ padding: '30px 40px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', opacity: 0.4, position: 'relative', zIndex: 10 }}>
        <div style={{ fontSize: '0.6rem', fontWeight: 900, letterSpacing: '2px' }}>© 2026 IRIS-LLM INTELLIGENT SYSTEMS</div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '15px' }}>
            <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: 'var(--accent-green)', boxShadow: '0 0 10px var(--accent-green)' }}></div>
            <div style={{ fontSize: '0.65rem', fontWeight: 950, letterSpacing: '1px' }}>SECURITY ACTIVE</div>
        </div>
      </footer>
    </div>
  );
}

export default App;
