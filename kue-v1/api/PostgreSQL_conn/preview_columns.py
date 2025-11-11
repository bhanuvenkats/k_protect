"""
Preview Columns Endpoint for Postgres

This endpoint returns a list of columns in a specified table of a schema in the connected Postgres database.
It is split from the monolithic preview endpoint for modularity and efficiency.

Usage:
- POST /api/v1/postgres_conn/preview_columns
- Body: DataSourceTestIn (same as in postgreSQL_conn.py)
- Query: schema_name (required), table_name (required), data_source_code (optional for config lookup)

Returns:
- List of columns: [{column_name, data_type, description, is_new, is_deleted}]
"""

import logging
import asyncpg
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Dict, Any, List, Optional
from api.utils import get_db_pool
from api.PostgreSQL_conn.schemas import DataSourceTestIn
import json

# Setup logging
logger = logging.getLogger("preview_columns")
logging.basicConfig(level=logging.INFO)

router = APIRouter(
    prefix="/api/v1/postgres_conn",
    tags=["PostgresConn"]
)

class TableColumnsPreviewOut(BaseModel):
    table_name: str
    description: str
    is_new: bool
    is_deleted: bool
    columns: List[Dict[str, Any]]
    keys: Dict[str, Any]

class SchemaTablesPreviewOut(BaseModel):
    schema_name: str
    description: str
    is_new: bool
    is_deleted: bool
    tables: List[TableColumnsPreviewOut]

class MultiSchemaTablesPreviewOut(BaseModel):
    schemas: List[SchemaTablesPreviewOut]

