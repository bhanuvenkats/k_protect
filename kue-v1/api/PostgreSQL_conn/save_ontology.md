# Save Ontology Logic (`save_ontology.py`)

This document describes the complete logic and workflow implemented in `save_ontology.py` for saving and versioning ontology schemas, tables, columns, and keys in the `kue.t_data_source_ontology` table.

---

## 1. **Payload Validation**
- Accepts a JSON payload with a list of schemas.
- Each schema must have a non-empty `data_source_code` (either at the top level or in each schema).
- Logs the received payload and validates its structure.

---

## 2. **Processing Each Schema**
For each schema in the payload:

### a. **Check for Existing Row**
- Queries the ontology table for the latest version for `(data_source_code, schema_name)`.

### b. **Determine if Version Bump is Needed**
- Recursively checks all tables, columns, and keys for any `is_deleted: true`.
- **If no row exists:**  
  - Inserts a new row with `version=1`, `is_active=true`, and the cleaned JSON (removes all `is_new` and `is_deleted` flags, but does NOT filter out items).
- **If row exists:**
  - **If no `is_deleted: true` found:**  
    - Updates the latest row (keeps version and is_active), using the cleaned JSON (removes all `is_new` and `is_deleted` flags, but does NOT filter out items).
  - **If any `is_deleted: true` found:**  
    - **Version bump logic:**  
      - Deactivates all previous versions (`is_active=false`).
      - Inserts a new row with `version=previous+1`, `is_active=true`, and the **filtered JSON**:
        - Recursively removes all tables, columns, and keys where `is_deleted: true`.
        - Removes all `is_new` and `is_deleted` flags from the remaining items.

---

## 3. **Recursive Filtering and Cleaning**
- **Filtering:**  
  - The `filter_deleted_tables` and `filter_deleted_table` functions recursively remove all items (tables, columns, keys) where `is_deleted: true`.
  - Handles lists of dicts and lists of strings (e.g., columns in keys).
- **Cleaning:**  
  - The `clean_table` function recursively removes all `is_new` and `is_deleted` flags from all items, handling both dicts and non-dict types safely.

---

## 4. **Database Operations**
- Handles insert, update, and version bump as determined by the logic above.
- Ensures only one row is active per `(data_source_code, schema_name)` at a time.
- Handles and logs all DB errors.

---

## 5. **Response**
- Returns a response indicating the action taken for each schema (`inserted`, `updated`, `version_bumped`), the version, and `is_active` status.

---

## 6. **Logging**
- Logs all major steps, including:
  - Payload received
  - Schema processed
  - Version bump detection
  - DB operations
  - Errors

---

## 7. **Error Handling**
- Catches and logs all exceptions, returning a 500 error with details if any unhandled error occurs.

---

## **Summary Table**

| Scenario                                      | Action                                                                                   | JSON Cleaning/Filtering                |
|------------------------------------------------|------------------------------------------------------------------------------------------|----------------------------------------|
| New (data_source_code, schema_name)            | Insert new row, version=1, is_active=true                                                | Remove is_new/is_deleted flags         |
| Existing, no is_deleted anywhere               | Update latest row, keep version and is_active                                            | Remove is_new/is_deleted flags         |
| Existing, any is_deleted=true                  | Deactivate previous, insert new row with version+1, is_active=true                       | Remove is_new/is_deleted flags AND     |
|                                                |                                                                                          | remove all items where is_deleted=true |

---

## **Key Points**
- Versioning and is_active logic is robust and correct.
- Deleted items are filtered out on version bump.
- All `is_new` and `is_deleted` flags are removed before saving.
- Handles all types (dicts, lists, strings) safely in recursive functions.
- All previous and new requirements are included.
