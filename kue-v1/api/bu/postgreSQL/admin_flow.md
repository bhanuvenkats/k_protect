**Admin Flow Analysis: is_new / is_deleted Logic and Ontology Data Retrieval**

---

### **What Happens in the Current Flow**

1. **Admin Action:**
   - Admin clicks on a schema-table in the UI.
   - The frontend sends a request with:
     - `schema_name`
     - `table_name`
     - `data_source_code`
   - These are used to fetch both the live DB structure and the ontology reference.

2. **Backend Processing (`preview_columns.py`):**
   - Receives the request and validates parameters.
   - If `data_source_code` is provided, it queries the ontology table:
     ```sql
     SELECT tables
     FROM kue.t_data_source_ontology
     WHERE data_source_code = $1 AND schema_name = $2
     ```
   - Parses the `tables` JSONB field from the ontology table for the given schema and data source code.
   - Builds the ontology structure for comparison.

3. **Comparison Logic (`preview_ontology_compare.py`):**
   - Compares the live DB structure (actual columns/keys) with the ontology structure (reference columns/keys).
   - For each column/key:
     - **is_new = True**: Present in DB, not in ontology (newly added in DB, not yet in ontology).
     - **is_deleted = True**: Present in ontology, not in DB (deleted from DB, still in ontology).
     - **is_new = False, is_deleted = False**: Present in both (existing).
   - This logic is applied recursively for schemas, tables, columns, and keys.

4. **Response:**
   - Returns a structured response showing, for the selected schema-table:
     - Which columns/keys are new (in DB, not in ontology)
     - Which are deleted (in ontology, not in DB)
     - Which are existing (in both)
   - The frontend can display these flags to the admin.

---

### **Are the Logics Correctly Aligned?**

- **is_new / is_deleted Logic:**  
  The logic in `compare_db_with_ontology` is correct and matches the admin flow requirements:
  - New items are flagged when present in DB but not ontology.
  - Deleted items are flagged when present in ontology but not DB.
  - Existing items are flagged when present in both.

- **Ontology Data Retrieval:**  
  The code in `preview_columns.py` correctly queries the ontology table (`kue.t_data_source_ontology`) using the provided `data_source_code` and `schema_name`. It parses the `tables` JSONB field and builds the ontology structure for comparison.

- **Frontend Experience:**  
  When the admin clicks a schema-table, the backend returns the correct flags for each column/key, allowing the UI to show new, deleted, and existing items.

---

### **What Might Be Missing or Needs Attention?**

1. **Edge Cases:**
   - If the ontology table does not have an entry for the given `data_source_code` and `schema_name`, the code returns an empty ontology structure. This means all DB columns/keys will be marked as new. Is this the desired behavior?
   - If the DB structure or ontology structure is malformed, the comparison may not work as expected.

2. **Descriptions:**
   - The code sets `"description": ""` for DB columns/keys unless provided. If you want to show more meaningful descriptions, ensure they are populated in both DB and ontology.

3. **Frontend Handling:**
   - The frontend must interpret the flags correctly and display them in a way that is clear to the admin.

4. **Syncing Changes:**
   - If the admin wants to update the ontology (e.g., accept new columns/keys), you need a separate flow to save these changes back to the ontology table.

---

### **Conclusion**

- **The current backend logic for is_new and is_deleted is correctly aligned with the admin flow.**
- **The code properly retrieves data from the ontology table and compares it with the live DB.**
- **The response will accurately show new, deleted, and existing columns/keys for the selected schema-table and data source code.**
- **No major issues found, but consider edge cases and ensure descriptions are meaningful.**

If you want to enhance the flow (e.g., handle missing ontology entries, update ontology, or improve descriptions), those would be next steps.