# Snowflake Warehouse Multi-Agent Analytics System — Project Reference

## 1. System Overview

A hybrid e-commerce warehouse analytics backend and web interface built around **Snowflake**, **FastAPI**, **LangGraph**, and **Google Gemini**. The system combines:

* **Quantitative SQL analytics:** Natural-language-to-SQL generation executed against cleaned Snowflake staging tables (`STG_*`).
* **Qualitative RAG retrieval:** Vector similarity search over customer reviews stored natively in Snowflake (`VECTOR(FLOAT, 768)`).
* **Synthesis:** A final analyst node that merges SQL metrics and customer review evidence into a structured business report.

---

## 2. Tech Stack & Core Configuration

* **API & Web Framework:** FastAPI (`async/await`), Starlette (`run_in_threadpool` for sync driver/embedding calls), Jinja2 templates, and static frontend assets.
* **Agent Orchestration:** LangGraph (`StateGraph`, `END`, `ainvoke`) with a shared Pydantic `InvestigationState` schema.
* **LLM & Embeddings:**
* Chat & synthesis / structured SQL generation: `ChatGoogleGenerativeAI` (`gemini-2.5-flash`).
* Embeddings: Google GenAI embeddings (`text-embedding-004` / `GoogleGenAIEmbedding` aligned to 768-dimensional vectors).


* **Data Warehouse & Vector Store:** Snowflake (`OLIST_AI_DB` / `STAGING` schema by default, `snowflake-connector-python`), with `REVIEW_VECTOR_STORE` using `VECTOR(FLOAT, 768)` and `VECTOR_COSINE_SIMILARITY`.
* **Data & Chunking (Ingestion):** LlamaIndex `Document` and `SimpleNodeParser` (`chunk_size=512`, `chunk_overlap=50`).
* **Tooling & Quality:** Pylance type checking and Ruff/Flake8 linting.

---

## 3. Project File Structure

Exact file paths vary slightly depending on whether modules live at the project root or under an `app/` package; standardize imports consistently across the codebase:

```text
project-root/
├── main.py                        # FastAPI app, lifespan Snowflake check, routers, HTML & static mounts
├── database.py                    # Snowflake env config, create_sync_connection(), session timeout
├── agents/
│   ├── state_schema.py            # InvestigationState Pydantic model
│   ├── sql_schema.py              # SQLGeneration structured output model
│   ├── sql_agent.py               # sql_agent_node: NL->SQL via structured Gemini + Snowflake query execution
│   ├── rag_agent.py               # rag_agent_node: query embedding + Snowflake VECTOR_COSINE_SIMILARITY search
│   └── workflow.py                # synthesis_node + StateGraph wiring (sql_agent -> rag_agent -> synthesizer)
├── services/
│   └── rag_service.py             # RAGService: review ingestion, vector store status, listing, deletion
├── routers/
│   ├── investigations.py          # POST /investigations invoking compiled graph -> InvestigationResponse
│   ├── rag.py                     # RAG admin/status/ingest/document endpoints (planned/wiring)
│   ├── data.py                    # Data management endpoints (mounted in main.py plan)
│   ├── health.py                  # Health check endpoints (mounted in main.py plan)
│   └── investigation_schema.py    # InvestigationRequest & InvestigationResponse Pydantic schemas
├── templates/
│   ├── dashboard.html             # Dashboard UI page
│   ├── history.html               # Investigation history UI page
│   └── investigate.html           # Interactive investigation UI page
└── static/
    └── js/
        ├── api.js                 # Shared fetch() wrapper with timeout (AbortController) & error handling
        └── investigate.js         # Form submission & DOM rendering for /investigations

```

---

## 4. Key Architectural & Logic Decisions

