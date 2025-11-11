"""
Preview Schemas Endpoint for Postgres

This endpoint returns a list of schemas in the connected Postgres database.
It supports two flows:

### 1. Preview Schemas (First-Time, Direct Credentials)
- POST /api/v1/postgres_conn/preview_schemas
- Body: DataSourceTestIn (with direct DB credentials in `metadata`)
- Query Param: data_source_code (optional, omit for direct preview)
- Returns: List of schemas

### 2. Preview Schemas (Using Saved Data Source)
- POST /api/v1/postgres_conn/preview_schemas
- Body: DataSourceTestIn (can be minimal, only `reference_key` required)
- Query Param: data_source_code (required for lookup)
- Returns: List of schemas
"""

import logging
import os
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Dict, Any, List
import asyncpg
import ssl
from api.PostgreSQL_conn.schemas import DataSourceTestIn
import json
from api.utils import get_db_pool

# Setup logging
logger = logging.getLogger("preview_schemas")
logging.basicConfig(level=logging.INFO)

router = APIRouter(
    prefix="/api/v1/postgres_conn",
    tags=["PostgresConn"]
)

class SchemasPreviewOut(BaseModel):
    schemas: List[Dict[str, Any]]

@router.post(
    "/preview_schemas",
    response_model=SchemasPreviewOut,
    summary="Preview all schemas in the Postgres database",
    description="""
Example JSON to use for testing this endpoint:

```
{
  "reference_key": "postgres",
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
Returns a list of schemas with is_new/is_deleted flags.
"""
)

async def preview_schemas(
    payload: DataSourceTestIn,
    data_source_code: str = Query(None, description="Optional data source code for config lookup")
):
    logger.info(f"Incoming request: reference_key={payload.reference_key}, data_source_code={data_source_code}, app_code={getattr(payload, 'app_code', None)}")
    logger.info(f"Payload metadata: {getattr(payload, 'metadata', None)}")
    key = payload.reference_key.lower()
    if key != "postgres":
        logger.error("Invalid reference_key received.")
        raise HTTPException(status_code=400, detail="Only Postgres is supported for now.")

    meta = None

    # If data_source_code is provided, fetch metadata for that code
    # If not, use credentials from payload for direct preview
    try:
        if data_source_code:
            logger.info(f"Fetching metadata for data_source_code={data_source_code}")
            # Use get_db_pool() to connect to the admin DB (from utils.py)
            pool = await get_db_pool()
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    """
                    SELECT metadata
                    FROM kue.t_db_data_source
                    WHERE data_source_code = $1 AND is_active = TRUE AND is_deleted = FALSE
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
                    meta = json.loads(raw_meta)
                else:
                    meta = dict(raw_meta)
                logger.info(f"Parsed metadata: {meta}")
            except Exception as e:
                logger.exception("Failed to parse metadata from DB.")
                raise HTTPException(status_code=500, detail=f"Failed to parse metadata: {str(e)}")
        else:
            # Use credentials from payload for direct preview
            meta = payload.metadata if hasattr(payload, "metadata") else payload.dict()
    except Exception as e:
        logger.exception("Failed to fetch metadata.")
        raise HTTPException(status_code=500, detail=f"Failed to fetch metadata: {str(e)}")

    # No mapping: use meta as-is
    required_keys = ["host", "port", "name", "user", "password"]
    allowed_ssl_modes = ["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]
    if "ssl" in meta and meta["ssl"] not in allowed_ssl_modes:
        raise HTTPException(status_code=400, detail=f"Invalid ssl value: {meta['ssl']}. Allowed: {allowed_ssl_modes}")
    for k in required_keys:
        if k not in meta:
            logger.error(f"Missing required metadata field: {k}")
            raise HTTPException(status_code=400, detail=f"Missing required metadata field: {k}")

    # Connect and fetch schemas
    try:
        ssl = meta.get("ssl", "disable").lower()
        ssl_context = None

        if ssl == "disable":
            ssl_context = None
        elif ssl in ["allow", "prefer", "require"]:
            ssl_context = ssl.create_default_context()
        elif ssl in ["verify-ca", "verify-full"]:
            ssl_context = ssl.create_default_context()
        else:
            logger.error(f"Unsupported ssl value: {ssl}")
            raise HTTPException(status_code=400, detail=f"Unsupported ssl value: {ssl}")

        logger.info(f"Connecting to DB host={meta['host']} port={meta['port']} database={meta['name']} user={meta['user']}")
        conn = await asyncpg.connect(
            host=meta["host"],
            port=int(meta["port"]),
            database=meta["name"],
            user=meta["user"],
            password=meta["password"],
            ssl=ssl_context,
            timeout=10
        )
        rows = await conn.fetch("""
            SELECT schema_name
            FROM information_schema.schemata
            WHERE schema_name NOT IN ('pg_catalog', 'information_schema')
            ORDER BY schema_name
        """)
        await conn.close()
    except Exception as e:
        logger.exception("Database connection failed.")
        raise HTTPException(status_code=400, detail=f"Database connection failed: {str(e)}")

    db_schema_names = [row["schema_name"] for row in rows]

    # Filter schemas: only include those with at least one table
    schemas_out = []
    try:
        # Reconnect to DB for table checks (or reuse connection if possible)
        logger.info(f"Checking tables for each schema using host={meta['host']} port={meta['port']} database={meta['name']} user={meta['user']}")
        conn = await asyncpg.connect(
            host=meta["host"],
            port=int(meta["port"]),
            database=meta["name"],
            user=meta["user"],
            password=meta["password"],
            ssl=ssl_context,
            timeout=10
        )
        for schema_name in db_schema_names:
            logger.info(f"Checking tables for schema: {schema_name}")
            table_count_row = await conn.fetchrow(
                """
                SELECT COUNT(*) AS table_count
                FROM information_schema.tables
                WHERE table_schema = $1
                AND table_type = 'BASE TABLE'
                """,
                schema_name
            )
            logger.info(f"Schema: {schema_name}, table_count_row: {table_count_row}")
            if table_count_row and table_count_row["table_count"] > 0:
                schemas_out.append({
                    "schema_name": schema_name,
                    "description": "",
                    "is_new": True,
                    "is_deleted": False
                })
        await conn.close()
    except Exception as e:
        logger.exception("Failed to check tables for schemas.")
        raise HTTPException(status_code=500, detail=f"Failed to check tables for schemas: {str(e)}")

    return SchemasPreviewOut(schemas=schemas_out)
