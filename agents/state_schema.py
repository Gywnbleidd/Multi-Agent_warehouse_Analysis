import operator
from typing import Annotated, Literal

from pydantic import BaseModel, Field


class InvestigationState(BaseModel):
    """
    Pydantic-validated shared state passed between LangGraph nodes.
    """
    investigation_id: str
    query: str
    route: str = "hybrid"
    sql_query:str|None = None
    sql_result:str|None = None
    rag_context:str|None = None
    final_answer:str|None = None
    errors: Annotated[list[str], operator.add] = Field(default_factory=list)

class RouteDecision(BaseModel):
    route: Literal["sql_only", "rag_only", "hybrid"]


class RAGFilters(BaseModel):
    """Optional metadata filters extracted from the user's question."""
    category: str | None = None
    customer_state: str | None = None
    min_score: int | None = None
    max_score: int | None = None

