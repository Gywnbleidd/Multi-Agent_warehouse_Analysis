from typing import Annotated, Any

from pydantic import BaseModel, Field


class RAGIngestRequest(BaseModel):

    limit: Annotated[int | None, Field(gt=0, description="Max number of reviews to ingest")] = 1000


class RAGIngestResponse(BaseModel):
    status: str
    documents_indexed: int
    message: str


class RAGStatusResponse(BaseModel):
    status: str
    index_loaded: bool
    total_chunks: int
    total_source_reviews: int
    storage_backend: str
    error: str | None = None


class DocumentInfo(BaseModel):
    chunk_id: str
    review_id: str
    chunk_text: str
    metadata: dict[str, Any]