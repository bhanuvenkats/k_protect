import logging
from fastapi import APIRouter, HTTPException, Request
from typing import Dict, Any
from api.utils import get_db_pool
from datetime import datetime
import json
import traceback

# Configure logging
logger = logging.getLogger("save_ontology")
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
handler.setFormatter(formatter)
if not logger.hasHandlers():
    logger.addHandler(handler)

router = APIRouter(
    prefix="/api/v1/postgres_conn",
    tags=["PostgresConn"]
)

def filter_deleted_table(table):
    if not isinstance(table, dict):
        return table
    filtered_table = {k: v for k, v in table.items() if k not in ("is_new", "is_deleted")}
    # Filter columns
    if "columns" in filtered_table and isinstance(filtered_table["columns"], list):
        filtered_table["columns"] = [
            filter_deleted_table(col)
            for col in filtered_table["columns"]
            if not (isinstance(col, dict) and col.get("is_deleted", False))
        ]
    # Filter keys
    if "keys" in filtered_table and isinstance(filtered_table["keys"], dict):
        new_keys = {}
        for key_type, key_val in filtered_table["keys"].items():
            if isinstance(key_val, list):
                new_keys[key_type] = [
                    filter_deleted_table(key)
                    for key in key_val
                    if not (isinstance(key, dict) and key.get("is_deleted", False))
                ]
            elif isinstance(key_val, dict):
                if not key_val.get("is_deleted", False):
                    new_keys[key_type] = filter_deleted_table(key_val)
            else:
                new_keys[key_type] = key_val
        filtered_table["keys"] = new_keys
    return filtered_table

def filter_deleted_tables(tables):
    return [
        filter_deleted_table(table)
        for table in tables
        if not (isinstance(table, dict) and table.get("is_deleted", False))
    ]