@router.post(
    "/preview_columns",
    response_model=MultiSchemaTablesPreviewOut,
    summary="Preview all columns in given tables of a schema in the Postgres database",
    description="Returns a list of columns with is_new/is_deleted flags for multiple tables, grouped by schema."
)
async def preview_columns(
    payload: DataSourceTestIn,
    schema_name: str = Query(..., description="Schema name to preview columns for"),
    table_name: str = Query(..., description="Table name to preview columns for"),
    data_source_code: Optional[str] = Query(None, description="Data source code for config lookup")
):
    from api.PostgreSQL_conn.preview_ontology_compare import compare_db_with_ontology

    key = payload.reference_key.lower()
    logger.info(f"Incoming request: reference_key={payload.reference_key}, data_source_code={data_source_code}, schema_name={schema_name}, table_name={table_name}, app_code={getattr(payload, 'app_code', None)}")
    logger.info(f"Payload metadata: {getattr(payload, 'metadata', None)}")
    if key != "postgres":
        logger.error("Invalid reference_key received.")
        raise HTTPException(status_code=400, detail="Only Postgres is supported for now.")

    # Use query parameter if present, otherwise fallback to body
    data_source_code = data_source_code or getattr(payload, "data_source_code", None)
    metadata = payload.metadata

    # --- STEP 1: If data_source_code is provided, retrieve metadata from t_db_data_source using admin DB connection via get_db_pool ---
    # This block fetches connection metadata for the given data_source_code.
    # It ensures we connect to the correct DB instance for previewing columns.
    if data_source_code:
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

    # --- STEP 2: Build DB structure for the requested schema/table ---
    # This block builds the live DB structure for the requested schema and table.
    # It fetches columns and keys from the actual database.
    db_structure = {}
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
        # Check if the schema exists in the DB
        schema_row = await conn.fetchrow("""
            SELECT schema_name
            FROM information_schema.schemata
            WHERE schema_name = $1
        """, schema_name)
        if schema_row:
            # Fetch columns for the given schema and table
            rows = await conn.fetch("""
                SELECT column_name, data_type, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = $1 AND table_name = $2
                ORDER BY ordinal_position
            """, schema_name, table_name)
            if rows:  # Only add the table to db_structure if it actually exists in the DB
                db_columns = {
                    row["column_name"]: {
                        "column_name": row["column_name"],
                        "data_type": row["data_type"],
                        "description": ""
                    } for row in rows
                }

                # Fetch keys/constraints for the given schema and table
                key_rows = await conn.fetch("""
                    SELECT
                        tc.constraint_type,
                        kcu.column_name,
                        kcu.ordinal_position,
                        tc.constraint_name,
                        ccu.table_schema AS foreign_table_schema,
                        ccu.table_name AS foreign_table_name,
                        ccu.column_name AS foreign_column_name
                    FROM information_schema.table_constraints AS tc
                    LEFT JOIN information_schema.key_column_usage AS kcu
                        ON tc.constraint_name = kcu.constraint_name
                        AND tc.table_schema = kcu.table_schema
                        AND tc.table_name = kcu.table_name
                    LEFT JOIN information_schema.constraint_column_usage AS ccu
                        ON tc.constraint_name = ccu.constraint_name
                        AND tc.table_schema = ccu.table_schema
                    WHERE tc.table_schema = $1
                        AND tc.table_name = $2
                        AND tc.constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY', 'UNIQUE')
                    ORDER BY tc.constraint_type, kcu.ordinal_position
                """, schema_name, table_name)

                # Parse keys
                raw_primary_key = []
                raw_unique_constraints = []
                raw_foreign_keys = []
                raw_indexes = []

                unique_constraints_map = {}
                for row in key_rows:
                    ctype = row["constraint_type"]
                    cname = row["column_name"]
                    constraint_name = row["constraint_name"]
                    if ctype == "PRIMARY KEY" and cname:
                        raw_primary_key.append(cname)
                    elif ctype == "UNIQUE" and cname:
                        if constraint_name not in unique_constraints_map:
                            unique_constraints_map[constraint_name] = []
                        unique_constraints_map[constraint_name].append(cname)
                    elif ctype == "FOREIGN KEY" and cname:
                        raw_foreign_keys.append({
                            "column": cname,
                            "foreign_table_schema": row["foreign_table_schema"],
                            "foreign_table_name": row["foreign_table_name"],
                            "foreign_column_name": row["foreign_column_name"]
                        })
                raw_unique_constraints = list(unique_constraints_map.values())

                # Fetch indexes for the table
                index_rows = await conn.fetch("""
                    SELECT
                        indexname,
                        indexdef
                    FROM pg_indexes
                    WHERE schemaname = $1 AND tablename = $2
                """, schema_name, table_name)
                for idx in index_rows:
                    indexdef = idx["indexdef"]
                    index_columns = []
                    import re
                    match = re.search(r"\((.*?)\)", indexdef)
                    if match:
                        cols = match.group(1)
                        index_columns = [c.strip().strip('"') for c in cols.split(",")]
                    raw_indexes.append({
                        "index_name": idx["indexname"],
                        "columns": index_columns
                    })

                keys_out = {
                    "primary_key": {
                        "description": "",
                        "columns": raw_primary_key
                    },
                    "unique_constraints": [
                        {
                            "description": "",
                            "columns": uc
                        } for uc in raw_unique_constraints
                    ],
                    "foreign_keys": [
                        {
                            "description": "",
                            **fk
                        } for fk in raw_foreign_keys
                    ],
                    "indexes": [
                        {
                            "description": "",
                            **idx
                        } for idx in raw_indexes
                    ]
                }

                db_structure = {
                    schema_name: {
                        "description": "",
                        "tables": {
                            table_name: {
                                "description": "",
                                "columns": db_columns,
                                "keys": keys_out
                            }
                        }
                    }
                }
            else:
                # Schema exists, but table does not: include schema with no tables
                db_structure = {
                    schema_name: {
                        "description": "",
                        "tables": {}
                    }
                }
        await conn.close()
    except Exception as e:
        logger.exception("Database connection failed.")
        raise HTTPException(status_code=400, detail=f"Database connection failed: {str(e)}")

    # --- STEP 3: Build ontology structure for the requested schema/table ---
    # This block fetches the ontology structure from kue.t_data_source_ontology for the given data_source_code and schema_name.
    # If no entry is found, ontology_structure will be empty, so all DB items will be marked as is_new.
    ontology_structure = {}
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
            if row and row["tables"]:
                existing_tables = json.loads(row["tables"])
                ontology_tables = {}
                for t in existing_tables:
                    tname = t.get("table_name")
                    # Build columns dict
                    columns_dict = {c["column_name"]: {k: v for k, v in c.items() if k != "column_name"} for c in t.get("columns", [])}
                    # Build keys dict
                    keys_dict = t.get("keys", {})
                    ontology_tables[tname] = {
                        "description": t.get("description", ""),
                        "columns": columns_dict,
                        "keys": keys_dict
                    }
                ontology_structure = {
                    schema_name: {
                        "description": "",
                        "tables": ontology_tables
                    }
                }
            else:
                ontology_structure = {}
    else:
        ontology_structure = {}

    # --- STEP 4: Compare and build unified response ---
    # This is the key step: we call compare_db_with_ontology to tag is_new and is_deleted for all schemas/tables/columns/keys.
    # If ontology_structure is empty, all DB items will be marked as is_new=True, is_deleted=False.
    schemas_out = compare_db_with_ontology(db_structure, ontology_structure)

    # Filter the result to only include the requested table (table_name)
    filtered_schemas = []
    for s in schemas_out:
        # Always include the schema if it contains the requested table, even if is_deleted is True
        # Fix: If multiple table objects with the same name exist (e.g., one deleted, one not), always prefer the deleted one.
        filtered_tables = []
        for t in s.get("tables", []):
            if t.get("table_name") == table_name:
                # If a deleted table is found, prefer it over a non-deleted one
                if t.get("is_deleted", False):
                    filtered_tables = [t]
                    break
                else:
                    filtered_tables.append(t)
        if filtered_tables:
            for t in filtered_tables:
                logger.info(f"DEBUG: Table object for response: {json.dumps(t, default=str)}")
            filtered_schemas.append(
                SchemaTablesPreviewOut(
                    schema_name=s["schema_name"],
                    description=s.get("description", ""),
                    is_new=s.get("is_new", True),
                    is_deleted=s.get("is_deleted", False) if "is_deleted" in s else False,
                    tables=[
                        TableColumnsPreviewOut(
                            table_name=t["table_name"],
                            description=t.get("description", ""),
                            is_new=t.get("is_new", True),
                            is_deleted=t.get("is_deleted", False) if "is_deleted" in t else False,
                            columns=[
                                {
                                    # Defensive: fallback to key if missing
                                    "column_name": c.get("column_name", ""),
                                    "data_type": c.get("data_type", ""),
                                    "description": c.get("description", ""),
                                    "is_new": c.get("is_new", True),
                                    "is_deleted": c.get("is_deleted", False)
                                }
                                for c in t.get("columns", [])
                            ],
                            keys=t.get("keys", {})
                        )
                        for t in filtered_tables
                    ]
                )
            )
    if not filtered_schemas:
        # If no schema/table found in either DB or ontology, return a 404 with a clear message
        raise HTTPException(status_code=404, detail="No table or schema exists for the given parameters.")
    return MultiSchemaTablesPreviewOut(
        schemas=filtered_schemas
    )
