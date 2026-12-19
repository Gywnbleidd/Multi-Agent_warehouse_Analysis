import logging
import uuid

from fastapi import APIRouter, HTTPException, Query

from agents.state_schema import InvestigationState
from agents.workflow import app_graph
from router.investigation_schema import InvestigationRequest, InvestigationResponse
from services.history_service import history_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/investigations", tags=["Investigations"])


@router.post("", response_model=InvestigationResponse)
async def run_investigation(payload: InvestigationRequest):
    """Submit a natural-language business question to the LangGraph multi-agent system."""
    investigation_id = str(uuid.uuid4())
    initial_state = InvestigationState(investigation_id=investigation_id, query=payload.query)

    try:
        final_state = await app_graph.ainvoke(initial_state)

        has_errors = bool(final_state.get("errors"))
        status = "completed_with_errors" if has_errors else "completed"

        returned_id = final_state.get("investigation_id")
        if not isinstance(returned_id, str) or returned_id != investigation_id:
            raise ValueError(f"State ID mismatch: expected {investigation_id}, got {returned_id}")

        response = InvestigationResponse(
            investigation_id=returned_id,
            query=final_state.get("query", payload.query),
            status=status,
            sql_query=final_state.get("sql_query"),
            sql_result=final_state.get("sql_result"),
            rag_context=final_state.get("rag_context"),
            final_answer=final_state.get("final_answer") or "No synthesis generated",
        )

        # Save to Snowflake history without failing the user's request if storage hiccups
        try:
            await history_service.save_investigation(response.model_dump())
        except Exception as save_err:
            logger.error("Failed to save investigation %s to history: %s", returned_id, save_err)

        return response
    except Exception as e:
        logger.exception("Investigation failed")
        raise HTTPException(status_code=500, detail=f"Investigation failed: {e!s}")


@router.get("", response_model=list[InvestigationResponse])
async def list_investigations(limit: int = Query(default=20, ge=1, le=100)):
    """List recent investigations stored in Snowflake."""
    try:
        return await history_service.list_investigations(limit=limit)
    except Exception as e:
        logger.exception("Failed to list investigations")
        raise HTTPException(status_code=500, detail=f"Failed to list investigations: {e!s}")


@router.get("/{investigation_id}", response_model=InvestigationResponse)
async def get_investigation(investigation_id: str):
    """Fetch a single past investigation by ID."""
    try:
        record = await history_service.get_investigation(investigation_id)
        if not record:
            raise HTTPException(status_code=404, detail=f"Investigation {investigation_id} not found.")
        return record
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Failed to fetch investigation %s", investigation_id)
        raise HTTPException(status_code=500, detail=f"Failed to fetch investigation: {e!s}")