import os
import random
import requests
from fastapi import FastAPI, Form, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from supabase import create_client, Client
from deepface import DeepFace

# --- 1. SETUP SUPABASE (THE VIP ACCESS) ---
SUPABASE_URL = "https://olusjpmfssimiqpspkpv.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im9sdXNqcG1mc3NpbWlxcHNwa3B2Iiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc3NjY4OTU2OCwiZXhwIjoyMDkyMjY1NTY4fQ.BKY1HjOVSmNEoDwRNNgEHp1cu9qGOD5cmrwQPJZBtts"
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# --- 2. WARM UP THE AI ---
print("⏳ Waking up the AI Brain...")
DeepFace.build_model("VGG-Face")
print("✅ AI is fully awake!")

app = FastAPI()

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

# --- NEW: ENDPOINT TO GENERATE SECURE CODES ---
@app.get("/generate_code")
def generate_code():
    # 1. Create a random code
    new_code = f"CLASS_VERIFY_{random.randint(100000, 999999)}"
    
    try:
        # 2. Delete old codes (The Service_Role key bypasses RLS securely)
        supabase.table('active_sessions').delete().neq('secret_code', '0').execute()
        
        # 3. Insert the new active code
        supabase.table('active_sessions').insert({"secret_code": new_code}).execute()
        
        print(f"🔄 NEW LIVE CODE GENERATED: {new_code}")
        return {"code": new_code}
    except Exception as e:
        print(f"❌ DB ERROR: {e}")
        return {"code": "ERROR_GENERATING_CODE"}
    
# --- NEW: MANUAL OVERRIDE (THE ESCAPE HATCH) ---
@app.post("/manual_override")
async def manual_override(student_id: int = Form(...)):
    print(f"⚠️ MANUAL OVERRIDE TRIGGERED FOR STUDENT ID: {student_id}")
    
    try:
        # Directly insert the attendance log, bypassing all AI and QR checks
        supabase.table('attendance_logs').insert({
            "student_id": student_id,
            "secret_code": "MANUAL_OVERRIDE",
            "status": "Present - Manual Override ⚠️"
        }).execute()
        
        print("✅ Manual attendance saved successfully.")
        return {"status": "success", "message": f"Student {student_id} marked present manually!"}
    
    except Exception as e:
        print(f"❌ DATABASE ERROR: {e}")
        return {"status": "error", "message": f"Could not save override: {e}"}    

# --- UPDATED: ENDPOINT TO VERIFY STUDENTS ---
# --- UPDATED: ENDPOINT TO VERIFY STUDENTS ---
@app.post("/verify")
async def verify_attendance(secret_code: str = Form(...), photo: UploadFile = File(...)):
    print("-----------------------------------------")
    print(f"📦 RECEIVED CODE: {secret_code}")
    
    try:
        # --- ANTI-CHEAT CODE VERIFICATION ---
        print("🛡️ Checking if code is currently active...")
        session_check = supabase.table('active_sessions').select('*').eq('secret_code', secret_code).execute()
        
        if not session_check.data:
            print("🔴 REJECTED: QR Code is expired or fake.")
            return {"status": "error", "message": "QR Code Expired! Please scan the live screen."}
        
        print("✅ Code is active. Proceeding to Face Match...")
        
        selfie_path = "temp_selfie.jpg"
        with open(selfie_path, "wb") as buffer:
            buffer.write(await photo.read())

        student_data = supabase.table('Students').select('photo_url').eq('id', 101).execute()
        ref_url = student_data.data[0]['photo_url']

        ref_path = "temp_ref.jpg"
        img_data = requests.get(ref_url).content
        with open(ref_path, "wb") as f:
            f.write(img_data)

        # --- THE ULTIMATE ANTI-CHEAT BRAIN (TWO-STEP FAST ENGINE) ---
        print("🧠 Step 1: Checking Liveness (Anti-Spoofing)...")
        
        try:
            # 1. Fast Liveness Check
            face_data = DeepFace.extract_faces(
                img_path=selfie_path, 
                enforce_detection=True, 
                anti_spoofing=True,
                detector_backend="opencv" 
            )
            is_real = face_data[0].get("is_real", False)
        except ValueError:
            is_real = False

        if not is_real:
            final_status = "Rejected - Fake Photo Detected ❌"
            frontend_message = "Spoofing Detected! Please ensure good lighting and use a real face."
            print("🔴 SPOOF DETECTED: Screen, Printed Photo, or Bad Lighting.")
            is_match = False 
            
        else:
            print("✅ Liveness Passed! Step 2: Verifying Identity...")
            # 2. Fast Identity Check
            result = DeepFace.verify(
                img1_path=selfie_path, 
                img2_path=ref_path, 
                enforce_detection=False, 
                detector_backend="opencv"
            )
            is_match = result.get("verified", False)
            
            print("-----------------------------------------")
            print(f"🔍 RAW AI DATA: {result}")
            print("-----------------------------------------")

            if is_match:
                final_status = "Present - AI Verified ✅"
                frontend_message = "Identity & Liveness Verified! Attendance Marked."
                print("🟢 LIVE MATCH FOUND!")
            else:
                final_status = "Rejected - Face Mismatch ❌"
                frontend_message = "Error: Face does not match Student ID."
                print("🔴 NO MATCH. IMPOSTER DETECTED.")

        # --- LOG DECISION TO DATABASE ---
        supabase.table('attendance_logs').insert({
            "student_id": 101,
            "secret_code": secret_code,
            "status": final_status
        }).execute()

        # --- CLEANUP ---
        os.remove(selfie_path)
        os.remove(ref_path)
        print("-----------------------------------------")

        return {"status": "success" if is_match else "error", "message": frontend_message}

    except Exception as e:
        print(f"❌ SYSTEM ERROR: {e}")
        return {"status": "error", "message": f"Server error: {e}"}