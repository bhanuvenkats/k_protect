### __1. Prepare Example Ontology JSONs__

Here are two example JSONs for storing in the `tables` column of `kue.t_data_source_ontology` for a single schema (`kue`) and a single data_source_code. You can use these to simulate different ontology states.

#### __A. Ontology with One Table (example_table1)__

```json
[
  {
    "table_name": "example_table1",
    "description": "First example table",
    "columns": [
      {"column_name": "id", "data_type": "integer", "description": ""},
      {"column_name": "name", "data_type": "character varying", "description": ""},
      {"column_name": "created_at", "data_type": "timestamp without time zone", "description": ""},
      {"column_name": "is_active", "data_type": "boolean", "description": ""},
      {"column_name": "app_code", "data_type": "character varying", "description": ""},
      {"column_name": "data_source_code", "data_type": "character varying", "description": ""}
    ],
    "keys": {
      "primary_key": {"columns": ["id"], "description": ""},
      "unique_constraints": [],
      "foreign_keys": [
        {
          "column": "app_code",
          "foreign_table_schema": "kue",
          "foreign_table_name": "t_ap_application",
          "foreign_column_name": "app_code",
          "description": ""
        },
        {
          "column": "data_source_code",
          "foreign_table_schema": "kue",
          "foreign_table_name": "t_db_data_source",
          "foreign_column_name": "data_source_code",
          "description": ""
        }
      ],
      "indexes": [
        {
          "index_name": "example_table1_pkey",
          "columns": ["id"],
          "description": ""
        }
      ]
    }
  }
]
```

#### __B. Ontology with Two Tables (example_table1 and example_table2)__

```json
[
  {
    "table_name": "example_table1",
    "description": "First example table",
    "columns": [
      {"column_name": "id", "data_type": "integer", "description": ""},
      {"column_name": "name", "data_type": "character varying", "description": ""},
      {"column_name": "created_at", "data_type": "timestamp without time zone", "description": ""},
      {"column_name": "is_active", "data_type": "boolean", "description": ""},
      {"column_name": "app_code", "data_type": "character varying", "description": ""},
      {"column_name": "data_source_code", "data_type": "character varying", "description": ""}
    ],
    "keys": {
      "primary_key": {"columns": ["id"], "description": ""},
      "unique_constraints": [],
      "foreign_keys": [
        {
          "column": "app_code",
          "foreign_table_schema": "kue",
          "foreign_table_name": "t_ap_application",
          "foreign_column_name": "app_code",
          "description": ""
        },
        {
          "column": "data_source_code",
          "foreign_table_schema": "kue",
          "foreign_table_name": "t_db_data_source",
          "foreign_column_name": "data_source_code",
          "description": ""
        }
      ],
      "indexes": [
        {
          "index_name": "example_table1_pkey",
          "columns": ["id"],
          "description": ""
        }
      ]
    }
  },
  {
    "table_name": "example_table2",
    "description": "Second example table",
    "columns": [
      {"column_name": "id", "data_type": "integer", "description": ""},
      {"column_name": "name", "data_type": "character varying", "description": ""},
      {"column_name": "created_at", "data_type": "timestamp without time zone", "description": ""},
      {"column_name": "is_active", "data_type": "boolean", "description": ""},
      {"column_name": "app_code", "data_type": "character varying", "description": ""},
      {"column_name": "data_source_code", "data_type": "character varying", "description": ""}
    ],
    "keys": {
      "primary_key": {"columns": ["id"], "description": ""},
      "unique_constraints": [],
      "foreign_keys": [],
      "indexes": [
        {
          "index_name": "example_table2_pkey",
          "columns": ["id"],
          "description": ""
        }
      ]
    }
  }
]
```

---

### __2. How to Test All is_new/is_deleted Cases__

#### __A. Insert/Update Ontology__

- Use the `/save_ontology` endpoint or directly update the `tables` column in `kue.t_data_source_ontology` for your `data_source_code` and `schema_name` with one of the above JSONs.

#### __B. Manipulate the Live Database__

- __To test "new" detection:__
  - Add a new table or column in the live DB that is not present in the ontology JSON.
- __To test "deleted" detection:__
  - Remove a table or column from the live DB that is present in the ontology JSON.
- __To test "existing" detection:__
  - Ensure a table/column exists in both the live DB and the ontology JSON.

#### __C. Call the Preview Endpoint__

- Call the `/api/v1/postgres_conn/preview_columns` endpoint with the appropriate `data_source_code`, `schema_name`, and `table_name`.

- Observe the response:

  - `is_new: true, is_deleted: false` → New in DB, not in ontology.
  - `is_new: false, is_deleted: true` → Deleted from DB, still in ontology.
  - `is_new: false, is_deleted: false` → Exists in both.

#### __D. Repeat for Keys__

- Add/remove primary keys, unique constraints, foreign keys, or indexes in the DB and/or ontology JSON to test key-level change detection.

---

### __3. Step-by-Step Example__

1. __Ontology has only `example_table1`. DB has both `example_table1` and `example_table2`.__
   - `example_table2` will be marked as `is_new: true, is_deleted: false` in the preview.
2. __Ontology has both tables, but you drop `example_table2` from the DB.__
   - `example_table2` will be marked as `is_new: false, is_deleted: true` in the preview.
3. __Ontology and DB both have `example_table1` with the same columns.__
   - All columns will be `is_new: false, is_deleted: false`.
4. __Add a new column to `example_table1` in the DB.__
   - That column will be `is_new: true, is_deleted: false`.
5. __Remove a column from `example_table1` in the DB but keep it in ontology.__
   - That column will be `is_new: false, is_deleted: true`.

---

### __4. How to Check__

- Use the `/preview_columns` endpoint for each table and compare the response with your expectations.
- You can also use `/preview_tables` or `/preview_schemas` endpoints to check at the table or schema level.
- For each test, update the ontology and/or DB, then call the preview endpoint and verify the `is_new` and `is_deleted` flags for all entities.

---

__Summary:__

- Prepare ontology JSONs and store them in the ontology table.
- Manipulate your live DB to add/remove tables, columns, or keys.
- Call the preview endpoint and check the flags in the response.
- Repeat for all combinations to ensure the logic is working as expected.

Let me know if you want a script or SQL to automate these checks.
