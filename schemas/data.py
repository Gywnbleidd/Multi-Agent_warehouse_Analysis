from typing import Annotated, Any

from pydantic import BaseModel, Field


class TableMetadata(BaseModel):
    table_name: str
    row_count: int | None = None
    columns: list[dict[str, str]]


class TablePreviewResponse(BaseModel):
    table_name: str
    limit: int
    rows: list[dict[str, Any]]


class IngestionRequest(BaseModel):
    source_file: Annotated[str, Field(examples=["olist_orders_dataset.csv"], description="Name of the source file to ingest")]
    target_table: Annotated[str, Field(examples=["ORDERS"], description="Destination table name")]

class IngestionResponse(BaseModel):
    job_id: str
    status: str
    message: str
