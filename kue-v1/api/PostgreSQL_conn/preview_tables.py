"""
Preview Tables Endpoint for Postgres

This endpoint returns a list of tables in a specified schema of the connected Postgres database.
It is split from the monolithic preview endpoint for modularity and efficiency.

Usage:
- POST /api/v1/postgres_conn/preview_tables
- Body: DataSourceTestIn (same as in postgreSQL_conn.py)
- Query: schema_name (required), data_source_code (optional for config lookup)

Returns:
- { "schema_name": ..., "tables": [ ... ] }
"""

import logging
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Dict, Any, List
import asyncpg
from api.utils import get_db_pool
from api.PostgreSQL_conn.schemas import DataSourceTestIn
import json

# Setup logging
logger = logging.getLogger("preview_tables")
logging.basicConfig(level=logging.INFO)

router = APIRouter(
    prefix="/api/v1/postgres_conn",
    tags=["PostgresConn"]
)

from typing import Optional

class TablesPreviewOut(BaseModel):
    schema_name: str
    tables: List[Dict[str, Any]]
    total_count: int
    limit: int
    next_cursor: Optional[str] = None

@router.post(
    "/preview_tables",
    response_model=TablesPreviewOut,
    summary="Preview all tables in a given schema of the Postgres database",
    description="Returns a list of tables with is_new/is_deleted flags, and the schema name."
)
async def preview_tables(
    payload: DataSourceTestIn,
    schema_name: str = Query(..., description="Schema name to preview tables for"),
    data_source_code: str = Query(None, description="Data source code for config lookup"),
    limit: int = Query(100, description="Number of tables per page"),
    after: str = Query(None, description="Cursor for keyset pagination (last table_name from previous page)")
):
    key = payload.reference_key.lower()
    logger.info(f"Incoming request: reference_key={payload.reference_key}, data_source_code={data_source_code}, schema_name={schema_name}, app_code={getattr(payload, 'app_code', None)}")
    logger.info(f"Payload metadata: {getattr(payload, 'metadata', None)}")
    if key != "postgres":
        logger.error("Invalid reference_key received.")
        raise HTTPException(status_code=400, detail="Only Postgres is supported for now.")

    # Use query parameter if present, otherwise fallback to body
    data_source_code = data_source_code or getattr(payload, "data_source_code", None)
    metadata = payload.metadata

    # If data_source_code is provided, fetch metadata from config
    if data_source_code:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT metadata
                FROM kue.t_db_data_source
                WHERE data_source_code = $1 AND is_active = TRUE
                """,
                data_source_code
            )
            if not row or not row["metadata"]:
                logger.error("No active metadata found for the given data_source_code.")
                raise HTTPException(status_code=404, detail="No active metadata found for the given data_source_code.")
            raw_meta = row["metadata"]
            logger.info(f"Raw metadata from DB: {raw_meta}")
            try:
                if isinstance(raw_meta, str):
                    metadata = json.loads(raw_meta)
                else:
                    metadata = dict(raw_meta)
                logger.info(f"Parsed metadata: {metadata}")
            except Exception as e:
                logger.exception("Failed to parse metadata from DB.")
                raise HTTPException(status_code=500, detail=f"Failed to parse metadata: {str(e)}")

    # No mapping: use metadata as-is
    required_keys = ["host", "port", "name", "user", "password"]
    allowed_ssl_modes = ["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]
    if "ssl" in metadata and metadata["ssl"] not in allowed_ssl_modes:
        raise HTTPException(status_code=400, detail=f"Invalid ssl value: {metadata['ssl']}. Allowed: {allowed_ssl_modes}")
    for k in required_keys:
        if k not in metadata:
            logger.error(f"Missing required metadata field: {k}")
            raise HTTPException(status_code=400, detail=f"Missing required metadata field: {k}")

    # Connect to target DB using metadata
    try:
        ssl = metadata.get("ssl", "disable").lower()
        ssl_context = None
        if ssl == "disable":
            ssl_context = None
        elif ssl in ["allow", "prefer", "require"]:
            ssl_context = asyncpg.create_ssl_context()
        elif ssl in ["verify-ca", "verify-full"]:
            ssl_context = asyncpg.create_ssl_context()
        else:
            logger.error(f"Unsupported ssl value: {ssl}")
            raise HTTPException(status_code=400, detail=f"Unsupported ssl value: {ssl}")

        logger.info(f"Connecting to target DB host={metadata['host']} port={metadata['port']} database={metadata['name']} user={metadata['user']}")
        conn = await asyncpg.connect(
            host=metadata["host"],
            port=int(metadata["port"]),
            database=metadata["name"],
            user=metadata["user"],
            password=metadata["password"],
            ssl=ssl_context,
            timeout=10
        )
        total_row = await conn.fetchrow("""
            SELECT COUNT(*) AS total_count
            FROM information_schema.tables
            WHERE table_schema = $1
            AND table_type = 'BASE TABLE'
        """, schema_name)
        total_count = total_row["total_count"] if total_row else 0

        # Keyset pagination: fetch tables after the cursor
        if after:
            rows = await conn.fetch("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = $1
                AND table_type = 'BASE TABLE'
                AND table_name > $2
                ORDER BY table_name
                LIMIT $3
            """, schema_name, after, limit)
        else:
            rows = await conn.fetch("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = $1
                AND table_type = 'BASE TABLE'
                ORDER BY table_name
                LIMIT $2
            """, schema_name, limit)
        db_table_names = [row["table_name"] for row in rows]
        await conn.close()

        # No special handling for empty tables; just return the result as normal
    except Exception as e:
        logger.exception("Database connection failed.")
        raise HTTPException(status_code=400, detail=f"Database connection failed: {str(e)}")

    # If data_source_code is provided, compare with ontology to set is_new/is_deleted
    tables_out = []
    if data_source_code:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT tables
                FROM kue.t_data_source_ontology
                WHERE data_source_code = $1 AND schema_name = $2
                """,
                data_source_code,
                schema_name
            )
            existing_tables = []
            if row and row["tables"]:
                existing_tables = json.loads(row["tables"])
            existing_table_names = {t["table_name"] for t in existing_tables}

        # Mark deleted tables
        for table_name in existing_table_names:
            if table_name not in db_table_names:
                tables_out.append({
                    "table_name": table_name,
                    "description": "",
                    "is_new": False,
                    "is_deleted": True
                })

        # Mark new/existing tables
        for table_name in db_table_names:
            is_new = table_name not in existing_table_names
            tables_out.append({
                "table_name": table_name,
                "description": "",
                "is_new": is_new,
                "is_deleted": False
            })
    else:
        # First time: all tables are new
        for table_name in db_table_names:
            tables_out.append({
                "table_name": table_name,
                "description": "",
                "is_new": True,
                "is_deleted": False
            })

    # Set next_cursor for pagination
    next_cursor = db_table_names[-1] if db_table_names else None

    return TablesPreviewOut(
        schema_name=schema_name,
        tables=tables_out,
        total_count=total_count,
        limit=limit,
        next_cursor=next_cursor
    )
