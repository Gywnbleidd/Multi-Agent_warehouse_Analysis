import contextlib
import logging

import snowflake.connector
from snowflake.connector.errors import Error as SnowflakeError
from starlette.concurrency import run_in_threadpool

from config import settings

logger= logging.getLogger(__name__)

def create_sync_connection():
    """Centralized helper to instantiate a synchronous Snowflake connection."""
    return snowflake.connector.connect(
        user=settings.SNOWFLAKE_USER,
        password=settings.SNOWFLAKE_PASSWORD,
        account=settings.SNOWFLAKE_ACCOUNT,
        warehouse=settings.SNOWFLAKE_WAREHOUSE,
        database=settings.SNOWFLAKE_DATABASE,
        schema=settings.SNOWFLAKE_SCHEMA,
        role=settings.SNOWFLAKE_ROLE,
        login_timeout=25,
        network_timeout=45,
        session_parameters={"STATEMENT_TIMEOUT_IN_SECONDS": settings.SNOWFLAKE_STATEMENT_TIMEOUT, "QUERY_TAG": "Snowflake-Agent-API"}
    )

def _verify_snowflake_connection() -> None:
    """Synchronously opens, tests, and safely closes a Snowflake connection."""
    with contextlib.closing(create_sync_connection()) as connection, connection.cursor() as cur:
        cur.execute("SELECT CURRENT_VERSION()")
        cur.fetchone()

async def test_snowflake_connection() -> bool:
    """Asynchronously runs the connection verification in a thread pool."""
    try:
        await run_in_threadpool(_verify_snowflake_connection)
        return True
    except SnowflakeError as e:
        logger.error("Error testing Snowflake connection: %s", e)
        return False