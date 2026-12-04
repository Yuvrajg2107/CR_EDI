# System Architecture & Technical Specifications

## ChainReaction of Innovation Platform

---

## 1. High-Level Architecture Diagram

```
+-----------------------------------------------------------------------------------+
|                              Web Application & UI                                  |
|  - Vis.js 6-Layer Knowledge Graph Canvas     - Universal Discovery Controller     |
|  - Forward & Backward Reasoning Console      - Innovation Opportunity Explorer    |
|  - 5-Source Health & Ingestion Monitors      - Human Review Queue & Audit Logs    |
+-----------------------------------------+-----------------------------------------+
                                          | REST API (FastAPI)
+-----------------------------------------v-----------------------------------------+
|                               API & Routing Layer                                  |
|  /overview   /discovery   /sources   /documents   /graph   /reasoning   /jobs     |
+-----------------------------------------+-----------------------------------------+
                                          |
        +---------------------------------+---------------------------------+
        |                                                                   |
+-------v-------------------------+               +-------------------------v-------+
|  Central Discovery & AI Agent   |               |     Persistent Task Queue       |
|  - Query Planner across 6 Layers|               |  - ThreadPool Worker Pool       |
|  - Category Selection Engine    |               |  - DB-backed State & Progress   |
|  - Universal Discovery Searcher |               |  - Quota-Safe Worker Execution  |
+-------+-------------------------+               +-------------------------+-------+
        |                                                                   |
        | Coordinates Adapters                                              |
+-------v-------------------------------------------------------------------v-------+
|                       Five Universal Source Subsystems                            |
| 1. Papers: OpenAlex, Crossref, arXiv, Semantic Scholar, Europe PMC                |
| 2. Patents: Google Patents Public, USPTO PatentsView, WIPO PATENTSCOPE            |
| 3. Datasheets: TI, ST, Infineon, NXP, Microchip, Component Catalog Index          |
| 4. Technical Reports: NASA NTRS, US DOE OSTI, NIST Technical Series               |
| 5. Scientific DBs: PubChem, NIST CODATA Constants, Materials Project Open Data    |
+-----------------------------------------+-----------------------------------------+
                                          | Downloads & Raw Content
+-----------------------------------------v-----------------------------------------+
|                     Document Acquisition & Processing Pipeline                    |
|  - HTTP streaming with 25MB ceiling       - SHA-256 Checksum Deduplication        |
|  - PDF (pypdf), HTML, XML, JSON, CSV, TXT - Prompt-Injection Sanitizer            |
+-----------------------------------------+-----------------------------------------+
                                          | Sanitized Chunks
+-----------------------------------------v-----------------------------------------+
|                  Gemini Engineering Knowledge Extraction Agent                    |
|  - Structured JSON Schemas across Six Engineering Knowledge Layers               |
|  - Strict anti-hallucination & verbatim evidence extraction                       |
|  - Request quota monitoring & graceful offline heuristic extraction fallback      |
+-----------------------------------------+-----------------------------------------+
                                          | Extracted Candidates
+-----------------------------------------v-----------------------------------------+
|                           Evidence Validation Engine                              |
|  - Verbatim passage ground-truth check    - Engineering unit validation           |
|  - Reversed hierarchy detection          - Contradiction & discrepancy detection  |
+-----------------------------------------+-----------------------------------------+
                                          | Validated Records
        +---------------------------------+---------------------------------+
        |                                                                   |
+-------v-------------------------+               +-------------------------v-------+
|   Relational Storage (SQLAlchemy|               |      Dual-Engine Graph Store     |
|   SQLite / PostgreSQL)          |               |  - Embedded NetworkX In-Memory  |
|  - Source registry              |               |  - Native Neo4j Community Driver|
|  - Documents & checksums        |               |  - 6-Layer Multi-Hop Traversal  |
|  - Review candidates & audit    |               |  - Path Finding & Subgraphs     |
+---------------------------------+               +-------------------------+-------+
                                                                            |
                                  +-----------------------------------------v-------+
                                  |            Engineering Reasoning Engine         |
                                  |  - Forward Impact Analysis (Upward)             |
                                  |  - Backward Constraint Analysis (Downward)      |
                                  |  - Knowledge Gap Detection & Search Feedback    |
                                  |  - Evidence-backed Innovation Opportunity Engine|
                                  +-------------------------------------------------+
```

---

## 2. Component Responsibilities

### 2.1 Core & Security (`app/core/`)
- `config.py`: Centralized Pydantic settings loading from `.env` or system environment. Manages directories, timeouts, ceilings, and secret masking.
- `security.py`: Neutralizes prompt-injection directives inside untrusted external text. Enforces strict path normalization to prevent directory traversal.
- `logging_config.py`: Structured Python logging that automatically masks API keys and confidential strings.

### 2.2 Storage & Models (`app/models/` & `app/database/`)
- `database.py`: SQLAlchemy ORM models tracking sources, documents, extracted entities, properties, controlled relationships, mathematical models, evidence records, review history, and innovation opportunities.
- `schemas.py`: Pydantic V2 typed data contracts defining the Six Engineering Layers, the 23 controlled predicates, 11 evidence categories, and validation statuses.
- `session.py`: Thread-safe database engine supporting local SQLite out-of-the-box and PostgreSQL via connection string.

### 2.3 Universal Sources (`app/sources/`)
- Implements 14 independent adapters across all five universal categories.
- Every adapter inherits from `BaseSourceAdapter`, enforcing polite rate limits, standard User-Agent headers, robots.txt compliance, and health check endpoints.

### 2.4 Document Processing (`app/document_processing/`)
- Streams external files safely, enforces a 25MB ceiling to avoid resource exhaustion, calculates SHA-256 hashes to prevent redundant downloads, and extracts clean text, tables, and equations.

### 2.5 Gemini Extraction & Heuristic Fallback (`app/extraction/`)
- `gemini_client.py`: Integrates `google-genai` SDK using `gemini-2.5-flash` with response schema enforcement.
- Incorporates `GeminiQuotaTracker` preventing unexpected billings or quota errors.
- Provides a comprehensive rule-based heuristic engineering extractor when offline or without an API key.

### 2.6 Evidence Validation (`app/validation/`)
- Verifies that extracted facts match verbatim document quotes.
- Enforces unit whitelisting and dimensional sanity.
- Identifies reversed relationships (e.g. higher-layer entities contained inside lower-layer entities).
- Detects property contradictions (>20% numerical variance across sources).

### 2.7 Knowledge Graph (`app/graph/`)
- `manager.py`: Operates an embedded NetworkX graph store in-memory and mirrors updates to Neo4j via Cypher when enabled.

### 2.8 Reasoning & Innovation (`app/reasoning/` & `app/innovation/`)
- `forward_impact.py`: Computes causal propagation paths from material or component changes up to product performance metrics.
- `backward_constraint.py`: Traces top-level product bottlenecks down to underlying material and physical constraints.
- `gap_detector.py`: Scans the graph for structural omissions and generates targeted search queries.
- `opportunity_engine.py`: Synthesizes candidate engineering interventions with advantages, trade-offs, and mathematical models.

