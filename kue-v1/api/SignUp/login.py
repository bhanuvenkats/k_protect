from fastapi import APIRouter, status, HTTPException, Request, Body
from fastapi.responses import JSONResponse
from api.utils import get_db_pool, DB_SCHEMA, hash_password
from dotenv import load_dotenv
import os
import jwt
from datetime import datetime, timedelta, timezone
import uuid
import logging
from pydantic import BaseModel, EmailStr
from typing import Optional

# Load environment variables from API/.env
load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

router = APIRouter(prefix="/api/v1", tags=["Login"])

logging.basicConfig(level=logging.INFO)

class LoginRequest(BaseModel):
    username: Optional[str] = None
    password: str
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = None

"""
POST /api/v2/login
Request JSON body:
{
  "username": "alice123",           // required if email/phone_number not provided
  "password": "SuperSecretPass!2024", // required
  "email": "alice@example.com",     // optional, can be used instead of username
  "phone_number": "+1234567890"    // optional, can be used instead of username/email
}
At least one of username, email, or phone_number is required, plus password.
"""

@router.post("/login", responses={
    200: {"description": "JWT token issued."},
    400: {"description": "Validation failed"},
    401: {"description": "Invalid credentials or MFA not verified"},
    503: {"description": "Service temporarily unavailable. Please try again later."},
})
async def login(
    request: Request,
    payload: LoginRequest = Body(
        ..., 
        example={
            "username": "bhanuvenkat",
            "password": "Nagaraju454@"
        }
    )
):
    logging.info(f"Received login request: {payload}")
    password = payload.password
    username = payload.username
    email = payload.email
    phone_number = payload.phone_number
    if not password or not (username or email or phone_number):
        logging.warning(f"Missing credentials: password={password}, username={username}, email={email}, phone_number={phone_number}")
        return JSONResponse(status_code=400, content={"error": "Validation failed", "fields": {"credentials": "Provide password plus one of username, email, or phone_number"}})
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        # 1. Lookup user by username/email/phone
        user = None
        if username:
            logging.info(f"Looking up user by username: {username}")
            user = await conn.fetchrow(f"SELECT * FROM {DB_SCHEMA}.t_us_user WHERE username = $1", username)
        elif email:
            logging.info(f"Looking up user by email: {email}")
            user = await conn.fetchrow(f"SELECT * FROM {DB_SCHEMA}.t_us_user WHERE email = $1", email)
        elif phone_number:
            logging.info(f"Looking up user by phone_number: {phone_number}")
            user = await conn.fetchrow(f"SELECT * FROM {DB_SCHEMA}.t_us_user WHERE phone_number = $1", phone_number)
        logging.info(f"User lookup result: {user}")
        if not user:
            logging.warning("User not found or invalid credentials.")
            return JSONResponse(status_code=401, content={"error": "Invalid credentials"})
        # 2. Check password
        logging.info("Checking password hash...")
        if user["password_hash"] != hash_password(password):
            logging.warning("Password hash does not match.")
            return JSONResponse(status_code=401, content={"error": "Invalid credentials"})
        # 3. Issue JWT with device and permissions
        try:
            now_aware = datetime.now(timezone.utc)
            now = now_aware.replace(tzinfo=None)
            exp = (now_aware + timedelta(minutes=JWT_EXPIRE_MINUTES)).replace(tzinfo=None)
            device = {"type": "browser", "os": "linux"}  # Mocked device info
            # from api.utils import get_user_permissions
            # permissions = await get_user_permissions(user["id"], conn)
            permissions = {}
            jwt_payload = {
                "sub": str(user["id"]),
                "iat": int(now_aware.timestamp()),
                "exp": int((now_aware + timedelta(minutes=JWT_EXPIRE_MINUTES)).timestamp()),
                "device": device,
                "permissions": permissions
            }
            logging.info(f"Creating JWT with payload: {jwt_payload}")
            token = jwt.encode(jwt_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
            logging.info(f"JWT created successfully.")
        except Exception as e:
            logging.error(f"Error creating JWT: {e}")
            return JSONResponse(status_code=503, content={"error": "Service temporarily unavailable. Please try again later."})
        # 4. Insert session record
        try:
            session_id = str(uuid.uuid4())
            logging.info(f"Inserting session record for user_id={user['id']}, session_id={session_id}")
            
            # First, deactivate any existing active sessions for this user
            await conn.execute(f"""
                UPDATE {DB_SCHEMA}.t_us_session_token
                SET is_active = FALSE, updated_at = $2
                WHERE user_id = $1 AND is_active = TRUE
            """, user["id"], now)
            
            # Then insert the new session
            await conn.execute(f"""
                INSERT INTO {DB_SCHEMA}.t_us_session_token
                (id, user_id, session_token, issued_at, expires_at, is_active, last_used_at, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, true, $4, $4, $4)
            """, session_id, user["id"], token, now, exp)
            logging.info("Session record inserted successfully.")
        except Exception as e:
            logging.error(f"Error inserting session record: {e}")
            return JSONResponse(status_code=503, content={"error": "Service temporarily unavailable. Please try again later."})
        logging.info(f"Login successful for user_id={user['id']}")
        # Build user profile for response
        user_profile = {
            "user_id": user["id"],
            "username": user.get("username"),
            "email": user.get("email"),
            "first_name": user.get("first_name"),
            "last_name": user.get("last_name"),
            "image_url": user.get("image_url"),
            "phone_number": user.get("phone_number")
        }
        return {
            "token": token,
            "expires_at": exp.isoformat(),
            "profile": user_profile,
            "session_id": session_id
        }
