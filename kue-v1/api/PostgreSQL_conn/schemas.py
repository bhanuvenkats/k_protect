"""
Centralized Pydantic models for Postgres connection and metadata preview.

All schema/data models used in Postgres preview endpoints are defined here for reuse.
"""

from pydantic import BaseModel
from typing import Dict, List, Any

class DataSourceTestIn(BaseModel): 
    reference_key: str
    metadata: Dict[str, Any]
    app_code: str

class ForeignKeyMeta(BaseModel):
    constraint_name: str
    columns: List[str]  # Composite FK support
    references_table: str
    references_columns: List[str]  # Composite FK support
    mapping: Dict[str, Dict[str, str]] = {}  # {local_col: {"table": ref_table, "column": ref_col}}
    description: str = ""  # <-- Descriptions for keys/constraints
    is_new: bool = False
    is_deleted: bool = False

class UniqueConstraintMeta(BaseModel):
    constraint_name: str
    columns: List[str]
    description: str = ""  # <-- Descriptions for keys/constraints
    is_new: bool = False
    is_deleted: bool = False

class PrimaryKeyMeta(BaseModel):
    columns: List[str]
    description: str = ""  # <-- Descriptions for keys/constraints
    is_new: bool = False
    is_deleted: bool = False

class CheckConstraintMeta(BaseModel):
    constraint_name: str
    expression: str
    description: str = ""  # <-- Descriptions for keys/constraints
    is_new: bool = False
    is_deleted: bool = False

class IndexMeta(BaseModel):
    index_name: str
    columns: List[str]
    is_unique: bool = False
    is_primary: bool = False
    is_new: bool = False
    is_deleted: bool = False

class TableMeta(BaseModel):
    table_name: str
    description: str = ""
    is_new: bool = False
    is_deleted: bool = False
    columns: List[Dict[str, Any]]  # Each column dict can have a "description", "is_new", and "is_deleted" field, plus not_null, default
    primary_keys: List[PrimaryKeyMeta] = []
    unique_constraints: List[UniqueConstraintMeta] = []
    foreign_keys: List[ForeignKeyMeta]
    check_constraints: List[CheckConstraintMeta] = []
    indexes: List[IndexMeta] = []
    foreign_key_mappings: Dict[str, Dict[str, str]] = {}  # {local_col: {"table": ref_table, "column": ref_col}}

class SchemaMeta(BaseModel):
    schema_name: str
    description: str = ""
    is_new: bool = False
    is_deleted: bool = False
    tables: List[TableMeta]

class DataSourceTestOut(BaseModel):
    schemas: List[SchemaMeta]
