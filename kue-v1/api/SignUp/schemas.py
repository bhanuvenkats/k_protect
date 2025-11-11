from pydantic import BaseModel, EmailStr, HttpUrl, constr, validator, root_validator, model_validator, Field
from typing import Optional, Dict
import re

class SignupRequest(BaseModel):
    first_name: constr(strip_whitespace=True, min_length=1, max_length=100) = Field(..., description="User's first name")
    last_name: constr(strip_whitespace=True, min_length=1, max_length=100) = Field(..., description="User's last name")
    email: EmailStr = Field(..., description="User's email address")
    username: constr(strip_whitespace=True, min_length=1, max_length=100) = Field(..., description="Desired username")
    password: constr(min_length=8) = Field(..., description="User's password (must be strong)")
    image_url: Optional[HttpUrl] = Field(None, description="Optional profile image URL")
    phone_number: Optional[str] = Field(
        None, description="Optional phone number in E.164 format (e.g., +1234567890)"
    )

    @validator("phone_number")
    def validate_phone(cls, v):
        if v is not None:
            # E.164 format: +[country][number], e.g., +1234567890
            if not re.fullmatch(r"\+[1-9]\d{1,14}", v):
                raise ValueError("Invalid E.164 phone number format")
        return v

class SignupResponse(BaseModel):
    user_id: str
    message: str

class ErrorResponse(BaseModel):
    error: str
    fields: Optional[Dict[str, str]] = None

class SendOTPRequest(BaseModel):
    username: str
    email: Optional[EmailStr] = None
    phone_number: Optional[str] = None

    @model_validator(mode="after")
    def check_email_or_phone(self):
        if not self.email and not self.phone_number:
            raise ValueError('One of email or phone_number must be provided')
        return self 