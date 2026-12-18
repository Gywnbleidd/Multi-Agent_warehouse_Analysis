import contextlib
import json
import logging
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from starlette.concurrency import run_in_threadpool

from agents.state_schema import InvestigationState, RAGFilters
from database import create_sync_connection

logger = logging.getLogger(__name__)

async def _extract_filters(query: str) -> RAGFilters:
    """Uses Gemini to extract optional metadata filters from the user's question."""
    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
    structured_llm = llm.with_structured_output(RAGFilters)
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """Extract optional search filters from the user's question about e-commerce reviews.
Only fill a field if the user explicitly mentions it; otherwise leave it null:
- category: English product category keyword (e.g. 'Health & Beauty', 'Watches', 'Bed').
- customer_state: 2-letter Brazilian state code (e.g. 'SP', 'RJ', 'MG', 'BA').
- min_score: minimum review score (1 to 5).
- max_score: maximum review score (1 to 5). For 'negative' or 'bad' reviews, use max_score=2; for 'positive' or 'good' reviews, use min_score=4.""",
        ),
        ("user", "{query}"),
    ])
    try:
        messages = await prompt.ainvoke({"query": query})
        result = await structured_llm.ainvoke(messages)
        if isinstance(result, RAGFilters):
            return result
    except Exception as e:
        logger.warning("Filter extraction failed, running unfiltered search: %s", e)
    return RAGFilters()
def _sync_vector_search(query: str, filters: RAGFilters) -> str:
    embeddings = GoogleGenerativeAIEmbeddings(
        model="gemini-embedding-001",
        output_dimensionality=768,
    )
    query_vector = embeddings.embed_query(query)
    vector_str = json.dumps(query_vector)
    where_clauses: list[str] = []
    params: list[Any] = [vector_str]
    if filters.category:
        where_clauses.append("METADATA:category::STRING ILIKE %s")
        params.append(f"%{filters.category}%")
    if filters.customer_state:
        where_clauses.append("UPPER(METADATA:customer_state::STRING) = UPPER(%s)")
        params.append(filters.customer_state)
    if filters.min_score is not None:
        where_clauses.append("METADATA:review_score::INT >= %s")
        params.append(filters.min_score)
    if filters.max_score is not None:
        where_clauses.append("METADATA:review_score::INT <= %s")
        params.append(filters.max_score)
    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    search_query = f"""
        SELECT
            chunk_text,
            review_id,
            metadata,
            VECTOR_COSINE_SIMILARITY(
                embedding,
                PARSE_JSON(%s)::VECTOR(FLOAT, 768)
            ) AS similarity
        FROM review_vector_store
        {where_sql}
        ORDER BY similarity DESC
        LIMIT 5
    """
    with contextlib.closing(create_sync_connection()) as connection, connection.cursor() as cur:
        cur.execute(search_query, params)
        rows = cur.fetchall()
    snippets = []
    for chunk_text, review_id, raw_meta, similarity in rows:
        if isinstance(raw_meta, str):
            try:
                metadata = json.loads(raw_meta)
            except json.JSONDecodeError:
                metadata = {}
        else:
            metadata = raw_meta or {}
        score = metadata.get("review_score", "N/A")
        category = metadata.get("category", "N/A")
        state = metadata.get("customer_state", "N/A")
        snippets.append(
            f"- [Review ID: {review_id} | Score: {score} | Category: {category} | State: {state} | Similarity: {similarity:.3f}] {chunk_text}"
        )
    return "\n".join(snippets) if snippets else "No relevant customer reviews found."
async def rag_agent_node(state: InvestigationState) -> dict[str, Any]:
    """Searches Snowflake vector store using Google embeddings and optional metadata filters."""
    query = (state.query or "").strip()
    if not query:
        return {
            "rag_context": "No query provided for vector search.",
            "errors": ["Empty or missing query in RAG agent."],
        }
    try:
        filters = await _extract_filters(query)
        logger.info("RAG filters extracted: %s", filters.model_dump(exclude_none=True))
        rag_context = await run_in_threadpool(_sync_vector_search, query, filters)
        return {"rag_context": rag_context}
    except Exception as e:
        return {
            "rag_context": f"RAG search failed: {e!s}",
            "errors": [str(e)],
        }
    
