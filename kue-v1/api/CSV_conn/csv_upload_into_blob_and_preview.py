"""
csv_upload_and_draft.py
Endpoints:
- /api/csv_conn/upload_csv (POST): Upload CSV file, show local file path.
- /api/csv_conn/save_as_draft (POST): Upload file to Azure Blob Storage, save metadata to DB, return blob URL.
"""

import os
import uuid
from datetime import datetime
from fastapi import APIRouter, File, UploadFile, Form, HTTPException
from typing import Optional, Any, Dict
import json
import logging
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv
from api.utils import get_db_pool, DB_SCHEMA
from api.CSV_conn.schemas import SaveAsDraftRequest, DataSourceResponse
import pandas as pd
from fastapi.responses import JSONResponse

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("csv_upload_and_draft")

# Load environment variables
load_dotenv()
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME")

# Log environment variable status for debugging
if not AZURE_STORAGE_CONNECTION_STRING:
    logger.error("AZURE_STORAGE_CONNECTION_STRING is missing or empty!")
else:
    logger.info(f"AZURE_STORAGE_CONNECTION_STRING loaded, length={len(AZURE_STORAGE_CONNECTION_STRING)}")
if not AZURE_STORAGE_CONTAINER_NAME:
    logger.error("AZURE_STORAGE_CONTAINER_NAME is missing or empty!")
else:
    logger.info(f"AZURE_STORAGE_CONTAINER_NAME loaded: {AZURE_STORAGE_CONTAINER_NAME}")

router = APIRouter(
    prefix="/api/csv_conn",
    tags=["CSVConn"]
)

async def upload_to_azure_blob_stream(file: UploadFile, filename: str) -> str:
    """
    Streams the uploaded file directly to Azure Blob Storage and returns the blob URL.

    Args:
        file (UploadFile): Uploaded file object.
        filename (str): Name to use for the blob in Azure.

    Returns:
        str: URL of the uploaded blob.

    Raises:
        HTTPException: If upload fails.
    """
    try:
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        container_client = blob_service_client.get_container_client(AZURE_STORAGE_CONTAINER_NAME)
        blob_client = container_client.get_blob_client(filename)
        # Read the file content asynchronously
        data = await file.read()
        blob_client.upload_blob(data, overwrite=True)
        blob_url = f"https://{blob_service_client.account_name}.blob.core.windows.net/{AZURE_STORAGE_CONTAINER_NAME}/{filename}"
        logger.info(f"File '{filename}' streamed to Azure Blob Storage at '{blob_url}'")
        return blob_url
    except Exception as e:
        logger.error(f"Failed to stream '{filename}' to Azure Blob Storage: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to upload to Azure Blob Storage: {e}")

from api.CSV_conn.csv_detect_csv_metadata import detect_csv_metadata

@router.post("/upload_to_blob", summary="Upload CSV to Azure Blob and return blob URL and file name, plus detected encoding, delimiter, has_header")
async def upload_to_blob(
    file: UploadFile = File(..., description="CSV file to upload")
) -> Dict[str, Any]:
    """
    Receives a CSV file upload, detects encoding, delimiter, and header row using robust detection logic,
    streams it to Azure Blob Storage, and returns the blob URL, file name, and detected metadata.
    Only allows files with .csv extension.

    Args:
        file (UploadFile): CSV file to upload.

    Returns:
        Dict[str, Any]: Blob URL, file name, encoding, delimiter, has_header, and detection confidences.
    """
    filename = file.filename
    logger.info(f"Starting upload_to_blob for file '{filename}'")

    # Check file extension
    if not filename.lower().endswith('.csv'):
        logger.error(f"Rejected file '{filename}': not a CSV")
        raise HTTPException(status_code=400, detail="Only .csv files are allowed.")

    # Use robust detection logic from csv_detect_csv_metadata.py
    detection = await detect_csv_metadata(file)
    logger.info(f"Detection result for '{filename}': {detection}")

    # Stream file directly to Azure Blob Storage
    url = await upload_to_azure_blob_stream(file, filename)
    logger.info(f"Uploaded file to Azure Blob Storage: {url}")

    response = {
        "blob_url": url,
        "file_name": filename,
        "encoding": detection["encoding"],
        "encoding_confidence": detection.get("encoding_confidence"),
        "encoding_alternatives": detection.get("encoding_alternatives"),
        "delimiter": detection["delimiter"],
        "delimiter_confidence": detection.get("delimiter_confidence"),
        "delimiter_alternatives": detection.get("delimiter_alternatives"),
        "has_header": detection["has_header"],
        "has_header_confidence": detection.get("has_header_confidence")
    }
    logger.info(f"Response for '{filename}': {response}")
    return response

# New endpoint: Preview CSV columns from URL in metadata using data_source_code
from fastapi import Query

@router.get("/preview_csv_from_blob", summary="Preview CSV file columns from URL in metadata using data_source_code")
async def preview_csv_from_blob(
    data_source_code: str = Query(..., description="Data source code to look up CSV metadata")
) -> JSONResponse:
    """
    Given a data_source_code, fetches the CSV config from t_db_data_source, downloads the file from the URL in metadata,
    and returns only the file name and columns (header).
    """
    import json
    import aiohttp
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
    url = metadata.get("blob_url") or metadata.get("url")
    if not url:
        raise HTTPException(status_code=400, detail="No URL found in metadata")
    file_name = os.path.basename(url)
    tmp_dir = os.path.join(os.path.dirname(__file__), "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_file_path = os.path.join(tmp_dir, file_name)
    # Download the CSV file from Azure Blob Storage using Azure SDK
    from urllib.parse import urlparse
    parsed = urlparse(url)
    path_parts = parsed.path.lstrip("/").split("/")
    if len(path_parts) < 2:
        logger.error(f"Invalid blob URL format: {url}")
        raise HTTPException(status_code=400, detail="Invalid blob URL format")
    container_name = path_parts[0]
    blob_name = "/".join(path_parts[1:])
    logger.info(f"Parsed container_name: {container_name}, blob_name: {blob_name}")
    try:
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        container_client = blob_service_client.get_container_client(container_name)
        blob_client = container_client.get_blob_client(blob_name)
        download_stream = blob_client.download_blob()
        with open(tmp_file_path, "wb") as f:
            f.write(download_stream.readall())
    except Exception as e:
        logger.error(f"Failed to download CSV from Azure Blob Storage: {e}")
        raise HTTPException(status_code=400, detail=f"Failed to download CSV from Azure Blob Storage: {e}")
    # Read columns using pandas
    try:
        df = pd.read_csv(tmp_file_path, nrows=0)
        columns = list(df.columns)
    finally:
        if os.path.exists(tmp_file_path):
            os.remove(tmp_file_path)
    return JSONResponse(content={"file_name": file_name, "columns": columns})
