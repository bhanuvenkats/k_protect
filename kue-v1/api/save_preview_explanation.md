# Admin DB Schema Preview & Credential Management Flow

## 1. First-Time Schema Preview
- Admin enters DB credentials (host, port, dbname, user, password) via UI.
- Backend uses these credentials directly (not from any saved config/env) to connect to the DB.
- Backend fetches and displays schemas for preview.

## 2. Saving Admin DB Credentials
- After preview, admin saves credentials into `T_db_data_source` table.
- Credentials are stored with a unique `data_source_code`.

## 3. Subsequent Schema Previews
- Admin/user provides `data_source_code` (optionally via UI).
- Backend retrieves credentials from `T_db_data_source` using the code.
- Backend connects to DB and fetches schemas for preview.

## Implementation TODO List

- [x] Analyze requirements and summarize flow
- [x] Review existing backend code for schema preview and DB connection
- [x] Implement direct credential-based schema preview (no saved config/env)
- [x] Implement logic to save credentials to `T_db_data_source` with unique code
- [x] Implement schema preview using credentials fetched by `data_source_code`
- [x] Ensure UI/backend interface supports both flows
- [ ] Test all flows (first-time preview, saving, subsequent preview)
- [ ] Document API endpoints and usage

## API Endpoints

### 1. Preview Schemas (First-Time, Direct Credentials)
- **POST** `/api/v1/postgres_conn/preview_schemas`
- **Body:** `DataSourceTestIn` (with direct DB credentials in `metadata`)
- **Query Param:** `data_source_code` (optional, omit for direct preview)
- **Returns:** List of schemas

### 2. Save Admin DB Credentials
- **POST** `/api/v1/data_source`
- **Body:** `DataSourceIn` (with DB credentials in `metadata`, plus `name`, `description`, `app_code`)
- **Returns:** Data source config with generated `data_source_code`

### 3. Preview Schemas (Using Saved Data Source)
- **POST** `/api/v1/postgres_conn/preview_schemas`
- **Body:** `DataSourceTestIn` (can be minimal, only `reference_key` required)
- **Query Param:** `data_source_code` (required for lookup)
