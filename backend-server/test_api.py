import requests
try:
    r = requests.get("http://127.0.0.1:8000/get_student_analytics?student_id=0113-123", timeout=10)
    print(r.json())
except Exception as e:
    print(f"Error: {e}")
