import contextlib
import logging
from typing import Any

from starlette.concurrency import run_in_threadpool

from database import create_sync_connection

logger = logging.getLogger(__name__)


class HistoryService:
    def _sync_save_investigation(self, record: dict[str, Any]) -> None:
        """Inserts a completed investigation into Snowflake."""
        insert_query = """
            INSERT INTO INVESTIGATION_HISTORY (
                INVESTIGATION_ID, QUERY, STATUS, SQL_QUERY, SQL_RESULT, RAG_CONTEXT, FINAL_ANSWER
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        params = (
            record["investigation_id"],
            record["query"],
            record["status"],
            record.get("sql_query"),
            record.get("sql_result"),
            record.get("rag_context"),
            record["final_answer"],
        )
        with contextlib.closing(create_sync_connection()) as conn, conn.cursor() as cur:
            cur.execute(insert_query, params)
            conn.commit()

    async def save_investigation(self, record: dict[str, Any]) -> None:
        await run_in_threadpool(self._sync_save_investigation, record)

    def _sync_list_investigations(self, limit: int) -> list[dict[str, Any]]:
        """Fetches the most recent investigations, newest first."""
        query = """
            SELECT
                INVESTIGATION_ID, QUERY, STATUS, SQL_QUERY, SQL_RESULT, RAG_CONTEXT, FINAL_ANSWER, CREATED_AT
            FROM INVESTIGATION_HISTORY
            ORDER BY CREATED_AT DESC
            LIMIT %s
        """
        with contextlib.closing(create_sync_connection()) as conn, conn.cursor() as cur:
            cur.execute(query, (limit,))
            rows = cur.fetchall()

        results = []
        for row in rows:
            inv_id, user_query, status, sql_query, sql_result, rag_context, final_answer, created_at = row
            results.append({
                "investigation_id": inv_id,
                "query": user_query,
                "status": status,
                "sql_query": sql_query,
                "sql_result": sql_result,
                "rag_context": rag_context,
                "final_answer": final_answer,
                "created_at": created_at.isoformat() if created_at else None,
            })
        return results

    async def list_investigations(self, limit: int = 20) -> list[dict[str, Any]]:
        return await run_in_threadpool(self._sync_list_investigations, limit)

    def _sync_get_investigation(self, investigation_id: str) -> dict[str, Any] | None:
        """Fetches a single investigation by its ID."""
        query = """
            SELECT
                INVESTIGATION_ID, QUERY, STATUS, SQL_QUERY, SQL_RESULT, RAG_CONTEXT, FINAL_ANSWER, CREATED_AT
            FROM INVESTIGATION_HISTORY
            WHERE INVESTIGATION_ID = %s
        """
        with contextlib.closing(create_sync_connection()) as conn, conn.cursor() as cur:
            cur.execute(query, (investigation_id,))
            row = cur.fetchone()

        if not row:
            return None

        inv_id, user_query, status, sql_query, sql_result, rag_context, final_answer, created_at = row
        return {
            "investigation_id": inv_id,
            "query": user_query,
            "status": status,
            "sql_query": sql_query,
            "sql_result": sql_result,
            "rag_context": rag_context,
            "final_answer": final_answer,
            "created_at": created_at.isoformat() if created_at else None,
        }

    async def get_investigation(self, investigation_id: str) -> dict[str, Any] | None:
        return await run_in_threadpool(self._sync_get_investigation, investigation_id)


history_service = HistoryService()