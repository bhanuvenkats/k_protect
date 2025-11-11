from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, List, Any, Dict
import uuid
import random
import string
from datetime import datetime
import logging

from api.utils import get_db_pool, DB_SCHEMA

router = APIRouter(
    prefix="/api/v1/data_source",
    tags=["DataSource"]
)

class DataSourceIn(BaseModel):
    Connec_name: str
    description: Optional[str] = None
    metadata: Optional[Any] = None
    app_code: str

class DataSourceEditIn(BaseModel):
    Connec_name: Optional[str] = None
    description: Optional[str] = None
    metadata: Optional[Any] = None
    is_active: Optional[bool] = None

class DataSourceOut(BaseModel):
    id: str
    data_source_code: str
    Connec_name: str
    description: Optional[str] = None
    is_active: bool
    metadata: Optional[Any] = None
    app_code: str
    is_draft: bool

def generate_data_source_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=random.randint(6, 8)))

# No key mapping needed for metadata fields; store as received.

@router.post(
    "",
    response_model=DataSourceOut,
    summary="Create a data source configuration",
    description="""
Example JSON to use for testing this endpoint:

```
{
  "Connec_name": "string",
  "description": "string",
  "metadata": {
    "host": "ks-postgres-flex.postgres.database.azure.com",
    "port": "5432",
    "name": "kue_dev",
    "user": "kue_dev_admin",
    "password": "Kreesalis123",
    "ssl": "disable"
  },
  "app_code": "G6NLH8B"
}

```
"""
)
async def create_data_source(request: Request, payload: DataSourceIn):
    """
    Create a data source configuration. The backend will generate a unique data_source_code.
    The password in metadata will be saved as entered (no hashing).
    Supports db_ssl in metadata (must be one of: disable, allow, prefer, require, verify-ca, verify-full).
    """
    logger = logging.getLogger("data_source_config")
    raw_body = await request.body()
    logger.info(f"RAW REQUEST BODY: {raw_body.decode('utf-8', errors='replace')}")
    logger.info(f"Parsed payload for create_data_source: {payload.dict()}")
    pool = await get_db_pool()
    ds_id = str(uuid.uuid4())
    now = datetime.utcnow()

    # Generate a unique data_source_code (do not take from UI)
    def generate_data_source_code():
        import random
        import string
        return ''.join(random.choices(string.ascii_uppercase + string.digits, k=random.randint(6, 8)))

    async def generate_unique_code():
        while True:
            code = generate_data_source_code()
            exists = await pool.fetchval(
                f"SELECT 1 FROM {DB_SCHEMA}.t_db_data_source WHERE data_source_code = $1",
                code
            )
            if not exists:
                return code

    data_source_code = await generate_unique_code()

    # Accept metadata as-is, do not remap keys
    metadata = payload.metadata
    logger.info(f"Metadata type: {type(metadata)}, value: {metadata}")
    allowed_ssl_modes = ["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]
    try:
        if metadata and isinstance(metadata, dict):
            # Validate ssl if present
            if "ssl" in metadata:
                if metadata["ssl"] not in allowed_ssl_modes:
                    logger.error(f"Invalid ssl value: {metadata['ssl']}")
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid ssl value: {metadata['ssl']}. Allowed: {allowed_ssl_modes}"
                    )
            # Password will be saved as entered (no hashing)

        # Check if a config with the same app_code and metadata already exists (not deleted)
        import json
        existing = await pool.fetchrow(
            f"""
            SELECT id FROM {DB_SCHEMA}.t_db_data_source
            WHERE app_code = $1 AND metadata = $2 AND is_deleted = FALSE
            """,
            payload.app_code,
            json.dumps(metadata) if metadata is not None else None
        )
        if existing:
            logger.info("Data source configuration with these credentials already exists.")
            # Raise a 409 Conflict with a clear message for the UI to display
            raise HTTPException(
                status_code=409,
                detail="A data source configuration with these credentials already exists."
            )

        sql = f"""
            INSERT INTO {DB_SCHEMA}.t_db_data_source
              (id, data_source_code, name, description, is_active, metadata, app_code, is_deleted, created_at, updated_at, is_draft)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_draft
        """
        row = await pool.fetchrow(
            sql,
            ds_id,
            data_source_code,
            payload.Connec_name,
            payload.description,
            True,  # is_active default
            json.dumps(metadata) if metadata is not None else None,
            payload.app_code,
            False,  # is_deleted default
            now,
            now,
            True
        )
        if not row:
            logger.error("Insert failed")
            raise HTTPException(status_code=500, detail="Insert failed")
        result = dict(row)
        result["id"] = str(result["id"])
        # Map DB "name" to API "Connec_name"
        if "name" in result:
            result["Connec_name"] = result.pop("name")
        # Ensure is_draft is always a boolean (never None)
        if result.get("is_draft") is None:
            result["is_draft"] = False
        logger.info(f"Data source created successfully: {result}")
        # Return only the DataSourceOut fields (no wrapper) to match response_model
        return result
    except Exception as e:
        logger.exception(f"Exception in create_data_source: {e}")
        raise

