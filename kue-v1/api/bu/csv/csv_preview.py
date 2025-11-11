"""
csv_preview.py
Endpoint:
- /api/csv_conn/preview_csv/{data_source_code} (GET): Preview file name and columns from blob URL in DB.
"""

import os
import pandas as pd
from fastapi import APIRouter, HTTPException
from typing import Dict, Any
import aiohttp
import tempfile
import json
from api.utils import get_db_pool, DB_SCHEMA

router = APIRouter(
    prefix="/api/csv_conn",
    tags=["CSVConn"]
)

@router.get(
    "/preview_table_name/{data_source_code}",
    summary="Preview only the table name (file name) for a given data_source_code",
    description="""
    Given a data_source_code, fetches the CSV config from t_db_data_source, downloads the file from the URL in metadata,
    and returns only the file name (table name).
    """
)
async def preview_table_name(data_source_code: str) -> Dict[str, Any]:
    pool = await get_db_pool()
    sql = f"""
        SELECT metadata
        FROM {DB_SCHEMA}.t_db_data_source
        WHERE data_source_code = $1 AND is_deleted = FALSE
        LIMIT 1
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found")
    metadata = row["metadata"]
    if isinstance(metadata, str):
        metadata = json.loads(metadata)
    url = metadata.get("url")
    if not url:
        raise HTTPException(status_code=400, detail="No URL found in metadata")
    file_name = os.path.basename(url)
    table_name = os.path.splitext(file_name)[0]

    # Download the CSV file to a deterministic temp path
    temp_dir = os.path.join(tempfile.gettempdir(), "csv_blob_downloads")
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, file_name)
    if os.path.exists(temp_path):
        os.remove(temp_path)
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise HTTPException(status_code=400, detail=f"Failed to download CSV from URL: {url}")
            content = await resp.read()
    with open(temp_path, "wb") as f:
        f.write(content)

    return {"table_name": table_name}

@router.get(
    "/preview_columns/{data_source_code}/{table_name}",
    summary="Preview only the columns for a given data_source_code and table_name",
    description="""
    Given a data_source_code and table_name, fetches the CSV config from t_db_data_source, downloads the file from the URL in metadata,
    and returns only the columns for the selected file.
    """
)
async def preview_columns(data_source_code: str, table_name: str) -> Dict[str, Any]:
    pool = await get_db_pool()
    sql = f"""
        SELECT metadata
        FROM {DB_SCHEMA}.t_db_data_source
        WHERE data_source_code = $1 AND is_deleted = FALSE
        LIMIT 1
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found")
    metadata = row["metadata"]
    if isinstance(metadata, str):
        metadata = json.loads(metadata)
    url = metadata.get("url")
    delimiter = metadata.get("delimiter", ",")
    encoding = metadata.get("encoding", "utf-8")
    has_header = metadata.get("has_header", True)
    if not url:
        raise HTTPException(status_code=400, detail="No URL found in metadata")

    # Download the CSV file to a deterministic temp path
    temp_dir = os.path.join(tempfile.gettempdir(), "csv_blob_downloads")
    os.makedirs(temp_dir, exist_ok=True)
    file_name = f"{table_name}.csv"
    temp_path = os.path.join(temp_dir, file_name)
    if os.path.exists(temp_path):
        os.remove(temp_path)
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise HTTPException(status_code=400, detail=f"Failed to download CSV from URL: {url}")
            content = await resp.read()
    with open(temp_path, "wb") as f:
        f.write(content)

    try:
        df = pd.read_csv(
            temp_path,
            encoding=encoding,
            delimiter=delimiter,
            header=0 if has_header else None,
            nrows=1
        )
        columns = list(df.columns)
        return {
            "columns": columns,
            "used_encoding": encoding,
            "used_delimiter": delimiter,
            "used_has_header": has_header
        }
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

# Old combined endpoint retained for backward compatibility
@router.get(
    "/preview_csv/{data_source_code}",
    summary="Preview CSV file and columns from data_source_code (combined)",
    description="""
    Given a data_source_code, fetches the CSV config from t_db_data_source, downloads the file from the URL in metadata,
    and returns the file name and columns.
    """
)
async def preview_csv(data_source_code: str) -> Dict[str, Any]:
    pool = await get_db_pool()
    sql = f"""
        SELECT metadata
        FROM {DB_SCHEMA}.t_db_data_source
        WHERE data_source_code = $1 AND is_deleted = FALSE
        LIMIT 1
    """
    row = await pool.fetchrow(sql, data_source_code)
    if not row:
        raise HTTPException(status_code=404, detail="Data source not found")
    metadata = row["metadata"]
    if isinstance(metadata, str):
        metadata = json.loads(metadata)
    url = metadata.get("url")
    delimiter = metadata.get("delimiter", ",")
    encoding = metadata.get("encoding", "utf-8")
    has_header = metadata.get("has_header", True)
    if not url:
        raise HTTPException(status_code=400, detail="No URL found in metadata")

    # Download the CSV file
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise HTTPException(status_code=400, detail=f"Failed to download CSV from URL: {url}")
            content = await resp.read()
    # Save to temp file
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
        tmp.write(content)
        temp_path = tmp.name

    try:
        df = pd.read_csv(
            temp_path,
            encoding=encoding,
            delimiter=delimiter,
            header=0 if has_header else None,
            nrows=1
        )
        columns = list(df.columns)
        file_name = os.path.basename(url)
        return {
            "table_name": os.path.splitext(file_name)[0],
            "columns": columns,
            "used_encoding": encoding,
            "used_delimiter": delimiter,
            "used_has_header": has_header
        }
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
