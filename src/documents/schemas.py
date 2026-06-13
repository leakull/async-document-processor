import uuid
from datetime import datetime

from pydantic import BaseModel

from src.documents.enums import DocumentStatus


class DocumentUploadResponse(BaseModel):
    document_id: uuid.UUID
    message: str = "Document uploaded successfully"


class DocumentResponse(BaseModel):
    id: uuid.UUID
    filename: str
    status: DocumentStatus
    original_url: str | None = None
    result_url: str | None = None
    created_at: datetime
    updated_at: datetime


class ProcessingLogResponse(BaseModel):
    id: uuid.UUID
    stage: str
    message: str
    timestamp: str

    model_config = {"from_attributes": True}
