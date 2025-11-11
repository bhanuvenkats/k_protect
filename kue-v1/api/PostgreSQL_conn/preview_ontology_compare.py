"""
Unified Ontology Comparison Utility for Postgres Preview Endpoints

This module provides a function to compare the current database structure (schemas, tables, columns, keys)
with the ontology stored in kue.t_data_source_ontology, and returns a unified structure with is_new, is_deleted, and description
for every schema, table, column, and key.

Usage:
- Import and use compare_db_with_ontology(db_structure, ontology_structure)
- db_structure and ontology_structure must be nested dicts in the same format:
  {
    schema_name: {
      description: str,
      tables: {
        table_name: {
          description: str,
          columns: {column_name: {...}},
          keys: {primary_key, unique_constraints, foreign_keys, indexes}
        }
      }
    }
  }
- Returns a list of schemas, each with is_new, is_deleted, description, tables, etc.

Author: Cline (2025-10-17)
"""

from typing import Dict, Any, List

def compare_db_with_ontology(db_structure: Dict[str, Any], ontology_structure: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Compare DB structure with ontology structure and return unified change-tracking metadata.

    Args:
        db_structure: Nested dict of schemas/tables/columns/keys from live DB.
        ontology_structure: Nested dict of schemas/tables/columns/keys from ontology.

    Returns:
        List of schemas, each with is_new, is_deleted, description, tables, etc.

    Core logic:
    - For each schema/table/column/key, we compare DB and ontology presence.
    - If present in DB but not ontology: is_new=True, is_deleted=False
    - If present in ontology but not DB: is_new=False, is_deleted=True
    - If present in both: is_new=False, is_deleted=False
    """
    result = []

    db_schema_names = set(db_structure.keys())
    ontology_schema_names = set(ontology_structure.keys())

    # Deleted schemas (in ontology, not in DB)
    # These are schemas that exist in ontology but not in DB, so we mark them as deleted.
    for schema_name in ontology_schema_names - db_schema_names:
        schema_obj = ontology_structure[schema_name]
        tables = []
        for table_name, table_obj in schema_obj.get("tables", {}).items():
            columns = []
            for col_name, col_obj in table_obj.get("columns", {}).items():
                # Always ensure column_name is present for deleted columns
                columns.append({
                    "column_name": col_name,
                    **col_obj,
                    "is_new": False,
                    "is_deleted": True
                })
            keys = {}
            for key_type, key_val in table_obj.get("keys", {}).items():
                if isinstance(key_val, list):
                    # Always ensure key identity fields are present for deleted keys
                    def add_key_identity(kv):
                        if isinstance(kv, dict):
                            out = dict(kv)
                            if key_type == "indexes" and "index_name" in kv:
                                out["index_name"] = kv["index_name"]
                            if key_type == "unique_constraints" and "columns" in kv:
                                out["columns"] = kv["columns"]
                            out["is_new"] = False
                            out["is_deleted"] = True
                            return out
                        return kv
                    keys[key_type] = [
                        add_key_identity(kv)
                        for kv in key_val
                    ]
                elif isinstance(key_val, dict):
                    out = dict(key_val)
                    out["is_new"] = False
                    out["is_deleted"] = True
                    keys[key_type] = out
                else:
                    keys[key_type] = key_val
            tables.append({
                "table_name": table_name,
                "description": table_obj.get("description", ""),
                "is_new": False,
                "is_deleted": True,
                "columns": columns,
                "keys": keys
            })
        result.append({
            "schema_name": schema_name,
            "description": schema_obj.get("description", ""),
            "schema_name": schema_name,  # Always include schema_name for deleted schemas
            "is_new": False,
            "is_deleted": True,
            "tables": tables
        })

    # New and existing schemas (in DB)
    # These are schemas present in DB. We check if they are new (not in ontology) or existing.
    for schema_name in db_schema_names:
        schema_obj = db_structure[schema_name]
        is_new_schema = schema_name not in ontology_schema_names
        ontology_tables = ontology_structure.get(schema_name, {}).get("tables", {})
        db_tables = schema_obj.get("tables", {})
        db_table_names = set(db_tables.keys())
        ontology_table_names = set(ontology_tables.keys())

        tables = []

        # Deleted tables (in ontology, not in DB)
        # Tables present in ontology but not in DB are marked as deleted.
        for table_name in ontology_table_names - db_table_names:
            table_obj = ontology_tables[table_name]
            columns = []
            for col_name, col_obj in table_obj.get("columns", {}).items():
                # Always ensure column_name is present for deleted columns
                columns.append({
                    "column_name": col_name,
                    **col_obj,
                    "is_new": False,
                    "is_deleted": True
                })
            keys = {}
            for key_type, key_val in table_obj.get("keys", {}).items():
                if isinstance(key_val, list):
                    # Always ensure key identity fields are present for deleted keys
                    def add_key_identity(kv):
                        if isinstance(kv, dict):
                            out = dict(kv)
                            if key_type == "indexes" and "index_name" in kv:
                                out["index_name"] = kv["index_name"]
                            if key_type == "unique_constraints" and "columns" in kv:
                                out["columns"] = kv["columns"]
                            out["is_new"] = False
                            out["is_deleted"] = True
                            return out
                        return kv
                    keys[key_type] = [
                        add_key_identity(kv)
                        for kv in key_val
                    ]
                elif isinstance(key_val, dict):
                    out = dict(key_val)
                    out["is_new"] = False
                    out["is_deleted"] = True
                    keys[key_type] = out
                else:
                    keys[key_type] = key_val
            tables.append({
                "table_name": table_name,  # Always include table_name for deleted tables
                "description": table_obj.get("description", ""),
                "is_new": False,
                "is_deleted": True,
                "columns": columns,
                "keys": keys
            })

        # New and existing tables (in DB)
        # For each table in DB, check if it is new (not in ontology) or existing.
        for table_name in db_table_names:
            table_obj = db_tables[table_name]
            is_new_table = table_name not in ontology_table_names
            ontology_columns = ontology_tables.get(table_name, {}).get("columns", {})
            db_columns = table_obj.get("columns", {})
            db_column_names = set(db_columns.keys())
            ontology_column_names = set(ontology_columns.keys())

            columns = []

            # Deleted columns (in ontology, not in DB)
            # Columns present in ontology but not in DB are marked as deleted.
            for col_name in ontology_column_names - db_column_names:
                col_obj = ontology_columns[col_name]
                columns.append({
                    **col_obj,
                    "is_new": False,
                    "is_deleted": True
                })

            # New and existing columns (in DB)
            # For each column in DB, check if it is new (not in ontology) or existing.
            for col_name in db_column_names:
                col_obj = db_columns[col_name]
                is_new_col = col_name not in ontology_column_names
                columns.append({
                    **col_obj,
                    "is_new": is_new_col,
                    "is_deleted": False
                })

            # Keys comparison
            # For each key type, compare DB and ontology keys and tag accordingly.
            keys = {}
            ontology_keys = ontology_tables.get(table_name, {}).get("keys", {})
            db_keys = table_obj.get("keys", {})
            for key_type in set(db_keys.keys()).union(ontology_keys.keys()):
                db_key_val = db_keys.get(key_type)
                ontology_key_val = ontology_keys.get(key_type)
                # List type keys (unique_constraints, foreign_keys, indexes)
                if isinstance(db_key_val, list) or isinstance(ontology_key_val, list):
                    db_key_list = db_key_val if isinstance(db_key_val, list) else []
                    ontology_key_list = ontology_key_val if isinstance(ontology_key_val, list) else []

                    # Use a robust key for matching: for indexes, use (index_name, tuple(columns)), for unique_constraints use (tuple(columns)), etc.
                    def get_index_key(idx):
                        # For index/unique_constraint: use index_name and columns if available, else fallback to str(idx)
                        if isinstance(idx, dict):
                            if "index_name" in idx and "columns" in idx:
                                return (idx["index_name"], tuple(idx["columns"]))
                            elif "columns" in idx:
                                return tuple(idx["columns"])
                        return str(idx)

                    db_key_ids = {get_index_key(kv): kv for kv in db_key_list if isinstance(kv, dict)}
                    ontology_key_ids = {get_index_key(kv): kv for kv in ontology_key_list if isinstance(kv, dict)}

                    # Deleted keys: present in ontology, not in DB
                    for key_id, kv in ontology_key_ids.items():
                        if key_id not in db_key_ids:
                            keys.setdefault(key_type, []).append({**kv, "is_new": False, "is_deleted": True})
                    # New and existing keys: present in DB
                    for key_id, kv in db_key_ids.items():
                        is_new_key = key_id not in ontology_key_ids
                        keys.setdefault(key_type, []).append({**kv, "is_new": is_new_key, "is_deleted": False})
                # Dict type keys (primary_key)
                elif isinstance(db_key_val, dict) or isinstance(ontology_key_val, dict):
                    db_key_dict = db_key_val if isinstance(db_key_val, dict) else {}
                    ontology_key_dict = ontology_key_val if isinstance(ontology_key_val, dict) else {}
                    if db_key_dict and not ontology_key_dict:
                        keys[key_type] = {**db_key_dict, "is_new": True, "is_deleted": False}
                    elif not db_key_dict and ontology_key_dict:
                        keys[key_type] = {**ontology_key_dict, "is_new": False, "is_deleted": True}
                    elif db_key_dict and ontology_key_dict:
                        keys[key_type] = {**db_key_dict, "is_new": False, "is_deleted": False}
                else:
                    # Fallback: just copy
                    keys[key_type] = db_key_val or ontology_key_val

            tables.append({
                "table_name": table_name,
                "description": table_obj.get("description", ""),
                "is_new": is_new_table,
                "is_deleted": False,
                "columns": columns,
                "keys": keys
            })

        result.append({
            "schema_name": schema_name,
            "description": schema_obj.get("description", ""),
            "is_new": is_new_schema,
            "is_deleted": False,
            "tables": tables
        })

    return result
