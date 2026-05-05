from deepface import DeepFace

print("🧠 Waking up Anti-Spoofing AI...")

try:
    # We are asking it to extract the face and STRICTLY check for liveness
    faces = DeepFace.extract_faces(
        img_path="temp_selfie.jpg", # Make sure a test photo is in the folder
        detector_backend="retinaface",
        anti_spoofing=True
    )
    
    print("\n✅ AI Extraction Successful! Here is the data:")
    for face in faces:
        print(f"Is Real Skin? : {face.get('is_real')}")
        print(f"Spoof Score   : {face.get('antispoof_score')}")

except Exception as e:
    print(f"\n❌ AI CRASHED: {e}")