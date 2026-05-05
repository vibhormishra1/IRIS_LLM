import React, { useState, useRef, useEffect } from 'react';
import { Html5QrcodeScanner } from 'html5-qrcode';

function Student() {
  const [scanResult, setScanResult] = useState(null);
  const [capturedPhoto, setCapturedPhoto] = useState(null);
  const [isSending, setIsSending] = useState(false);
  
  // --- NEW: Timer State ---
  const [countdown, setCountdown] = useState(10); 
  
  const videoRef = useRef(null);
  const canvasRef = useRef(null);

  // --- PART 1: The QR Scanner ---
  useEffect(() => {
    if (!scanResult) {
      const scanner = new Html5QrcodeScanner('reader', {
        qrbox: { width: 250, height: 250 },
        fps: 5,
      });

      scanner.render(
        (result) => {
          setScanResult(result); 
          scanner.clear(); 
        },
        (error) => { /* Ignore errors while scanning */ }
      );

      return () => {
        scanner.clear().catch(e => console.error(e));
      };
    }
  }, [scanResult]);

  // --- PART 2: The Front Camera (Selfie Mode) ---
  useEffect(() => {
    if (scanResult && !capturedPhoto) {
      startFrontCamera();
    }
  }, [scanResult, capturedPhoto]);

  const startFrontCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ 
        video: { facingMode: "user" } 
      });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
    } catch (err) {
      console.error("Error accessing front camera:", err);
    }
  };

  // --- NEW: THE ANTI-CHEAT TIMER LOGIC ---
  useEffect(() => {
    let timer;
    // If a code is scanned, no photo is taken yet, and we still have time:
    if (scanResult && !capturedPhoto && countdown > 0) {
      timer = setInterval(() => {
        setCountdown((prev) => prev - 1);
      }, 1000); // Countdown by 1 every 1000ms (1 second)
    } 
    // If the timer hits exactly 0:
    else if (countdown === 0) {
      alert("Time expired! You must scan a fresh QR code.");
      
      // 1. Turn off the front camera so it doesn't freeze on the screen
      if (videoRef.current && videoRef.current.srcObject) {
        const tracks = videoRef.current.srcObject.getTracks();
        tracks.forEach(track => track.stop());
      }
      
      // 2. Reset the app state to kick them back to the QR scanner
      setScanResult(null); 
      setCountdown(10); 
    }
    
    // Cleanup the interval to prevent memory leaks
    return () => clearInterval(timer);
  }, [scanResult, capturedPhoto, countdown]);

  const takePhoto = async () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    
    // Flip the image back to normal
    ctx.translate(canvas.width, 0); 
    ctx.scale(-1, 1);               

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    
    const stream = video.srcObject;
    const tracks = stream.getTracks();
    tracks.forEach(track => track.stop());

    canvas.toBlob(async (blob) => {
      const imageUrl = URL.createObjectURL(blob);
      setCapturedPhoto(imageUrl); 
      setIsSending(true);

      const formData = new FormData();
      formData.append("secret_code", scanResult);
      formData.append("photo", blob, "selfie.jpg");

      try {
        const response = await fetch("http://localhost:8000/verify", {
          method: "POST",
          body: formData,
        });

        const data = await response.json();
        
        if (response.ok) {
          alert("Success: " + data.message);
        } else {
          alert("Server Error: " + data.message);
        }
      } catch (error) {
        console.error("Connection Error:", error);
        alert("Could not connect to the server. Check if your FastAPI is running!");
      } finally {
        setIsSending(false);
      }
    }, 'image/jpeg');
  };

  // --- PART 3: What the user sees ---
  return (
    <div className="app-container" style={{ textAlign: 'center' }}>
      <h1>Student Check-In</h1>

      {!scanResult && (
        <>
          <p>Step 1: Scan the Teacher's Screen</p>
          <div id="reader" style={{ width: '100%', maxWidth: '400px', margin: '0 auto' }}></div>
        </>
      )}

      {scanResult && !capturedPhoto && (
        <div style={{ marginTop: '20px' }}>
          <h2 style={{ color: 'green' }}>✅ Code Accepted!</h2>
          <p>Step 2: Take a Selfie to verify your identity</p>
          
          {/* --- NEW: THE TIMER UI WARNING --- */}
          <h3 style={{ color: 'red' }}>Hurry! You have {countdown} seconds!</h3>
          
          <video ref={videoRef} autoPlay playsInline style={{ width: '100%', maxWidth: '400px', borderRadius: '10px', border: '3px solid black' }}></video>
          <br />
          
          <button 
            onClick={takePhoto}
            disabled={isSending}
            style={{ padding: '15px 30px', fontSize: '18px', background: isSending ? 'gray' : 'blue', color: 'white', borderRadius: '5px', marginTop: '15px', cursor: 'pointer', border: 'none' }}
          >
            {isSending ? "Sending..." : "📸 Snap Photo"}
          </button>
          
          <canvas ref={canvasRef} style={{ display: 'none' }}></canvas>
        </div>
      )}

      {capturedPhoto && (
        <div style={{ marginTop: '20px' }}>
          <h2>🎉 Attendance Ready!</h2>
          <img src={capturedPhoto} alt="Student Selfie" style={{ width: '100%', maxWidth: '300px', borderRadius: '10px', border: '3px solid green' }} />
          <p style={{ color: 'gray', fontSize: '12px', marginTop: '20px' }}>Secret Payload: {scanResult}</p>
        </div>
      )}
    </div>
  );
}

export default Student;