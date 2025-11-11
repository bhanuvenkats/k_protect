"""
save_draft.py
Endpoint:
- /api/csv_conn/save_as_draft (POST): Save metadata and columns to DB as draft.
"""

import uuid
from datetime import datetime
import json
import logging
from fastapi import APIRouter, HTTPException
from typing import Optional
from api.utils import get_db_pool, DB_SCHEMA
from api.CSV_conn.schemas import SaveAsDraftRequest, DataSourceResponse

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("save_draft")

router = APIRouter(
    prefix="/api/csv_conn",
    tags=["CSVConn"]
)

@router.post("/save_as_draft", summary="Save metadata and columns to DB as draft")
async def save_as_draft(request: SaveAsDraftRequest):
    """
    Receives metadata and columns from UI, saves as draft in DB.

    Only the following fields are stored in metadata: delimiter, encoding, has_header, blob_url, file_path.
    table_name and columns are NOT stored in DB, only returned in response preview.

    {
        "connec_name": "Customer CSV Import",
        "app_code": "G6NLH8B",
        "description": "Import of customers CSV file",
        "metadata": {
            "encoding": "utf-8",
            "delimiter": ",",
            "has_header": true,
            "blob_url": "https://kuestorage01.blob.core.windows.net/uploaded-files/customers-100.csv",
            "file_name": "customers-100.csv"
    }


    Args:
        request (SaveAsDraftRequest): Request body containing all required fields.

    Returns:
        SaveAsDraftResponse: Data source info and preview.
    """
    logger.info(f"Starting save_as_draft for connection '{request.connec_name}' with metadata keys: {list(request.metadata.keys())}")

    # Use metadata from request directly
    metadata = request.metadata
    logger.info(f"Received metadata for '{request.connec_name}': {metadata}")

    # Check if file_name ends with .csv
    file_name = metadata.get("file_name") or metadata.get("blob_url", "").split("/")[-1]
    if not file_name or not file_name.lower().endswith(".csv"):
        logger.error(f"Rejected draft for '{request.connec_name}': file_name '{file_name}' is not a CSV")
        raise HTTPException(status_code=400, detail="Only .csv files are allowed for draft saving.")

    # Save config to kue.t_db_data_source
    pool = await get_db_pool()
    ds_id = str(uuid.uuid4())
    now = datetime.utcnow()
    import random
    import string

    async def generate_unique_code():
        """
        Generates a unique code for the data source.
        """
        while True:
            code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=random.randint(6, 8)))
            exists = await pool.fetchval(
                f"SELECT 1 FROM {DB_SCHEMA}.t_db_data_source WHERE data_source_code = $1",
                code
            )
            if not exists:
                return code

    data_source_code = await generate_unique_code()
    logger.info(f"Generated unique data_source_code: {data_source_code}")

    sql = f'''
        INSERT INTO {DB_SCHEMA}.t_db_data_source
          (id, data_source_code, name, description, is_active, metadata, app_code, is_deleted, created_at, updated_at, is_draft)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
        RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_deleted, created_at, updated_at, is_draft
    '''
    try:
        row = await pool.fetchrow(
            sql,
            ds_id,
            data_source_code,
            request.connec_name,
            request.description,
            True,
            json.dumps(metadata),
            request.app_code,
            False,
            now,
            now,
            True
        )
    except Exception as e:
        logger.error(f"Database insert failed for '{request.connec_name}': {e}")
        raise HTTPException(status_code=500, detail="Insert failed")

    if not row:
        logger.error("Insert failed: No row returned")
        raise HTTPException(status_code=500, detail="Insert failed")
    result = dict(row)
    result["id"] = str(result["id"])
    # Rename 'name' to 'connec_name' for response consistency
    if "name" in result:
        result["connec_name"] = result.pop("name")
    if result.get("is_draft") is None:
        result["is_draft"] = True

    logger.info(f"Draft saved for '{request.connec_name}' with id '{result['id']}' and code '{result['data_source_code']}'")
    return {
        "message": "Draft for CSV saved successfully",
        "id": result["id"],
        "data_source_code": result["data_source_code"],
        "metadata": result["metadata"]
    }

# New endpoint: finalize data source by setting is_draft=False
@router.post("/{data_source_code}/finalize", summary="Finalize CSV data source by setting is_draft to False")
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
        RETURNING id, data_source_code, name, description, is_active, metadata, app_code, is_deleted, created_at, updated_at, is_draft
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found or already finalized/deleted")
    result = dict(row)
    result["id"] = str(result["id"])
    # Rename 'name' to 'connec_name' for response consistency
    if "name" in result:
        result["connec_name"] = result.pop("name")
    if result.get("is_draft") is None:
        result["is_draft"] = False
    return result
