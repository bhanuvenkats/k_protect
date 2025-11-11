# Updated Admin Flow Explanation for CSV Upload System

## What is the Correct Flow?

**Recommended Flow:**
1. **Admin uploads CSV file via API.**
2. **API directly uploads the file to Azure Blob Storage (no local disk save).**
3. **API reads the CSV from Azure Blob Storage to extract table name and column names (using pandas).**
4. **API saves metadata (including blob URL, columns, etc.) to the database.**
5. **API returns metadata and preview info to the admin.**

**Why is this better?**
- **Security:** No sensitive files stored on local disk.
- **Scalability:** Works for distributed/cloud deployments.
- **Simplicity:** Fewer steps, less chance for errors.
- **Consistency:** All files are in one place (Azure Blob).

## Why Upload to Azure Blob Storage?

- **Centralized Storage:** All CSVs are stored in a secure, scalable cloud location.
- **Access Control:** Azure Blob provides access management and audit logs.
- **Integration:** Other services can access the files if needed.

## Why Read from Azure Blob to Extract Columns?

- **Ensures Consistency:** The file in Azure is the "source of truth".
- **No Local Dependency:** Works even if the API server is stateless or distributed.
- **Preview for Admin:** Allows the admin to see the table/column structure before finalizing.

## What Should Be Removed?

- **Local File Storage:** Do NOT save the uploaded file to disk. Instead, stream it directly to Azure Blob Storage.

## What Will the New Flow Look Like?

1. **Admin uploads CSV file.**
2. **API streams the file directly to Azure Blob Storage.**
3. **API reads the CSV from the blob URL to extract table/column info.**
4. **API saves metadata to DB and returns preview info.**

## Summary

- **Uploading and saving to Azure Blob Storage is correct and recommended.**
- **Downloading (reading) from Azure Blob is needed to extract table/column info for preview and metadata.**
- **Local file storage is not needed and should be removed.**

## Next Steps

- Update the code to remove local file storage and upload directly to Azure Blob Storage.
- Ensure all metadata and preview info is extracted from the blob.
- Keep logging and comments for clarity.