# New endpoint: finalize data source by setting is_draft=False
@router.post("/{data_source_code}/finalize", response_model=DataSourceOut)
async def finalize_data_source(data_source_code: str):
    """
    Finalize a data source configuration by setting is_draft to False for the given data_source_code.
    This does not create a new row, but updates the existing one.
    """
    pool = await get_db_pool()
    sql = f"""
        UPDATE {DB_SCHEMA}.t_db_data_source
        SET is_draft=FALSE, updated_at=NOW()
        WHERE data_source_code=$1 AND is_deleted=FALSE
        RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_draft
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found or already finalized/deleted")
    result = dict(row)
    result["id"] = str(result["id"])
    if result.get("is_draft") is None:
        result["is_draft"] = False
    return result


@router.get("", response_model=List[DataSourceOut])
async def list_data_sources():
    pool = await get_db_pool()
    sql = f"""
        SELECT id, data_source_code, name, description, is_active, metadata, app_code, is_draft
          FROM {DB_SCHEMA}.t_db_data_source
         WHERE is_deleted = FALSE
    """
    rows = await pool.fetch(sql)
    result_list = []
    for row in rows:
        r = dict(row)
        r["id"] = str(r["id"])
        if r.get("is_draft") is None:
            r["is_draft"] = False
        result_list.append(r)
    return result_list

@router.get("/{data_source_code}", response_model=DataSourceOut)
async def get_data_source(data_source_code: str):
    pool = await get_db_pool()
    sql = f"""
        SELECT id, data_source_code, name, description, is_active, metadata, app_code, is_draft
          FROM {DB_SCHEMA}.t_db_data_source
         WHERE data_source_code = $1 AND is_deleted = FALSE
         LIMIT 1
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found")
    result = dict(row)
    result["id"] = str(result["id"])
    if result.get("is_draft") is None:
        result["is_draft"] = False
    return result

@router.post("/{data_source_code}/edit", response_model=DataSourceOut)
async def edit_data_source(data_source_code: str, payload: DataSourceEditIn):
    pool = await get_db_pool()
    # Build dynamic update
    fields = []
    values = []
    allowed_ssl_modes = ["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]
    if payload.name is not None:
        fields.append("name=$%d" % (len(values)+1))
        values.append(payload.name)
    if payload.description is not None:
        fields.append("description=$%d" % (len(values)+1))
        values.append(payload.description)
    if payload.metadata is not None:
        import json
        metadata = payload.metadata
        if isinstance(metadata, dict):
            metadata = map_metadata_keys(metadata)
            # Validate ssl if present
            if "ssl" in metadata:
                if metadata["ssl"] not in allowed_ssl_modes:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid ssl value: {metadata['ssl']}. Allowed: {allowed_ssl_modes}"
                    )
            # Hash password if present
            if "password" in metadata and metadata["password"]:
                import hashlib
                password = metadata["password"]
                hashed_password = hashlib.sha256(password.encode("utf-8")).hexdigest()
                metadata = dict(metadata)
                metadata["password"] = hashed_password
        fields.append("metadata=$%d" % (len(values)+1))
        values.append(json.dumps(metadata))
    if payload.is_active is not None:
        fields.append("is_active=$%d" % (len(values)+1))
        values.append(payload.is_active)
    if not fields:
        raise HTTPException(status_code=400, detail="No fields to update")
    fields.append("updated_at=NOW()")
    sql = f"""
        UPDATE {DB_SCHEMA}.t_db_data_source
        SET {', '.join(fields)}
        WHERE data_source_code=$%d AND is_deleted=FALSE
        RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_draft
    """ % (len(values)+1)
    values.append(data_source_code)
    row = await pool.fetchrow(sql, *values)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found")
    result = dict(row)
    result["id"] = str(result["id"])
    return result

@router.post("/{data_source_code}/enable", response_model=DataSourceOut)
async def enable_data_source(data_source_code: str):
    pool = await get_db_pool()
    sql = f"""
        UPDATE {DB_SCHEMA}.t_db_data_source
           SET is_active=TRUE, updated_at=NOW()
         WHERE data_source_code=$1 AND is_deleted=FALSE
         RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_draft
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found or deleted")
    result = dict(row)
    result["id"] = str(result["id"])
    return result

@router.post("/{data_source_code}/disable", response_model=DataSourceOut)
async def disable_data_source(data_source_code: str):
    pool = await get_db_pool()
    sql = f"""
        UPDATE {DB_SCHEMA}.t_db_data_source
           SET is_active=FALSE, updated_at=NOW()
         WHERE data_source_code=$1 AND is_deleted=FALSE
         RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_draft
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found or deleted")
    result = dict(row)
    result["id"] = str(result["id"])
    return result

@router.post("/{data_source_code}/delete", response_model=DataSourceOut)
async def delete_data_source(data_source_code: str):
    pool = await get_db_pool()
    # Step 1: Fetch app_code for this data_source_code
    sql_get = f"""
        SELECT app_code FROM {DB_SCHEMA}.t_db_data_source
        WHERE data_source_code=$1 AND is_deleted=FALSE
        LIMIT 1
    """
    row_get = await pool.fetchrow(sql_get, data_source_code)
    if not row_get:
        raise HTTPException(status_code=404, detail="Data source not found or already deleted")
    app_code = row_get["app_code"]

    # Step 2: Delete analogy metadata for this app_code and data_source_code
    # Use shared pool connection from get_db_pool, but skip if table does not exist
    import asyncpg
    try:
        async with pool.acquire() as conn:
            await conn.execute("""
                DELETE FROM t__data_source_analogy_schema
                WHERE app_code = $1 AND datasource_code = $2
            """, app_code, data_source_code)
    except asyncpg.UndefinedTableError:
        # Table does not exist, skip deletion
        pass

    # Step 3: Delete the data source config
    sql = f"""
        UPDATE {DB_SCHEMA}.t_db_data_source
           SET is_deleted=TRUE, is_active=FALSE, updated_at=NOW()
         WHERE data_source_code=$1 AND is_deleted=FALSE
         RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_draft
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found or already deleted")
    result = dict(row)
    result["id"] = str(result["id"])
    return result