@router.post(
    "/save_ontology",
    summary="Save ontology for schemas/tables/columns from raw UI JSON",
    description="Accepts the full JSON payload from UI (with 'schemas': [...]) and upserts each schema's tables into kue.t_data_source_ontology with versioning and is_active logic."
)
async def save_ontology(request: Request):
    try:
        payload: Dict[str, Any] = await request.json()
        logger.info("Received payload: %s", json.dumps(payload)[:1000])  # Log first 1000 chars for brevity
        if "schemas" not in payload or not isinstance(payload["schemas"], list):
            logger.error("Payload missing 'schemas' list.")
            raise HTTPException(status_code=400, detail="Payload must contain a 'schemas' list.")
        data_source_code = payload.get("data_source_code", None)
        pool = await get_db_pool()
        schemas_results = []
        async with pool.acquire() as conn:
            for schema in payload["schemas"]:
                logger.info("Processing schema: %s", schema.get("schema_name"))
                schema_data_source_code = schema.get("data_source_code", data_source_code)
                if not schema_data_source_code or not str(schema_data_source_code).strip():
                    logger.error("Missing data_source_code for schema: %s", schema)
                    raise HTTPException(status_code=400, detail="Each schema must have a non-empty 'data_source_code' (either at the top level or in each schema).")
                schema_name = schema.get("schema_name")
                description = schema.get("description", "")
                tables = schema.get("tables", [])

                # Helper to recursively check for is_deleted=True anywhere in tables/columns/keys
                def has_is_deleted(obj):
                    if isinstance(obj, dict):
                        for k, v in obj.items():
                            if k == "is_deleted" and v is True:
                                logger.info("Found is_deleted=True at key: %s", k)
                                return True
                            if has_is_deleted(v):
                                return True
                    elif isinstance(obj, list):
                        for item in obj:
                            if has_is_deleted(item):
                                return True
                    return False

                is_deleted_present = has_is_deleted(tables)
                logger.info("Schema '%s': is_deleted_present=%s", schema_name, is_deleted_present)

                # Remove is_new and is_deleted from tables, columns, and keys recursively
                def clean_table(table):
                    if not isinstance(table, dict):
                        return table
                    table = {k: v for k, v in table.items() if k not in ("is_new", "is_deleted")}
                    if "columns" in table and isinstance(table["columns"], list):
                        table["columns"] = [
                            clean_table(col)
                            for col in table["columns"]
                        ]
                    if "keys" in table and isinstance(table["keys"], dict):
                        for key_type, key_val in table["keys"].items():
                            if isinstance(key_val, list):
                                table["keys"][key_type] = [
                                    clean_table(key)
                                    for key in key_val
                                ]
                            elif isinstance(key_val, dict):
                                table["keys"][key_type] = clean_table(key_val)
                    return table

                # Query for the latest version for this (data_source_code, schema_name)
                try:
                    row = await conn.fetchrow(
                        """
                        SELECT id, version, is_active FROM kue.t_data_source_ontology
                        WHERE data_source_code = $1 AND schema_name = $2
                        ORDER BY version DESC LIMIT 1
                        """,
                        str(schema_data_source_code),
                        schema_name
                    )
                except Exception as db_query_exc:
                    logger.error("DB query error for schema '%s': %s", schema_name, traceback.format_exc())
                    raise HTTPException(status_code=500, detail=f"DB query error for schema '{schema_name}': {db_query_exc}")

                if row is None:
                    # No row exists, insert with version=1, is_active=true
                    try:
                        cleaned_tables = [clean_table(t) for t in tables]
                        tables_jsonb = json.dumps(cleaned_tables)
                        await conn.execute(
                            """
                            INSERT INTO kue.t_data_source_ontology
                            (data_source_code, schema_name, tables, created_at, schema_description, version, is_active)
                            VALUES ($1, $2, $3::jsonb, $4, $5, 1, TRUE)
                            """,
                            str(schema_data_source_code),
                            schema_name,
                            tables_jsonb,
                            datetime.utcnow(),
                            description
                        )
                        logger.info("Inserted new schema '%s' with version=1 and is_active=true.", schema_name)
                        schemas_results.append({
                            "schema_name": schema_name,
                            "action": "inserted",
                            "version": 1,
                            "is_active": True
                        })
                    except Exception as db_insert_exc:
                        logger.error("DB insert error for schema '%s': %s", schema_name, traceback.format_exc())
                        raise HTTPException(status_code=500, detail=f"DB insert error for schema '{schema_name}': {db_insert_exc}")
                else:
                    current_version = row["version"]
                    current_id = row["id"]
                    if not is_deleted_present:
                        # No is_deleted, update the latest row (keep version, is_active)
                        try:
                            cleaned_tables = [clean_table(t) for t in tables]
                            tables_jsonb = json.dumps(cleaned_tables)
                            await conn.execute(
                                """
                                UPDATE kue.t_data_source_ontology
                                SET tables = $1::jsonb,
                                    schema_description = $2,
                                    created_at = $3
                                WHERE id = $4
                                """,
                                tables_jsonb,
                                description,
                                datetime.utcnow(),
                                current_id
                            )
                            logger.info("Updated schema '%s' at version=%d, is_active=true.", schema_name, current_version)
                            schemas_results.append({
                                "schema_name": schema_name,
                                "action": "updated",
                                "version": current_version,
                                "is_active": True
                            })
                        except Exception as db_update_exc:
                            logger.error("DB update error for schema '%s': %s", schema_name, traceback.format_exc())
                            raise HTTPException(status_code=500, detail=f"DB update error for schema '{schema_name}': {db_update_exc}")
                    else:
                        # is_deleted present, bump version, insert new row, deactivate previous
                        new_version = current_version + 1
                        try:
                            # Deactivate previous versions
                            await conn.execute(
                                """
                                UPDATE kue.t_data_source_ontology
                                SET is_active = FALSE
                                WHERE data_source_code = $1 AND schema_name = $2
                                """,
                                str(schema_data_source_code),
                                schema_name
                            )
                            logger.info("Deactivated previous versions for schema '%s'.", schema_name)
                            # Filter out is_deleted:true items, then clean
                            filtered_tables = filter_deleted_tables(tables)
                            cleaned_tables = [clean_table(t) for t in filtered_tables]
                            tables_jsonb = json.dumps(cleaned_tables)
                            # Insert new version
                            await conn.execute(
                                """
                                INSERT INTO kue.t_data_source_ontology
                                (data_source_code, schema_name, tables, created_at, schema_description, version, is_active)
                                VALUES ($1, $2, $3::jsonb, $4, $5, $6, TRUE)
                                """,
                                str(schema_data_source_code),
                                schema_name,
                                tables_jsonb,
                                datetime.utcnow(),
                                description,
                                new_version
                            )
                            logger.info("Inserted new version=%d for schema '%s' and set is_active=true.", new_version, schema_name)
                            schemas_results.append({
                                "schema_name": schema_name,
                                "action": "version_bumped",
                                "version": new_version,
                                "is_active": True
                            })
                        except Exception as db_version_exc:
                            logger.error("DB version bump error for schema '%s': %s", schema_name, traceback.format_exc())
                            raise HTTPException(status_code=500, detail=f"DB version bump error for schema '{schema_name}': {db_version_exc}")
        logger.info("Ontology save completed for %d schemas.", len(schemas_results))
        return {
            "status": "success",
            "schemas_results": schemas_results,
            "count": len(schemas_results),
            "message": "Ontology save completed. See schemas_results for details."
        }
    except Exception as exc:
        logger.error("Unhandled error in save_ontology: %s", traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Unhandled error in save_ontology: {exc}")

# To use: include this router in your FastAPI app (already done in main.py)
