from typing import Optional, Dict, Any
from pydantic import BaseModel

class SaveAsDraftRequest(BaseModel):
    connec_name: str
    app_code: str
    description: Optional[str]
    metadata: Dict[str, Any]

class DataSourceResponse(BaseModel):
    id: str
    data_source_code: str
    connec_name: str
    description: Optional[str]
    is_active: bool
    metadata: Dict[str, Any]
    app_code: str
    is_deleted: bool
    created_at: str
    updated_at: str
    is_draft: bool