1. **Explicit Async Invocation Over Pipe (`|`) Chains:** Replaced `prompt | llm` piping with explicit `await prompt.ainvoke(...)` followed by `await llm.ainvoke(...)` or `await structured_llm.ainvoke(...)` to improve readability, debugging, and Pylance type inference.
2. **Structured Output for SQL Generation:** Used `llm.with_structured_output(SQLGeneration)` with `temperature=0` and `OLIST_SCHEMA_CONTEXT` covering the `STG_*` staging tables, stripping markdown code fences before running SQL.
3. **Pydantic State with Dot Notation & Safe Output Normalization:** `InvestigationState` uses attribute access (`state.query`, `state.sql_query`, `state.sql_result`, `state.rag_context`) inside nodes, while `investigations.py` normalizes `app_graph.ainvoke(...)` output via `model_dump()` / `dict()` before reading fields.
4. **Threadpool Isolation for Blocking I/O:** Synchronous Snowflake connector calls and embedding calls run inside `run_in_threadpool(...)` (using positional args or a zero-argument `lambda` when passing keyword arguments) so FastAPI's async event loop is not blocked.
5. **Graceful Degradation & Error Tracking:** Nodes catch exceptions and return error details in `errors` along with fallback messages (`sql_query`, `sql_result`, `rag_context`) rather than crashing mid-graph; `synthesis_node` also normalizes string vs. list/block `response.content` outputs.
6. **Separation of HTML Page Routes and JSON REST APIs:** Jinja2 routes (`/`, `/history`, `/investigate`) serve HTML pages while REST endpoints (`/investigations`, `/rag/...`, `/data/...`, `/health`) exchange JSON, called from modular frontend JS files (`static/js/api.js`, `static/js/investigate.js`).
7. **Snowflake Session & Query Guardrails:** `create_sync_connection()` sets `STATEMENT_TIMEOUT_IN_SECONDS = 30`, prompts enforce `LIMIT` clauses, and planned SQL guardrails block mutating statements (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `MERGE`, `CREATE`, `COPY`).

---

## 5. Current Status & Exact Next Steps

* **Estimated Completion:** ~85–90% of the core backend and workflow is in place; final cleanup, entry-point wiring, and live end-to-end verification remain.

### Exact Next Steps

1. **Finish `rag_service.py` cleanup:**
* Replace `"text-embedding-3-small"` with a Google embedding model matching your 768-dimension `VECTOR(FLOAT, 768)` setup (such as `"text-embedding-004"` or `"gemini-embedding-001"` with verified 768 dimensions).
* Implement `sync_system_status()` (used by `get_status()`) to query chunk and distinct review counts and handle Snowflake database errors cleanly.
* Align `_sync_ingest_snowflake_reviews` source table/column names (`review_id`, `review_score`, `review_comment_message` / `STG_ORDER_REVIEWS` or `customer_reviews`) with the actual Snowflake schema.


2. **Apply remaining fixes across `agents/` and `routers/investigations.py`:**
* In `rag_agent.py`: fix `"text-embedding-004"` spelling, use `"\n".join(snippets)` instead of `"/n"`, and guard against empty/whitespace/None `state.query` before embedding.
* In `sql_agent.py`: return `"No rows returned."` when `rows` is empty, and double-check exact column names in `OLIST_SCHEMA_CONTEXT` (such as `product_name_length` vs. `product_name_lenght`).
* In `workflow.py`: standardize the `InvestigationState` import path to match `agents.state_schema`.
* In `routers/investigations.py`: normalize `raw_state` from `await app_graph.ainvoke(initial_state)` via `model_dump()` / `dict()` before `.get(...)` access.


3. **Create/finalize `database.py` and `main.py`:**
* Centralize Snowflake environment validation, connection creation, and statement timeout in `database.py`.
* Wire `lifespan` startup connectivity check, API routers, static files (`/static`), and HTML template routes (`/`, `/history`, `/investigate`) in `main.py`.


4. **Run static checks & live end-to-end tests:**
* Run Pylance and Ruff/Flake8 across the codebase to clear type and lint errors.
* Verify `len(embedding) == 768`, ingest sample reviews into `REVIEW_VECTOR_STORE`, start Uvicorn, and test `POST /investigations` with a hybrid SQL + RAG query.