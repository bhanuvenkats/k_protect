"""
Utility functions for schema/ontology comparison using Python's diff library.

Recommended approach:
- Use the 'deepdiff' library to compare admin-updated DB structure and ontology row.
- If any deletions are detected (items present in ontology but missing in admin's DB), return True (deletion detected).
- No need to generate a deleted_json; just signal if a deletion occurred.

Below is a function to compare the two structures and detect deletions.
"""

from typing import Dict, List, Any
from deepdiff import DeepDiff

def get_deletions(ontology_existing: Dict[str, List[Dict[str, Any]]], admin_schemas: List[Dict[str, Any]]) -> dict:
    """
    Compare ontology_existing (from DB) and admin_schemas (admin-updated) using DeepDiff.
    Returns a dict with details of deletions (schemas/tables/columns/constraints) found.
    """
    from deepdiff import DeepDiff

    # admin_schemas: List[Dict] -> Dict[str, List[Dict]] by schema_name
    admin_schema_map = {schema["schema_name"]: schema.get("tables", []) for schema in admin_schemas}

    diff = DeepDiff(ontology_existing, admin_schema_map, ignore_order=True, view='tree')

    deletions = {}

    # Find deleted schemas
    if "dictionary_item_removed" in diff:
        for item in diff["dictionary_item_removed"]:
            # item.path() gives something like "root['schema_name']"
            key = item.path(output_format='list')
            if len(key) == 2:
                # root, schema_name
                schema_name = key[1]
                deletions.setdefault("schemas", []).append(schema_name)

    # Find deleted tables/columns/constraints
    if "iterable_item_removed" in diff:
        for item in diff["iterable_item_removed"]:
            # item.path() gives something like "root['schema_name'][i]['table_name']"
            key = item.path(output_format='list')
            if len(key) >= 4:
                schema_name = key[1]
                table_name = None
                field_name = None
                # Try to extract table_name and field_name
                for k in key[2:]:
                    if isinstance(k, int):
                        continue
                    if k == "table_name":
                        table_name = item.t1.get("table_name")
                    elif k == "column_name":
                        field_name = item.t1.get("column_name")
                    elif k in ["primary_keys", "unique_constraints", "foreign_keys", "check_constraints", "indexes"]:
                        field_name = k
                if table_name:
                    deletions.setdefault("tables", {}).setdefault(schema_name, []).append(table_name)
                if field_name:
                    deletions.setdefault("fields", {}).setdefault(schema_name, {}).setdefault(table_name, []).append(field_name)
    return deletions

def has_deletions(ontology_existing: Dict[str, List[Dict[str, Any]]], admin_schemas: List[Dict[str, Any]]) -> bool:
    """
    Returns True if any deletions are detected (items present in ontology but missing in admin_schemas).
    This checks for any missing schema, table, column, or constraint.
    """
    # Convert admin_schemas to dict for easier lookup
    admin_schema_map = {schema["schema_name"]: schema.get("tables", []) for schema in admin_schemas}

    # Check for deleted schemas
    for schema_name in ontology_existing:
        if schema_name not in admin_schema_map:
            return True  # Schema deleted

        # Check for deleted tables
        ontology_tables = {t["table_name"]: t for t in ontology_existing[schema_name]}
        admin_tables = {t["table_name"]: t for t in admin_schema_map[schema_name]}
        for table_name in ontology_tables:
            if table_name not in admin_tables:
                return True  # Table deleted

            # Check for deleted columns
            ontology_columns = {c["column_name"] for c in ontology_tables[table_name].get("columns", [])}
            admin_columns = {c["column_name"] for c in admin_tables[table_name].get("columns", [])}
            if not admin_columns.issuperset(ontology_columns):
                return True  # Column deleted

            # Check for deleted constraints (primary_keys, unique_constraints, foreign_keys, check_constraints, indexes)
            for key in ["primary_keys", "unique_constraints", "foreign_keys", "check_constraints", "indexes"]:
                ontology_items = ontology_tables[table_name].get(key, [])
                admin_items = admin_tables[table_name].get(key, [])
                # For constraints, compare by constraint_name if present, else by all fields
                def get_constraint_id(item):
                    return item.get("constraint_name") or str(item)
                ontology_ids = {get_constraint_id(i) for i in ontology_items}
                admin_ids = {get_constraint_id(i) for i in admin_items}
                if not admin_ids.issuperset(ontology_ids):
                    return True  # Constraint deleted

    return False  # No deletions found

# Example usage:
# deletions = get_deletions(ontology_existing, admin_schemas)
# if deletions:
#     # Detected deletions, increment version and save new admin structure
