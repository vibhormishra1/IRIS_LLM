import React, { useState, useEffect } from 'react';
import { QRCodeSVG } from 'qrcode.react';

function Teacher() {
  const [qrCodeText, setQrCodeText] = useState("GENERATING_CODE...");
  // --- NEW: State for Manual Override ---
  const [manualStudentId, setManualStudentId] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    const fetchNewCode = async () => {
      try {
        const response = await fetch("http://localhost:8000/generate_code");
        const data = await response.json();
        setQrCodeText(data.code);
      } catch (error) {
        console.error("Error fetching code:", error);
      }
    };

    fetchNewCode();
    const interval = setInterval(() => {
      fetchNewCode();
    }, 300000); 

    return () => clearInterval(interval);
  }, []);

  // --- NEW: Function to submit manual attendance ---
  const handleManualOverride = async () => {
    if (!manualStudentId) {
      alert("Please enter a Student ID first!");
      return;
    }

    setIsSubmitting(true);
    
    // Create the digital envelope
    const formData = new FormData();
    formData.append("student_id", manualStudentId);

    try {
      const response = await fetch("http://localhost:8000/manual_override", {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      
      if (response.ok) {
        alert("✅ Success: " + data.message);
        setManualStudentId(""); // Clear the input field
      } else {
        alert("❌ Error: " + data.message);
      }
    } catch (error) {
      console.error("Connection Error:", error);
      alert("Could not connect to the server.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="app-container" style={{ textAlign: 'center' }}>
      <h1>Teacher Dashboard</h1>
      
      {/* SECTION 1: The Automated AI System */}
      <div style={{ padding: '20px', background: '#f8f9fa', borderRadius: '15px', display: 'inline-block', border: '2px solid #ccc' }}>
        <h2>Automated Check-In</h2>
        <div style={{ padding: '20px', background: 'white', display: 'inline-block', borderRadius: '10px' }}>
          <QRCodeSVG value={qrCodeText} size={250} />
        </div>
        <p style={{ fontSize: '20px', fontWeight: 'bold' }}>Current Code: {qrCodeText}</p>
        <p style={{ color: 'red', fontWeight: 'bold' }}>⏳ This code securely refreshes every 60 seconds.</p>
      </div>

      <br /><br />

      {/* SECTION 2: The Manual Escape Hatch */}
      <div style={{ padding: '20px', background: '#ffebee', borderRadius: '15px', display: 'inline-block', border: '2px solid #ffcdd2', width: '350px' }}>
        <h2 style={{ color: '#c62828' }}>⚠️ Manual Override</h2>
        <p style={{ fontSize: '14px', color: '#555' }}>Use this if a student's phone is dead or AI verification fails.</p>
        
        <input 
          type="number" 
          placeholder="Enter Student ID (e.g. 101)" 
          value={manualStudentId}
          onChange={(e) => setManualStudentId(e.target.value)}
          style={{ padding: '10px', fontSize: '16px', width: '80%', marginBottom: '10px', borderRadius: '5px', border: '1px solid #ccc' }}
        />
        <br />
        <button 
          onClick={handleManualOverride}
          disabled={isSubmitting}
          style={{ padding: '10px 20px', fontSize: '16px', background: isSubmitting ? 'gray' : '#d32f2f', color: 'white', border: 'none', borderRadius: '5px', cursor: 'pointer' }}
        >
          {isSubmitting ? "Saving..." : "Force Mark Present"}
        </button>
      </div>

    </div>
  );
}

export default Teacher;