from fastapi import APIRouter, status, HTTPException, Request, Body
from fastapi.responses import JSONResponse
from api.SignUp.schemas import SignupRequest, SignupResponse, ErrorResponse
from api.utils import get_db_pool, DB_SCHEMA, hash_password, is_password_strong, generate_uuid
from dotenv import load_dotenv
import os
import asyncpg
import logging

# Load environment variables from API/.env
load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

router = APIRouter(prefix="/api/v1", tags=["Signup"])

# --- DB Helper Functions ---
async def is_email_or_username_taken(conn, email, username):
    row = await conn.fetchrow(f"SELECT 1 FROM {DB_SCHEMA}.t_us_user WHERE email = $1 OR username = $2", email, username)
    return row is not None

async def create_user(conn, user_data):
    row = await conn.fetchrow(f"""
        INSERT INTO {DB_SCHEMA}.t_us_user
        (id, first_name, last_name, email, username, password_hash, image_url, phone_number, is_active, created_at, updated_at)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, true, NOW(), NOW())
        RETURNING id
    """,
        user_data["id"], user_data["first_name"], user_data["last_name"], user_data["email"],
        user_data["username"], user_data["password_hash"], user_data["image_url"], user_data["phone_number"]
    )
    return row["id"] if row else None

@router.post("/signup", response_model=SignupResponse, responses={
    400: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
})
async def signup(
    request: Request,
    payload: SignupRequest = Body(
        ..., 
        example={
            "first_name": "Alice",
            "last_name": "Smith",
            "email": "alice@example.com",
            "username": "alice123",
            "password": "SuperSecretPass!2024"
        }
    )
):
    logging.info(f"[signup] Incoming request: {payload}")
    # Validate password strength
    if not is_password_strong(payload.password):
        logging.warning(f"[signup] Weak password for username={payload.username}, email={payload.email}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "error": "Validation failed",
                "fields": {"password": "Password is not secure enough"}
            }
        )
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        # Check for existing email or username
        try:
            logging.info(f"[signup] Checking for existing email or username: email={payload.email}, username={payload.username}")
            if await is_email_or_username_taken(conn, payload.email, payload.username):
                logging.warning(f"[signup] Username or email already exists: email={payload.email}, username={payload.username}")
                return JSONResponse(
                    status_code=status.HTTP_409_CONFLICT,
                    content={"error": "Username or email already exists"}
                )
        except Exception as e:
            logging.error(f"[signup] Error checking for existing user: {e}")
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": "Service temporarily unavailable. Please try again later."}
            )
        # Hash password
        password_hash = hash_password(payload.password)
        user_id = generate_uuid()
        user_data = {
            "id": user_id,
            "first_name": payload.first_name,
            "last_name": payload.last_name,
            "email": payload.email,
            "username": payload.username,
            "password_hash": password_hash,
            "image_url": str(payload.image_url) if payload.image_url is not None else None,
            "phone_number": str(payload.phone_number) if payload.phone_number is not None else None
        }
        logging.info(f"[signup] Creating user with user_id={user_id}, username={payload.username}, email={payload.email}")
        # Create user
        try:
            created_id = await create_user(conn, user_data)
            if not created_id:
                logging.error(f"[signup] Failed to create user in DB for user_id={user_id}")
                return JSONResponse(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    content={"error": "Service temporarily unavailable. Please try again later."}
                )
        except asyncpg.exceptions.UniqueViolation as e:
            logging.error(f"[signup] Duplicate key error: {e}")
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content={"error": "Username or email already exists"}
            )
        except Exception as e:
            logging.error(f"[signup] Exception during user creation: {e}")
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"error": "Service temporarily unavailable. Please try again later."}
            )
        logging.info(f"[signup] User created successfully: user_id={user_id}")
        return SignupResponse(user_id=user_id, message="User registered.")

"""
POST /api/v2/signup
Request JSON body:
{
  "first_name": "Alice",
  "last_name": "Smith",
  "email": "alice@example.com",
  "username": "alice123",
  "password": "SuperSecretPass!2024",
  "image_url": "https://example.com/avatar.png",   // optional
  "phone_number": "+1234567890"                    // optional, must be E.164 format
}
"""
