import contextlib
import re
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from starlette.concurrency import run_in_threadpool

from agents.sql_schema import SQLGeneration
from agents.state_schema import InvestigationState
from database import create_sync_connection

OLIST_SCHEMA_CONTEXT = """
You are an expert Snowflake SQL developer. The database is ECOMMERCE_DATA and uses the PUBLIC schema with these exact Olist e-commerce tables:
1. ORDER_STATUS_OLIST (order_id, order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date, customer_unique_id)
2. ORDER_ITEMS_OLIST (order_id, product_id, seller_id, shipping_limit_date, price, freight_value, item_total, has_invalid_amount)
3. CUSTOMERS_OLIST (customer_unique_id, customer_zip_code_prefix, customer_city, customer_state, customer_id_record_count, is_repeated_customer_id)
4. PRODUCTS_TRANSLATED_OLIST (product_id, product_category_name_en, product_name_length, product_description_length, product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm, has_invalid_numeric_attribute)
5. SELLER_DETAILS_OLIST (seller_id, seller_zip_code_prefix, seller_city, seller_state)
6. ORDER_REVIEWS_TRANSLATED_OLIST (review_id, order_id, review_score, review_creation_date, review_answer_timestamp, is_message_missing, is_title_missing)
7. ORDER_PAYMENTS_OLIST (order_id, payment_sequential, payment_type, payment_installments, payment_value, is_zero_value_payment, is_zero_installment, is_undefined_payment_type)
8. GEOLOCATION_OLIST (geolocation_zip_code_prefix, geolocation_city, geolocation_state)

Write a valid, read-only Snowflake SQL query to answer the user question using these exact table and column names. Return ONLY the raw SQL query with no markdown blocks or extra commentary. Always include a LIMIT clause (max 100 rows).
When using GROUP BY, always ORDER BY an aggregated column or its alias (e.g. ORDER BY avg_review_score DESC), never an unaggregated column."""

BLOCKED_SQL_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "MERGE",
    "CREATE",
    "COPY",
    "GRANT",
    "REVOKE",
    "REVIEW_COMMENT_MESSAGE",
    "REVIEW_COMMENT_MESSAGE_EN",
    "REVIEW_COMMENT_TITLE",
    "REVIEW_COMMENT_TITLE_EN", 
}

def _validate_read_only_sql(query: str) -> None:
    """Ensures the LLM_generated SQL is a single read-only SELECT or WITH query."""
    cleaned = query.strip().rstrip(";")
    upper = cleaned.upper()

    if not upper.startswith(("SELECT", "WITH")):
        raise ValueError("SQL query must start with SELECT or WITH.")

    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are not allowed.")

    for keyword in BLOCKED_SQL_KEYWORDS:
        if re.search(rf"\b{keyword}\b", upper):
            raise ValueError(f"Blocked SQL keyword detected: {keyword}")

MAX_ROWS = 20
MAX_RESULT_CHARS = 4000


    
def _sync_execute_sql(query: str) -> str:
    _validate_read_only_sql(query)

    safe_query = query.strip().rstrip(";")
    if not re.search(r"\bLIMIT\b", safe_query, re.IGNORECASE):
        safe_query = f"{safe_query} LIMIT 100"

    with contextlib.closing(create_sync_connection()) as connection, connection.cursor() as cur:
        cur.execute(safe_query)
        if not cur.description:
            return "Query executed successfully, but no rows to display."
        columns = [col[0].lower() for col in cur.description]
        rows = cur.fetchmany(MAX_ROWS)
    if not rows:
        return "No rows returned."
    
    result_lines = [", ".join(columns)]
    for row in rows:
        result_lines.append(", ".join(str(val)[:200] for val in row))

    result = "\n".join(result_lines)

    if len(result) > MAX_RESULT_CHARS:
        return result[:MAX_RESULT_CHARS] + "\n... (truncated)"
    return result
    
async def sql_agent_node(state: InvestigationState) -> dict[str, Any]:
    """Generates and exectutes a SQL query"""
    query = state.query
    sql_text = "ERROR_GENERATING_SQL" 

    try:
        llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
        structured_llm = llm.with_structured_output(SQLGeneration)

        prompt = ChatPromptTemplate.from_messages([
            ("system", OLIST_SCHEMA_CONTEXT),
            ("user", "{query}"),
        ])
        messages = await prompt.ainvoke({"query": query})
        response = await structured_llm.ainvoke(messages)

        if not isinstance(response, SQLGeneration):
            raise TypeError("LLM failed to return a valid SQLGeneration object.")

        sql_text = response.sql_query.replace("```sql", "").replace("```", "").strip()
        sql_result = await run_in_threadpool(_sync_execute_sql, sql_text)

        return {
            "sql_query": sql_text,
            "sql_result": sql_result,
        }

    except Exception as e:
        return {
            "sql_query": sql_text,
            "sql_result": f"failed to execute SQL: {e!s}",
            "errors": [str(e)],
        }
    
    
                            
                            