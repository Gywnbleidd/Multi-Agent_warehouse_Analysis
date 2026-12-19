from typing import Annotated

from pydantic import BaseModel, Field


class InvestigationRequest(BaseModel):
    query: Annotated[str, Field(min_length=1, description="Natural Language question to investigate across SQL")]


class InvestigationResponse(BaseModel):
    investigation_id:str
    query:str
    status:str
    sql_query:str|None = None
    sql_result:str|None=None
    rag_context: str|None=None
    final_answer:str
    created_at: str | None = None