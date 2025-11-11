from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer
from pydantic import BaseModel
from typing import Optional, List
import json
import uuid
import random
import string
from datetime import datetime

from api.utils import get_db_pool, DB_SCHEMA

router = APIRouter(
    prefix="/api/v1/app_config",
    tags=["AppConfig"]
)

class ApplicationIn(BaseModel):
    name: str
    description: Optional[str] = None

class ApplicationOut(BaseModel):
    app_code: str
    name: str
    description: Optional[str] = None
    is_active: bool

@router.post("", response_model=ApplicationOut)
async def create_application(payload: ApplicationIn):
    pool = await get_db_pool()
    # Generate a UUID for the new application
    app_id = str(uuid.uuid4())
    now = datetime.utcnow()

    # Generate unique 7-character alphanumeric app_code
    async def generate_unique_app_code():
        while True:
            app_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=7))
            exists = await pool.fetchval(
                f"SELECT 1 FROM {DB_SCHEMA}.t_ap_application WHERE app_code = $1",
                app_code
            )
            if not exists:
                return app_code

    app_code = await generate_unique_app_code()

    sql = f"""
        INSERT INTO {DB_SCHEMA}.t_ap_application
          (id, app_code, name, description, is_active, is_deleted)
        VALUES ($1, $2, $3, $4, $5, $6)
        RETURNING app_code, name, description, is_active
    """
    row = await pool.fetchrow(
        sql,
        app_id,
        app_code,
        payload.name,
        payload.description,
        True,  # is_active default
        False   # is_deleted default
    )
    if not row:
        raise HTTPException(status_code=500, detail="Insert failed")
    return dict(row)

@router.get("", response_model=List[ApplicationOut])
async def list_applications():
    pool = await get_db_pool()
    sql = f"""
        SELECT app_code, name, description, is_active
          FROM {DB_SCHEMA}.t_ap_application
         WHERE is_deleted = FALSE
    """
    rows = await pool.fetch(sql)
    return [dict(row) for row in rows]

@router.get("/{app_code}", response_model=ApplicationOut)
async def get_application(app_code: str):
    pool = await get_db_pool()
    sql = f"""
        SELECT app_code, name, description, is_active
          FROM {DB_SCHEMA}.t_ap_application
         WHERE app_code = $1 AND is_deleted = FALSE
         LIMIT 1
    """
    row = await pool.fetchrow(sql, app_code)
    if not row:
        raise HTTPException(status_code=404, detail="Application not found")
    return dict(row)

@router.post("/{app_code}/edit", response_model=ApplicationOut)
async def edit_application(app_code: str, payload: ApplicationIn):
    pool = await get_db_pool()
    sql = f"""
        UPDATE {DB_SCHEMA}.t_ap_application
           SET name=$1, description=$2, updated_at=NOW()
         WHERE app_code=$3
         RETURNING app_code, name, description, is_active
    """
    row = await pool.fetchrow(
        sql,
        payload.name,
        payload.description,
        app_code
    )
    if not row:
        raise HTTPException(status_code=404, detail="Application not found")
    return dict(row)

@router.post("/{app_code}/enable", response_model=ApplicationOut)
async def enable_application(app_code: str):
    pool = await get_db_pool()
    sql = f"""
        UPDATE {DB_SCHEMA}.t_ap_application
           SET is_active=TRUE, updated_at=NOW()
         WHERE app_code=$1 AND is_deleted=FALSE
         RETURNING app_code, name, description, is_active
    """
    row = await pool.fetchrow(sql, app_code)
    if not row:
        raise HTTPException(status_code=404, detail="Application not found or deleted")
    return dict(row)

@router.post("/{app_code}/disable", response_model=ApplicationOut)
async def disable_application(app_code: str):
    pool = await get_db_pool()
    sql = f"""
        UPDATE {DB_SCHEMA}.t_ap_application
           SET is_active=FALSE, updated_at=NOW()
         WHERE app_code=$1 AND is_deleted=FALSE
         RETURNING app_code, name, description, is_active
    """
    row = await pool.fetchrow(sql, app_code)
    if not row:
        raise HTTPException(status_code=404, detail="Application not found or deleted")
    return dict(row)

@router.post("/{app_code}/delete", response_model=ApplicationOut)
async def delete_application(app_code: str):
    pool = await get_db_pool()
    sql = f"""
        UPDATE {DB_SCHEMA}.t_ap_application
           SET is_deleted=TRUE, is_active=FALSE, updated_at=NOW()
         WHERE app_code=$1 AND is_deleted=FALSE
         RETURNING app_code, name, description, is_active
    """
    row = await pool.fetchrow(sql, app_code)
    if not row:
        raise HTTPException(status_code=404, detail="Application not found or already deleted")
    return dict(row)
