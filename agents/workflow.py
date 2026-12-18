import logging
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph

from agents.rag_agent import rag_agent_node
from agents.sql_agent import sql_agent_node
from agents.state_schema import InvestigationState, RouteDecision

logger = logging.getLogger(__name__)

async def router_node(state: InvestigationState) -> dict[str, Any]:
    """Classifies the user query to decide whether to run SQL, RAG, or both."""
    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
    structured_llm = llm.with_structured_output(RouteDecision)

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """Classify the user's e-commerce question into one of three routes:
- 'sql_only': Pure metrics, counts, totals, averages, rankings, or structured filters.
- 'rag_only': Pure qualitative customer feedback, opinions, complaints, or review themes.
- 'hybrid': Needs BOTH numbers/metrics AND customer review feedback.""",
        ),
        ("user", "{query}"),
    ])

    try:
        messages = await prompt.ainvoke({"query": state.query})
        decision = await structured_llm.ainvoke(messages)
        if isinstance(decision, RouteDecision):
            return {"route": decision.route}
    except Exception as e:
        logger.warning("Router failed, defaulting to hybrid: %s", e)

    return {"route": "hybrid"}


def route_after_router(state: InvestigationState) -> str:
    """After router: skip SQL if the question is rag_only."""
    if state.route == "rag_only":
        return "rag_agent"
    return "sql_agent"


def route_after_sql(state: InvestigationState) -> str:
    """After SQL: skip RAG if the question is sql_only."""
    if state.route == "sql_only":
        return "synthesizer"
    return "rag_agent"


async def synthesis_node(state: InvestigationState) -> dict[str, Any]:
    """Synthesizes structured metrics and unstructured evidence using Gemini."""
    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0.2)
    
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """You are an expert e-commerce business analyst. Synthesize a clear, concise investigation report "
            "using the provided SQL metrics and/or RAG customer reviews. "
            "Rules: Do NOT invent memo headers or fake dates (no To/From/Date). "
            "Review scores are always on a 1-to-5 star scale. "
            "Only cite numbers present in the SQL results.""",
        ),
        ("user", """
User Question: {query}

[Quantitative SQL Results]
{sql_query}
Result Data:
{sql_result}

[Qualitative RAG Customer Evidence]
{rag_context}

Provide a structured, comprehensive business analysis answering the user's question with actionable insights.
""")
    ])

    formatted_messages = await prompt.ainvoke({
        "query": state.query or "N/A",
        "sql_query": state.sql_query or "N/A",
        "sql_result": state.sql_result or "No data",
        "rag_context": state.rag_context or "No data"
    })

    response = await llm.ainvoke(formatted_messages)

    if isinstance(response.content, str):
        final_answer = response.content
    else:
        final_answer = "".join(
            block if isinstance(block, str) else block.get("text", "")
            for block in response.content
        )
    return {"final_answer": final_answer}

workflow = StateGraph(InvestigationState)

workflow.add_node("router", router_node)
workflow.add_node("sql_agent", sql_agent_node)
workflow.add_node("rag_agent", rag_agent_node)
workflow.add_node("synthesizer", synthesis_node)

workflow.set_entry_point("router")
workflow.add_conditional_edges(
    "router",
    route_after_router,
    {"sql_agent": "sql_agent", "rag_agent": "rag_agent"},
)
workflow.add_conditional_edges(
    "sql_agent",
    route_after_sql,
    {"rag_agent": "rag_agent", "synthesizer": "synthesizer"},
)
workflow.add_edge("rag_agent", "synthesizer")
workflow.add_edge("synthesizer", END)

app_graph = workflow.compile()