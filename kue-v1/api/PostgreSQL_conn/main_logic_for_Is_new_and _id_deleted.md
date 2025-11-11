Here is a **very clear, code-based explanation** of how your three cases are handled, and how `is_new` and `is_deleted` are tagged at the **schema, table, column, and key** levels, with details on how data is fetched and compared:

---

### **How Data is Fetched**

- **From the DB:**  
  In `preview_columns.py`, the code always fetches the live structure of the requested schema and table from the actual Postgres database (see the block that builds `db_structure`).
- **From the Ontology:**  
  If `data_source_code` is provided, the code fetches the ontology structure for that `data_source_code` and `schema_name` from the `kue.t_data_source_ontology` table (see the block that builds `ontology_structure`).  
  - The ontology structure is parsed from the `tables` JSONB column for that schema.

---

### **How Tagging Works (in `compare_db_with_ontology`)**

For **every level** (schema, table, column, key), the function compares the DB structure and the ontology structure:

- **If present in DB but not in ontology:**  
  `is_new: True, is_deleted: False`
- **If present in ontology but not in DB:**  
  `is_new: False, is_deleted: True`
- **If present in both:**  
  `is_new: False, is_deleted: False`

This logic is applied recursively for:
- **Schemas** (top-level keys in the dict)
- **Tables** (under each schema)
- **Columns** (under each table)
- **Keys** (primary, unique, foreign, indexes under each table)

---

### **How Each Case is Handled**

#### **Case 1: data_source_code NOT provided**
- **Ontology is not loaded** (ontology_structure is empty).
- Only DB structure is used.
- All schemas/tables/columns/keys from DB are marked as `is_new: True, is_deleted: False` (since there is nothing to compare in ontology).
- **Code location:**  
  - `ontology_structure = {}` (empty)
  - All items in `db_structure` are tagged as new in `compare_db_with_ontology`.

#### **Case 2: data_source_code provided, table NOT in ontology but present in DB**
- **Ontology is loaded** for the schema, but the table is missing in ontology.
- The table and all its columns/keys are present in DB but not in ontology.
- The table and all its columns/keys are tagged as `is_new: True, is_deleted: False`.
- **Code location:**  
  - In `compare_db_with_ontology`, for each table in DB not in ontology:  
    `is_new_table = table_name not in ontology_table_names`  
    Table and all its columns/keys are tagged as new.

#### **Case 3: data_source_code provided, table present in BOTH ontology and DB**
- **Ontology is loaded** for the schema, and the table is present in both ontology and DB.
- For each column/key:
  - If present in both: `is_new: False, is_deleted: False`
  - If present in DB but not ontology: `is_new: True, is_deleted: False`
  - If present in ontology but not DB: `is_new: False, is_deleted: True`
- **Code location:**  
  - In `compare_db_with_ontology`, for each table in both DB and ontology, columns and keys are compared and tagged accordingly.

---

### **How the Comparison and Tagging is Done**

- The function `compare_db_with_ontology` is called with both structures.
- It walks through all schemas, tables, columns, and keys, comparing presence in DB and ontology.
- The tagging is **not based on order** but on set membership (i.e., does this name exist in DB, ontology, or both).
- The function is **recursive**: it applies the same logic at every level.

---

### **Is This the Correct Way?**

**Yes, this is the correct and robust way to tag `is_new` and `is_deleted`:**
- You always fetch the live DB structure.
- If ontology is present, you fetch it and compare.
- The comparison is always:  
  - Present in DB, not in ontology → new  
  - Present in ontology, not in DB → deleted  
  - Present in both → existing
- This is done at every level: schema, table, column, key.

---

### **Summary Table**

| Level   | Source of Data | Tagging Logic (in code) |
|---------|----------------|-------------------------|
| Schema  | DB & Ontology  | set(db.keys()) vs set(ontology.keys()) |
| Table   | DB & Ontology  | set(db.tables) vs set(ontology.tables) |
| Column  | DB & Ontology  | set(db.columns) vs set(ontology.columns) |
| Key     | DB & Ontology  | set(db.keys) vs set(ontology.keys) |

---

**In conclusion:**  
- The code is correctly tagging `is_new` and `is_deleted` at all levels.
- The data is always fetched from both DB and ontology (if provided).
- The comparison and tagging is done in a systematic, recursive way for every schema, table, column, and key.
- The logic is robust and matches your requirements for all three cases.