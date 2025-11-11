from fastapi import APIRouter, HTTPException
from typing import Dict, List, Any
import importlib

from api.PostgreSQL_conn.schemas import (
    DataSourceTestIn,
    ForeignKeyMeta,
    UniqueConstraintMeta,
    PrimaryKeyMeta,
    CheckConstraintMeta,
    IndexMeta,
    TableMeta,
    SchemaMeta,
    DataSourceTestOut
)

# Router setup for Postgres connection endpoints
router = APIRouter(
    prefix="/api/v1/postgres_conn",
    tags=["PostgresConn"]
)

# --- Data Models ---

from api.bu.postgreSQL.utils1 import has_deletions
from api.utils import get_db_pool, DB_SCHEMA

# --- Metadata Fetching & Preview Logic ---

async def fetch_postgres_metadata(meta):
    # (Unchanged, see previous code for full implementation)
    # No changes needed here for constraint deletion logic
    key_map = {
        "db_host": "host",
        "db_port": "port",
        "db_name": "database",
        "db_user": "user",
        "db_password": "password",
        "db_ssl": "sslmode"
    }
    meta = dict(meta)
    for db_key, std_key in key_map.items():
        if db_key in meta:
            meta[std_key] = meta[db_key]
    required_keys = ["host", "port", "database", "user", "password"]
    allowed_ssl_modes = ["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]
    if "sslmode" in meta and meta["sslmode"] not in allowed_ssl_modes:
        raise HTTPException(status_code=400, detail=f"Invalid sslmode value: {meta['sslmode']}. Allowed: {allowed_ssl_modes}")
    for k in required_keys:
        if k not in meta:
            raise HTTPException(status_code=400, detail=f"Missing required metadata field: {k}")
    try:
        pool = await get_db_pool()
        async with pool.acquire() as conn:
            schemas = await conn.fetch("""
                SELECT schema_name
                FROM information_schema.schemata
                WHERE schema_name NOT IN ('pg_catalog', 'information_schema')
                ORDER BY schema_name
            """)
            schema_list = []
            for schema_row in schemas:
                schema_name = schema_row["schema_name"]
                tables = await conn.fetch("""
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = $1
                    AND table_type = 'BASE TABLE'
                    ORDER BY table_name
                """, schema_name)
                table_list = []
                for table_row in tables:
                    table_name = table_row["table_name"]
                    columns = await conn.fetch("""
                        SELECT column_name, data_type, is_nullable, column_default
                        FROM information_schema.columns
                        WHERE table_schema = $1 AND table_name = $2
                        ORDER BY ordinal_position
                    """, schema_name, table_name)
                    column_list = [{
                        "column_name": c["column_name"],
                        "data_type": c["data_type"],
                        "description": "",
                        "not_null": c["is_nullable"] == "NO",
                        "default": c["column_default"]
                    } for c in columns]

                    # Primary keys
                    pk_rows = await conn.fetch("""
                        SELECT kcu.column_name, tc.constraint_name
                        FROM information_schema.table_constraints tc
                        JOIN information_schema.key_column_usage kcu
                          ON tc.constraint_name = kcu.constraint_name
                          AND tc.table_schema = kcu.table_schema
                        WHERE tc.table_schema = $1
                          AND tc.table_name = $2
                          AND tc.constraint_type = 'PRIMARY KEY'
                        ORDER BY kcu.ordinal_position
                    """, schema_name, table_name)
                    pk_columns = [r["column_name"] for r in pk_rows]
                    pk_constraint_name = pk_rows[0]["constraint_name"] if pk_rows else ""
                    primary_keys = []
                    if pk_columns:
                        primary_keys.append(PrimaryKeyMeta(
                            columns=pk_columns,
                            description="",
                            is_new=False,
                            is_deleted=False
                        ))

                    # Unique constraints (may be composite)
                    uq_rows = await conn.fetch("""
                        SELECT tc.constraint_name, kcu.column_name
                        FROM information_schema.table_constraints tc
                        JOIN information_schema.key_column_usage kcu
                          ON tc.constraint_name = kcu.constraint_name
                          AND tc.table_schema = kcu.table_schema
                        WHERE tc.table_schema = $1
                          AND tc.table_name = $2
                          AND tc.constraint_type = 'UNIQUE'
                        ORDER BY tc.constraint_name, kcu.ordinal_position
                    """, schema_name, table_name)
                    unique_map = {}
                    for uq in uq_rows:
                        unique_map.setdefault(uq["constraint_name"], []).append(uq["column_name"])
                    unique_constraints = [
                        UniqueConstraintMeta(
                            constraint_name=uc_name,
                            columns=uc_cols,
                            description="",
                            is_new=False,
                            is_deleted=False
                        )
                        for uc_name, uc_cols in unique_map.items()
                    ]

                    # Check constraints
                    check_rows = await conn.fetch("""
                        SELECT con.conname AS constraint_name, pg_get_constraintdef(con.oid) AS expression
                        FROM pg_constraint con
                        INNER JOIN pg_class rel ON rel.oid = con.conrelid
                        INNER JOIN pg_namespace nsp ON nsp.oid = con.connamespace
                        WHERE con.contype = 'c'
                          AND nsp.nspname = $1
                          AND rel.relname = $2
                    """, schema_name, table_name)
                    check_constraints = [
                        CheckConstraintMeta(
                            constraint_name=row["constraint_name"],
                            expression=row["expression"],
                            description="",
                            is_new=False,
                            is_deleted=False
                        )
                        for row in check_rows
                    ]

                    # Indexes (including unique and primary)
                    index_rows = await conn.fetch("""
                        SELECT
                            idx.relname AS indexname,
                            ARRAY(
                                SELECT pg_get_indexdef(idx.oid, k + 1, TRUE)
                                FROM generate_subscripts(ind.indkey, 1) AS k
                                ORDER BY k
                            ) AS columns,
                            ind.indisunique AS is_unique,
                            ind.indisprimary AS is_primary
                        FROM pg_index ind
                        JOIN pg_class tbl ON tbl.oid = ind.indrelid
                        JOIN pg_class idx ON idx.oid = ind.indexrelid
                        JOIN pg_namespace nsp ON nsp.oid = tbl.relnamespace
                        WHERE nsp.nspname = $1
                          AND tbl.relname = $2
                    """, schema_name, table_name)
                    indexes = [
                        IndexMeta(
                            index_name=row["indexname"],
                            columns=row["columns"],
                            is_unique=row["is_unique"],
                            is_primary=row["is_primary"],
                            is_new=False,
                            is_deleted=False
                        )
                        for row in index_rows
                    ]

                    table_list.append({
                        "table_name": table_name,
                        "columns": column_list,
                        "primary_keys": primary_keys,
                        "unique_constraints": unique_constraints,
                        "foreign_keys": [],  # will be filled below
                        "check_constraints": check_constraints,
                        "indexes": indexes
                    })

                # Fetch all foreign keys for this schema (composite support)
                fk_rows = await conn.fetch("""
                    SELECT
                        tc.table_name,
                        tc.constraint_name,
                        kcu.column_name,
                        ccu.table_name AS foreign_table_name,
                        ccu.column_name AS foreign_column_name,
                        kcu.ordinal_position
                    FROM
                        information_schema.table_constraints AS tc
                        JOIN information_schema.key_column_usage AS kcu
                          ON tc.constraint_name = kcu.constraint_name
                          AND tc.table_schema = kcu.table_schema
                        JOIN information_schema.constraint_column_usage AS ccu
                          ON ccu.constraint_name = tc.constraint_name
                          AND ccu.table_schema = tc.table_schema
                    WHERE tc.constraint_type = 'FOREIGN KEY'
                      AND tc.table_schema = $1
                    ORDER BY tc.table_name, tc.constraint_name, kcu.ordinal_position
                """, schema_name)
                fk_map = {}
                for fk in fk_rows:
                    key = (fk["table_name"], fk["constraint_name"])
                    if key not in fk_map:
                        fk_map[key] = {
                            "constraint_name": fk["constraint_name"],
                            "columns": [],
                            "references_table": fk["foreign_table_name"],
                            "references_columns": [],
                            "mapping": {}
                        }
                    if fk["column_name"] not in fk_map[key]["columns"]:
                        fk_map[key]["columns"].append(fk["column_name"])
                    if fk["foreign_column_name"] not in fk_map[key]["references_columns"]:
                        fk_map[key]["references_columns"].append(fk["foreign_column_name"])
                    fk_map[key]["mapping"][fk["column_name"]] = {
                        "table": fk["foreign_table_name"],
                        "column": fk["foreign_column_name"]
                    }
                table_fk_map = {}
                for (table_name, _), fk_obj in fk_map.items():
                    table_fk_map.setdefault(table_name, []).append(fk_obj)
                for t in table_list:
                    t["foreign_keys"] = table_fk_map.get(t["table_name"], [])
                table_objs = []
                for t in table_list:
                    fk_objs = [ForeignKeyMeta(**fk) for fk in t["foreign_keys"]]
                    merged_mapping = {}
                    for fk in fk_objs:
                        merged_mapping.update(fk.mapping)
                    pk_objs = t.get("primary_keys", [])
                    uq_objs = t.get("unique_constraints", [])
                    table_objs.append(
                        TableMeta(
                            table_name=t["table_name"],
                            columns=t["columns"],
                            primary_keys=pk_objs,
                            unique_constraints=uq_objs,
                            foreign_keys=fk_objs,
                            foreign_key_mappings=merged_mapping,
                            check_constraints=t.get("check_constraints", []),
                            indexes=t.get("indexes", [])
                        )
                    )
                schema_list.append(SchemaMeta(schema_name=schema_name, tables=table_objs))
            return schema_list
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error introspecting Postgres: {str(e)}")

# --- Preview Endpoint ---

from fastapi import Query

@router.post(
    "/preview",
    response_model=DataSourceTestOut,
    summary="Preview Data Source Connection",
    description="""
Preview connection to the data source and fetch schemas, tables, and columns.
Adds is_new flags for schemas/tables/columns by comparing with existing ontology for the given data_source_code.

**First-Time Preview:**
- The admin enters connection details (host, port, db_name, user, password, db_ssl, etc.) in the UI.
- The UI calls the /preview endpoint **without** a data_source_code.
- The backend connects to the database using the provided metadata and returns the schemas/tables/columns (all marked as is_new=True, since there is no ontology yet).

**Subsequent Previews:**
- The UI retrieves the metadata (host, port, db_name, etc.) from kue.t_db_data_source by matching the data_source_code.
- The UI calls /preview with the data_source_code as a query parameter (no need to send metadata in the body).
- The backend fetches the metadata from the config table using the data_source_code, then fetches the current structure from the database and compares it with the ontology for that data_source_code, marking is_new=True for new schemas/tables/columns and is_new=False for existing ones.

Does NOT store the result in t__data_source_analogy_schema.
Supports: Postgres only.
"""
)
async def preview_data_source_connection(
    payload: DataSourceTestIn,
    data_source_code: str = Query(None, description="Data source code for subsequent previews")
):
    key = payload.reference_key.lower()
    if key != "postgres":
        raise HTTPException(status_code=400, detail="Only Postgres is supported for now.")

    # Use query parameter if present, otherwise fallback to body
    data_source_code = data_source_code or getattr(payload, "data_source_code", None)
    metadata = payload.metadata

    if not data_source_code:
        # First time: use provided metadata
        schema_list = await fetch_postgres_metadata(metadata)
        for schema in schema_list:
            schema.is_new = True
            for table in schema.tables:
                table.is_new = True
                for col in table.columns:
                    col["is_new"] = True
                    col["is_deleted"] = False
        return DataSourceTestOut(schemas=schema_list)

    # For subsequent previews: always fetch metadata from config using data_source_code, and only if is_active is true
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
            raise HTTPException(status_code=404, detail="No active metadata found for the given data_source_code.")
        import json
        metadata = json.loads(row["metadata"])

    schema_list = await fetch_postgres_metadata(metadata)

    pool = await get_db_pool()
    import json
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT schema_name, tables
            FROM kue.t_data_source_ontology
            WHERE data_source_code = $1
            """,
            data_source_code
        )
        existing = {row["schema_name"]: json.loads(row["tables"]) for row in rows}

    db_schema_names = {schema.schema_name for schema in schema_list}

    for schema_name, tables in existing.items():
        if schema_name not in db_schema_names:
            deleted_tables = []
            for t in tables:
                deleted_columns = []
                for c in t.get("columns", []):
                    col = {
                        "column_name": c["column_name"],
                        "data_type": c.get("data_type", ""),
                        "description": c.get("description", ""),
                        "is_new": False,
                        "is_deleted": True
                    }
                    deleted_columns.append(col)
                deleted_tables.append(TableMeta(
                    table_name=t["table_name"],
                    description=t.get("description", ""),
                    is_new=False,
                    is_deleted=True,
                    columns=deleted_columns,
                    primary_keys=t.get("primary_keys", []),
                    unique_constraints=t.get("unique_constraints", []),
                    foreign_keys=[],
                    foreign_key_mappings={},
                    check_constraints=t.get("check_constraints", []),
                    indexes=t.get("indexes", [])
                ))
            schema_list.append(SchemaMeta(
                schema_name=schema_name,
                description="",
                is_new=False,
                is_deleted=True,
                tables=deleted_tables
            ))
        else:
            db_schema = next(s for s in schema_list if s.schema_name == schema_name)
            db_table_names = {t.table_name for t in db_schema.tables}
            for t in tables:
                if t["table_name"] not in db_table_names:
                    deleted_columns = []
                    for c in t.get("columns", []):
                        col = {
                            "column_name": c["column_name"],
                            "data_type": c.get("data_type", ""),
                            "description": c.get("description", ""),
                            "is_new": False,
                            "is_deleted": True
                        }
                        deleted_columns.append(col)
                    db_schema.tables.append(TableMeta(
                        table_name=t["table_name"],
                        description=t.get("description", ""),
                        is_new=False,
                        is_deleted=True,
                        columns=deleted_columns,
                        primary_keys=t.get("primary_keys", []),
                        unique_constraints=t.get("unique_constraints", []),
                        foreign_keys=[],
                        foreign_key_mappings={},
                        check_constraints=t.get("check_constraints", []),
                        indexes=t.get("indexes", [])
                    ))
                else:
                    db_table = next(tb for tb in db_schema.tables if tb.table_name == t["table_name"])
                    db_column_names = {c["column_name"] for c in db_table.columns}
                    for c in t.get("columns", []):
                        if c["column_name"] not in db_column_names:
                            col = {
                                "column_name": c["column_name"],
                                "data_type": c.get("data_type", ""),
                                "description": c.get("description", ""),
                                "is_new": False,
                                "is_deleted": True
                            }
                            db_table.columns.append(col)

    for schema in schema_list:
        schema_name = schema.schema_name
        schema.is_new = schema_name not in existing
        # Ensure is_deleted is False for new schemas
        if schema.is_new:
            schema.is_deleted = False
        else:
            schema.is_deleted = False if schema_name in db_schema_names else True
        for table in schema.tables:
            table_name = table.table_name
            table.is_new = schema.is_new or not any(t["table_name"] == table_name for t in existing.get(schema_name, []))
            # Ensure is_deleted is False for new tables
            if table.is_new:
                table.is_deleted = False
            else:
                table.is_deleted = False if table_name in {t["table_name"] for t in existing.get(schema_name, [])} else True
            existing_columns = set()
            existing_table = None
            if not table.is_new and schema_name in existing:
                existing_table = next((t for t in existing[schema_name] if t["table_name"] == table_name), None)
                if existing_table:
                    existing_columns = {c["column_name"] for c in existing_table["columns"]}
            for col in table.columns:
                col["is_new"] = table.is_new or col["column_name"] not in existing_columns
                if col["is_new"]:
                    col["is_deleted"] = False
                else:
                    col["is_deleted"] = False if col["column_name"] in existing_columns else True

            # --- PRIMARY KEYS ---
            db_pk = table.primary_keys[0] if table.primary_keys else None
            existing_pk = None
            if existing_table and existing_table.get("primary_keys"):
                existing_pk = existing_table["primary_keys"][0]
            if db_pk and existing_pk:
                db_pk.is_new = False
                db_pk.is_deleted = False
            elif db_pk and not existing_pk:
                db_pk.is_new = True
                db_pk.is_deleted = False
            elif not db_pk and existing_pk:
                table.primary_keys.append(PrimaryKeyMeta(
                    columns=existing_pk["columns"],
                    description=existing_pk.get("description", ""),
                    is_new=False,
                    is_deleted=True
                ))
            # Ensure is_deleted is False for new PKs
            if db_pk and db_pk.is_new:
                db_pk.is_deleted = False

            # --- UNIQUE CONSTRAINTS ---
            db_ucs = {uc.constraint_name: uc for uc in table.unique_constraints}
            existing_ucs = {}
            if existing_table and existing_table.get("unique_constraints"):
                for uc in existing_table["unique_constraints"]:
                    existing_ucs[uc["constraint_name"]] = uc

            for uc_name, db_uc in db_ucs.items():
                if uc_name in existing_ucs:
                    db_uc.is_new = False
                    db_uc.is_deleted = False
                else:
                    db_uc.is_new = True
                    db_uc.is_deleted = False
                # Ensure is_deleted is False for new unique constraints
                if db_uc.is_new:
                    db_uc.is_deleted = False
            for uc_name, ex_uc in existing_ucs.items():
                if uc_name not in db_ucs:
                    table.unique_constraints.append(UniqueConstraintMeta(
                        constraint_name=ex_uc["constraint_name"],
                        columns=ex_uc["columns"],
                        description=ex_uc.get("description", ""),
                        is_new=False,
                        is_deleted=True
                    ))

            # --- FOREIGN KEYS ---
            db_fks = {fk.constraint_name: fk for fk in table.foreign_keys}
            existing_fks = {}
            if existing_table and existing_table.get("foreign_keys"):
                for fk in existing_table["foreign_keys"]:
                    existing_fks[fk["constraint_name"]] = fk

            for fk_name, db_fk in db_fks.items():
                if fk_name in existing_fks:
                    db_fk.is_new = False
                    db_fk.is_deleted = False
                else:
                    db_fk.is_new = True
                    db_fk.is_deleted = False
                # Ensure is_deleted is False for new foreign keys
                if db_fk.is_new:
                    db_fk.is_deleted = False
            for fk_name, ex_fk in existing_fks.items():
                if fk_name not in db_fks:
                    table.foreign_keys.append(ForeignKeyMeta(
                        constraint_name=ex_fk["constraint_name"],
                        columns=ex_fk["columns"],
                        references_table=ex_fk["references_table"],
                        references_columns=ex_fk["references_columns"],
                        mapping=ex_fk.get("mapping", {}),
                        description=ex_fk.get("description", ""),
                        is_new=False,
                        is_deleted=True
                    ))

            # --- CHECK CONSTRAINTS ---
            db_ccs = {cc.constraint_name: cc for cc in getattr(table, "check_constraints", [])}
            existing_ccs = {}
            if existing_table and existing_table.get("check_constraints"):
                for cc in existing_table["check_constraints"]:
                    existing_ccs[cc["constraint_name"]] = cc

            for cc_name, db_cc in db_ccs.items():
                if cc_name in existing_ccs:
                    db_cc.is_new = False
                    db_cc.is_deleted = False
                else:
                    db_cc.is_new = True
                    db_cc.is_deleted = False
                # Ensure is_deleted is False for new check constraints
                if db_cc.is_new:
                    db_cc.is_deleted = False
            for cc_name, ex_cc in existing_ccs.items():
                if cc_name not in db_ccs:
                    table.check_constraints.append(CheckConstraintMeta(
                        constraint_name=ex_cc["constraint_name"],
                        expression=ex_cc.get("expression", ""),
                        description=ex_cc.get("description", ""),
                        is_new=False,
                        is_deleted=True
                    ))

            # --- INDEXES ---
            db_idxs = {idx.index_name: idx for idx in getattr(table, "indexes", [])}
            existing_idxs = {}
            if existing_table and existing_table.get("indexes"):
                for idx in existing_table["indexes"]:
                    existing_idxs[idx["index_name"]] = idx

            for idx_name, db_idx in db_idxs.items():
                if idx_name in existing_idxs:
                    db_idx.is_new = False
                    db_idx.is_deleted = False
                else:
                    db_idx.is_new = True
                    db_idx.is_deleted = False
                # Ensure is_deleted is False for new indexes
                if db_idx.is_new:
                    db_idx.is_deleted = False
            for idx_name, ex_idx in existing_idxs.items():
                if idx_name not in db_idxs:
                    table.indexes.append(IndexMeta(
                        index_name=ex_idx["index_name"],
                        columns=ex_idx["columns"],
                        is_unique=ex_idx.get("is_unique", False),
                        is_primary=ex_idx.get("is_primary", False),
                        is_new=False,
                        is_deleted=True
                    ))

    return DataSourceTestOut(schemas=schema_list)

# --- Save Preview Endpoint ---

@router.post("/save_preview", summary="Upsert ontology for schemas/tables/columns with versioning and deleted_json")
async def save_preview_response(
    data: DataSourceTestOut,
    data_source_code: str = None  # Accept as a top-level parameter
):
    """
    Upsert ontology for schemas/tables/columns in kue.t_data_source_ontology with versioning and deleted_json.
    If the entry exists, it is updated; if not, it is inserted.
    If the admin deletes items (ontology has items not present in DB), a new version is created and previous version is set to is_active=False.
    If the admin only adds items, the current active version is updated in-place.
    If any deletions are detected, the deleted items are saved in the deleted_json column.
    """
    from datetime import datetime
    import json

    if not data_source_code or not isinstance(data_source_code, str) or not data_source_code.strip():
        raise HTTPException(status_code=400, detail="Request must include a non-empty data_source_code that exists in t_db_data_source.")

    pool = await get_db_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT schema_name, tables, version, is_active
            FROM kue.t_data_source_ontology
            WHERE data_source_code = $1 AND is_active = TRUE
            """,
            data_source_code
        )
        existing = {row["schema_name"]: json.loads(row["tables"]) for row in rows}
        current_version = max([row["version"] for row in rows], default=1.0)

        # --- DELETED LOGIC USING DIFF LIBRARY ---
        # Use has_deletions from utils1.py for deletion detection
        admin_schemas_dicts = [s.dict() if hasattr(s, "dict") else s for s in data.schemas]
        deletion_found = has_deletions(existing, admin_schemas_dicts)

        # For debugging: show ontology and admin DB in response
        def safe_json(obj):
            import json
            try:
                return json.loads(json.dumps(obj, default=lambda o: o.dict() if hasattr(o, "dict") else str(o)))
            except Exception:
                return str(obj)

        debug_existing = safe_json(existing)
        debug_admin_db = safe_json(admin_schemas_dicts)

        if deletion_found:
            new_version = round(current_version + 0.1, 2)
            # Set previous version(s) to inactive and is_deleted_json = true for the affected data_source_code and schema_names
            await conn.execute(
                """
                UPDATE kue.t_data_source_ontology
                SET is_active = FALSE, is_deleted_json = TRUE
                WHERE data_source_code = $1 AND is_active = TRUE
                """,
                data_source_code
            )
            # Insert new rows for each schema in admin's updated structure (new version, is_active true, is_deleted_json false)
            for schema in data.schemas:
                schema_name = getattr(schema, "schema_name", "")
                description = getattr(schema, "description", "")
                tables = [t.dict() if hasattr(t, "dict") else t for t in getattr(schema, "tables", [])]
                tables_jsonb = json.dumps(tables)
                # Check if a row already exists for this data_source_code and schema_name with is_active true and is_deleted_json false
                exists = await conn.fetchval(
                    """
                    SELECT 1 FROM kue.t_data_source_ontology
                    WHERE data_source_code = $1 AND schema_name = $2 AND is_active = TRUE AND is_deleted_json = FALSE
                    """,
                    data_source_code,
                    schema_name
                )
                if not exists:
                    await conn.execute(
                        """
                        INSERT INTO kue.t_data_source_ontology (data_source_code, schema_name, tables, created_at, schema_description, version, is_active, is_deleted_json)
                        VALUES ($1, $2, $3::jsonb, $4, $5, $6, TRUE, FALSE)
                        """,
                        data_source_code,
                        schema_name,
                        tables_jsonb,
                        datetime.utcnow(),
                        description,
                        new_version
                    )
            return {
                "status": "success",
                "version": new_version,
                "schemas_upserted": [getattr(s, "schema_name", "") for s in data.schemas],
                "is_deleted_json": True,
                "schemas": debug_admin_db,
                "ontology_existing": debug_existing,
                "debug_note": "ontology_existing = ontology from DB, schemas = admin's own DB, version incremented due to deletion, previous version set is_deleted_json = true, new row(s) inserted for updated admin schemas"
            }
        else:
            for schema in data.schemas:
                schema_name = getattr(schema, "schema_name", "")
                description = getattr(schema, "description", "")
                tables = [t.dict() if hasattr(t, "dict") else t for t in getattr(schema, "tables", [])]
                tables_jsonb = json.dumps(tables)
                await conn.execute(
                    """
                    INSERT INTO kue.t_data_source_ontology (data_source_code, schema_name, tables, created_at, schema_description, version, is_active, is_deleted_json)
                    VALUES ($1, $2, $3::jsonb, $4, $5, $6, TRUE, FALSE)
                    ON CONFLICT (data_source_code, schema_name)
                    DO UPDATE SET
                        tables = EXCLUDED.tables,
                        schema_description = EXCLUDED.schema_description,
                        created_at = EXCLUDED.created_at,
                        version = EXCLUDED.version,
                        is_active = TRUE,
                        is_deleted_json = FALSE
                    """,
                    data_source_code,
                    schema_name,
                    tables_jsonb,
                    datetime.utcnow(),
                    description,
                    current_version
                )
            return {
                "status": "success",
                "version": current_version,
                "schemas_upserted": [getattr(s, "schema_name", "") for s in data.schemas],
                "is_deleted_json": False,
                "schemas": debug_admin_db,
                "ontology_existing": debug_existing,
                "debug_note": "ontology_existing = ontology from DB, schemas = admin's own DB, no deletions detected"
            }

# --- End of File ---
