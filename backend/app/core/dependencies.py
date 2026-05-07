from __future__ import annotations
# FIX: Role NEVER comes from payload — always from header (JWT simulation)
# Students cannot escalate to FACULTY by changing JSON body.
from fastapi import Header, HTTPException

class MockUser:
    def __init__(self, user_id: str, role: str):
        self.user_id = user_id
        self.role = role

async def get_current_user(
    authorization: str = Header(default="Bearer faculty_token_123")
) -> MockUser:
    """
    HACKATHON MOCK AUTH.
    In production: decode JWT, verify signature, extract claims.
    
    Usage from frontend:
      Faculty: Authorization: Bearer faculty_token_123
      Student: Authorization: Bearer student_token_S101
    """
    auth_lower = authorization.lower()
    
    if "student" in auth_lower:
        # Extract student ID from token (mock: "student_token_S101" -> "S101")
        parts = authorization.split("_")
        user_id = parts[-1] if len(parts) > 1 else "S101"
        return MockUser(user_id=user_id, role="STUDENT")
    
    elif "faculty" in auth_lower:
        return MockUser(user_id="F001", role="FACULTY")
    
    raise HTTPException(status_code=401, detail="Invalid or missing authorization token")
