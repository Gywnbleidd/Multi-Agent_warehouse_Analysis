import uuid

from fastapi import APIRouter, HTTPException

from agents.state_schema import InvestigationState
from agents.workflow import app_graph
from router.investigation_schema import InvestigationRequest, InvestigationResponse

router = APIRouter(prefix="/investigations", tags=["Investigations"])

@router.post("", response_model=InvestigationResponse)
async def run_investigation(payload: InvestigationRequest):
    """
    Submit a natural-language business question to the LangGraph multi-agent system.
    """
    investigation_id = str(uuid.uuid4())
    initial_state = InvestigationState( investigation_id=investigation_id, query=payload.query)

    try:
        # Run the ENTIRE compiled graph (SQL Agent -> RAG Agent -> Synthesizer
        final_state = await app_graph.ainvoke(initial_state)

        # Determine status based on whether any errors were logged during execution

        has_errors = bool(final_state.get("errors"))
        status = "completed_with_errors" if has_errors else "completed"

        returned_id = final_state.get("investigation_id")
        if  not isinstance(returned_id, str) or returned_id != investigation_id:
            raise ValueError(f"State ID mismatch: expected {investigation_id}, got {returned_id}")

        return InvestigationResponse(
            investigation_id=returned_id,
            query=final_state.get("query", payload.query),
            status=status,
            sql_query=final_state.get("sql_query"),
            sql_result=final_state.get("sql_result"),
            rag_context=final_state.get("rag_context"),
            final_answer=final_state.get("final_answer") or "No synthesis generated"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Investigation failed: {e!s}")