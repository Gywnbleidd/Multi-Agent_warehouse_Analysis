import contextlib
import json
import logging
from typing import Any

from llama_index.core import Document
from llama_index.core.node_parser import SimpleNodeParser
from llama_index.embeddings.google_genai import GoogleGenAIEmbedding
from snowflake.connector.errors import DatabaseError, ProgrammingError
from starlette.concurrency import run_in_threadpool

from database import create_sync_connection

logger = logging.getLogger(__name__)


class RAGService: 
    def __init__(self):
        self.embed_model = GoogleGenAIEmbedding(model_name="gemini-embedding-001",  embedding_config={"output_dimensionality": 768})
    def _sync_ingest_snowflake_reviews(self, limit: int) -> int:
        """Fetches enriched customer reviews from Snowflake, chunks them, computes embeddings, and stores them."""
        fetch_query = """
         SELECT
                r.REVIEW_ID,
                r.REVIEW_SCORE,
                COALESCE(r.REVIEW_COMMENT_TITLE_EN, r.REVIEW_COMMENT_TITLE) AS REVIEW_TITLE,
                COALESCE(r.REVIEW_COMMENT_MESSAGE_EN, r.REVIEW_COMMENT_MESSAGE) AS REVIEW_MESSAGE,
                c.CUSTOMER_STATE,
                oi.SELLER_ID,
                COALESCE(p.PRODUCT_CATEGORY_NAME_EN, 'unknown') AS CATEGORY
            FROM ORDER_REVIEWS_TRANSLATED_OLIST r
            JOIN ORDER_STATUS_OLIST o ON r.ORDER_ID = o.ORDER_ID
            JOIN CUSTOMERS_OLIST c ON o.CUSTOMER_UNIQUE_ID = c.CUSTOMER_UNIQUE_ID
            JOIN ORDER_ITEMS_OLIST oi ON r.ORDER_ID = oi.ORDER_ID
            JOIN PRODUCTS_TRANSLATED_OLIST p ON oi.PRODUCT_ID = p.PRODUCT_ID
            WHERE r.IS_MESSAGE_MISSING = FALSE OR r.IS_TITLE_MISSING = FALSE
            QUALIFY ROW_NUMBER() OVER (PARTITION BY r.REVIEW_ID ORDER BY oi.PRODUCT_ID) = 1
            LIMIT %s
    """
        with contextlib.closing(create_sync_connection()) as connection, connection.cursor() as cur:
            cur.execute(fetch_query, (limit,))
            rows = cur.fetchall()

            documents = []
            for review_id, score, title, message, customer_state, seller_id, category in rows:
                parts = [text.strip() for text in (title, message) if text and text.strip()]
                full_text = ": ".join(parts)
                if not full_text:
                    continue

                doc = Document(
                    text=full_text,
                    id_=f"review_{review_id}",
                    metadata={
                        "review_id": review_id,
                        "review_score": score,
                        "customer_state": customer_state,
                        "seller_id": seller_id,
                        "category": category,
                        "source": "snowflake_reviews",
                    },
                )
                documents.append(doc)

            if not documents:
                return 0

            # Parse documents into smaller text chunks (nodes)
            parser = SimpleNodeParser.from_defaults(chunk_size=512, chunk_overlap=50)
            nodes = parser.get_nodes_from_documents(documents)

            insert_query = """
            MERGE INTO review_vector_store AS target
            USING ( 
                 SELECT
                 %s AS chunk_id,
                 %s AS review_id,
                 %s AS chunk_text,
                 PARSE_JSON(%s)::VECTOR(FLOAT, 768) AS embedding,
                 PARSE_JSON(%s) AS metadata
                 ) AS source
                 ON target.chunk_id = source.chunk_id
                 WHEN NOT MATCHED THEN
                 INSERT (chunk_id, review_id, chunk_text, embedding, metadata)
                 VALUES (source.chunk_id, source.review_id, source.chunk_text, source.embedding, source.metadata)"""
            
            inserted_count = 0

            for idx, node in enumerate(nodes):
                review_id = node.metadata.get("review_id")
                chunk_id = f"{review_id}_chunk_{idx}"
                chunk_text = node.get_content()
                metadata_json = json.dumps(node.metadata)

                #Generate vector embedding as a python list
                embedding_vector = self.embed_model.get_text_embedding(chunk_text)
                #format embedding vector as a string for snowflake VECTOR insertion
                vector_str = json.dumps(embedding_vector)

                cur.execute(insert_query, (chunk_id, str(review_id), chunk_text, vector_str, metadata_json)
                )
                if cur.rowcount and cur.rowcount > 0:
                    inserted_count += cur.rowcount
            connection.commit()
        return inserted_count


    
    async def ingest_reviews(self, limit: int) -> int:
        """Asynchronously ingests reviews into snowflake vector storage."""
        return await run_in_threadpool(self._sync_ingest_snowflake_reviews, limit)
   
    def _fetch_vector_store_status(self) -> dict[str, Any]:

        """Synchronously checks Snowflake vector table stats and service readiness."""
        try:
            with contextlib.closing(create_sync_connection()) as connection, connection.cursor() as cur:
                cur.execute("SELECT COUNT(*), COUNT(DISTINCT review_id) FROM review_vector_store")
                row = cur.fetchone()
                total_chunks = int(row[0]) if row and row[0] is not None else 0
                total_reviews = int(row[1]) if row and row[1] is not None else 0

                return {
                    "status": "healthy",
                    "index_loaded": total_chunks > 0,
                    "total_chunks": total_chunks,
                    "total_source_reviews": total_reviews,
                    "storage_backend": "Snowflake Native Vector Table",
                }
        except (ProgrammingError, DatabaseError) as e:
            return {
                "status": "degraded",
                "index_loaded": False,
                "total_chunks": 0,
                "total_source_reviews": 0,
                "storage_backend": "Snowflake Native Vector Table",
                "error": f"Snowflake database error {e.errno} ({e.sqlstate}): {e.msg}",
            }
    async def get_vector_store_status(self) -> dict[str, Any]:
        return await run_in_threadpool(self._fetch_vector_store_status)

    def _sync_list_documents(self) -> list[dict[str, Any]]:
        with contextlib.closing(create_sync_connection()) as conn, conn.cursor() as cur:
            cur.execute("SELECT chunk_id, review_id, chunk_text, metadata FROM review_vector_store LIMIT 50")
            rows = cur.fetchall()
            results = []
            for chunk_id, review_id, chunk_text, raw_meta in rows:
                text = chunk_text or ""
                preview = text[:150] + "..." if len(text) > 150 else text

                if isinstance(raw_meta, str):
                    metadata = json.loads(raw_meta)
                else:
                    metadata = raw_meta or {}
                
                results.append({
                    "chunk_id": chunk_id,
                    "review_id": review_id,
                    "chunk_text": preview,
                    "metadata": metadata,
                })
            return results
        
    async def list_documents(self) -> list[dict[str, Any]]:
        return await run_in_threadpool(self._sync_list_documents)

    def _sync_delete_document(self, review_id: str) -> bool:
        try: 
            with contextlib.closing(create_sync_connection()) as conn, conn.cursor() as cur:
                cur.execute("DELETE FROM review_vector_store WHERE review_id = %s", (review_id,))
                deleted = bool(cur.rowcount and cur.rowcount >0)
                conn.commit()
            return deleted
            
        except (ProgrammingError, DatabaseError) as e:
            logger.error("Snowflake error deleting review %s: %s", review_id, e)
            return False

    async def delete_document(self, review_id: str) -> bool:
        """Asynchronously delete chunks associated with a review ID from Snowflake."""
        return await run_in_threadpool(self._sync_delete_document, review_id)

rag_service = RAGService()