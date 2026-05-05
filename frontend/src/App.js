import React from 'react';
import { BrowserRouter as Router, Routes, Route, useNavigate } from 'react-router-dom';
import Teacher from './Teacher';
import Student from './Student';
import './index.css'; // Make sure your nice CSS is imported!

// --- THE LANDING PAGE COMPONENT ---
function LandingPage() {
  const navigate = useNavigate();

  return (
    <div className="app-container" style={{ textAlign: 'center' }}>
      <h1>🏫 AI Attendance System</h1>
      <p style={{ color: '#555', marginBottom: '30px' }}>Please select your portal to continue.</p>
      
      <div style={{ display: 'flex', flexDirection: 'column', gap: '15px', alignItems: 'center' }}>
        <button 
          onClick={() => navigate('/teacher')} 
          style={{ padding: '15px 30px', fontSize: '18px', background: '#3b82f6', color: 'white', border: 'none', borderRadius: '8px', cursor: 'pointer', width: '250px' }}
        >
          👨‍🏫 Teacher Portal
        </button>
        
        <button 
          onClick={() => navigate('/student')} 
          style={{ padding: '15px 30px', fontSize: '18px', background: '#10b981', color: 'white', border: 'none', borderRadius: '8px', cursor: 'pointer', width: '250px' }}
        >
          🎓 Student Portal
        </button>
      </div>
    </div>
  );
}

// --- THE ROUTER (TRAFFIC COP) ---
function App() {
  return (
    <Router>
      <Routes>
        {/* The Default Home Page */}
        <Route path="/" element={<LandingPage />} />
        
        {/* The Teacher Route */}
        <Route path="/teacher" element={<Teacher />} />
        
        {/* The Student Route */}
        <Route path="/student" element={<Student />} />
      </Routes>
    </Router>
  );
}

export default App;