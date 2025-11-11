from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List, Any
from datetime import datetime

import json
from api.utils import get_db_pool, DB_SCHEMA

router = APIRouter(prefix="/api/v1/data_source_meta_config", tags=["DataSourceMetaConfig"])

class DataSourceMetaConfigOut(BaseModel):
    type: str
    reference_key: str
    reference_value: Optional[Any] = None

@router.get("/reference_keys", response_model=List[str])
async def get_all_reference_keys():
    """
    Get all reference_key values from the data source meta config table.
    """
    pool = await get_db_pool()
    sql = f"SELECT reference_key FROM {DB_SCHEMA}.t_data_source_meta_config"
    rows = await pool.fetch(sql)
    return [row["reference_key"] for row in rows]

@router.get("/reference_value", response_model=Any)
async def get_reference_value_by_key(
    reference_key: str = Query(..., description="Reference key to fetch the value for")
):
    """
    Get reference_value object by reference_key.
    """
    pool = await get_db_pool()
    sql = f"SELECT reference_value FROM {DB_SCHEMA}.t_data_source_meta_config WHERE reference_key = $1"
    row = await pool.fetchrow(sql, reference_key)
    if not row:
        raise HTTPException(status_code=404, detail="Reference key not found")
    val = row["reference_value"]
    if isinstance(val, str):
        try:
            return json.loads(val)
        except Exception:
            return val
    return val
