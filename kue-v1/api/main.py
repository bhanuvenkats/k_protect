from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
import os
import sys

# Add parent directory to path BEFORE imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.token_validator import TokenValidatorMiddleware

load_dotenv()

import logging
import multiprocessing

logging.basicConfig(level=logging.INFO)

from fastapi.openapi.utils import get_openapi
from fastapi.security import HTTPBearer

app = FastAPI(title="KProtect API", version="1.0.0")

# Add middleware in correct order (they execute in reverse order)
# First add TokenValidator, then CORS - so CORS runs before TokenValidator
app.add_middleware(TokenValidatorMiddleware)

# Add CORS middleware AFTER TokenValidator so it runs FIRST
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=".*",  # Regex to match all origins
    allow_credentials=True,  # Allow credentials
    allow_methods=["*"],  # Allow all methods
    allow_headers=["*"],  # Allow all headers
    expose_headers=["*"],  # Expose all headers
)

# Add BearerAuth to OpenAPI docs for global JWT authorization
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    openapi_schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT"
        }
    }
    for path in openapi_schema["paths"].values():
        for method in path.values():
            method.setdefault("security", []).append({"BearerAuth": []})
    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi

from api.SignUp.login import router as login_router
from api.SignUp.signup import router as signup_router
from api.app_config.app_config import router as app_config_router
from api.data_source_config.data_source_config_PostgreSQL import router as data_source_router
from api.data_source_config.data_source_meta_config import router as data_source_meta_router
from api.PostgreSQL_conn.preview_schemas import router as preview_schemas_router
from api.PostgreSQL_conn.preview_tables import router as preview_tables_router
from api.PostgreSQL_conn.preview_columns import router as preview_columns_router
from api.PostgreSQL_conn.save_ontology import router as save_ontology_router
from api.CSV_conn.csv_upload_into_blob_and_preview import router as upload_and_preview_csv_router
from api.data_source_config.data_source_config_csv import router as data_source_config_csv



app.include_router(login_router)
app.include_router(signup_router)
app.include_router(app_config_router)
app.include_router(data_source_router)
app.include_router(data_source_meta_router)
app.include_router(preview_schemas_router)
app.include_router(preview_tables_router)
app.include_router(preview_columns_router)
app.include_router(save_ontology_router)
app.include_router(upload_and_preview_csv_router)
app.include_router(data_source_config_csv)

@app.get("/health")
async def health_check():
    return {"status": "ok"}

# Production runner with uvicorn
if __name__ == "__main__":
    import uvicorn

    # Get number of workers - defaults to CPU count
    workers = int(os.getenv("WORKERS", multiprocessing.cpu_count()))

    # Get host and port from environment or use defaults
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8000))

    # Production configuration
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        workers=workers,
        loop="asyncio",  # Use default asyncio event loop
        access_log=True,
        log_level="info"
    )
