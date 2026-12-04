# System Architecture — ChainReaction of Innovation Platform

**Official Title:** ChainReaction of Innovation: Multi-Layer Engineering Knowledge Representation and Reasoning for Technology Impact Propagation

## 1. High-Level Architecture

The platform is a local-first Python FastAPI + SQLite + NetworkX engineering intelligence application (`127.0.0.1:8000`) with a 14-tab single-page HTML/Tailwind/Vis.js dashboard (`app/web/index.html`).

```text
+-----------------------------------------------------------------------+
|  Frontend Dashboard (app/web/index.html) - 14 Tabs                    |
|  Overview | Conversational AI | Agent Control | API & Quotas | Gaps   |
|  Discovery | 5 Sources | Documents | 6-Layer Graph | Reasoning        |
|  Reports | Review Queue | Drive & Storage | Jobs                      |
+-----------------------------------+-----------------------------------+
                                    | REST API (/api/v1/*)
+-----------------------------------v-----------------------------------+
|  FastAPI Backend (app/main.py, app/api/routes.py)                     |
|                                                                       |
|  +------------------------+      +---------------------------------+  |
|  | Conversational Agent   |      | Autonomous Multi-Agent System   |  |
|  | (Gemini API + Tools)   |      | (Forger/OpenClaw-inspired)      |  |
|  +-----------+------------+      +----------------+----------------+  |
|              |                                    |                   |
|              +----------------+-------------------+                   |
|                               v                                       |
|  +-----------------------------------------------------------------+  |
|  | Central AI Provider Gateway (app/ai/gateway.py)                 |  |
|  |  - GeminiAdapter (google-genai)   - GroqAdapter (groq SDK)      |  |
|  |  - PersistentQuotaManager (RPM/RPD/TPM/TPD, Circuit Breakers)   |  |
|  +-----------------------------------------------------------------+  |
|                                                                       |
|  +------------------+  +-------------------+  +--------------------+  |
|  | 5 Source         |  | Document Pipeline |  | Reasoning &        |  |
|  | Categories       |  | (SSRF, SHA-256,   |  | Innovation Engines |  |
|  | (15 Adapters)    |  |  PDF/HTML/JSON)   |  | (Forward/Backward/ |  |
|  +------------------+  +-------------------+  |  SymPy Math/Gaps)  |  |
|                                               +--------------------+  |
|  +-----------------------------------------------------------------+  |
|  | SQLite WAL Database (chainreaction.db) + Approved NetworkX Graph|  |
|  | + Google Drive Sync-Folder Archive & Consistent SQLite Backups  |  |
|  +-----------------------------------------------------------------+  |
+-----------------------------------------------------------------------+
```

## 2. Core Architectural Guarantees

- **Zero-Cost, Fail-Closed AI Governance:** `LIVE_AI_ENABLED=false`, `FREE_TIER_CONFIRMED=false`, `ALLOW_PAID_FALLBACK=false` by default. No live AI call occurs unless credentials, free-tier confirmation, and quota limits are configured.
- **No Local LLM / No Paid Fallback:** Strictly uses Google Gemini (conversational) and Groq (background autonomous agents) through `CentralAIGateway`.
- **Approved-Only Knowledge Graph:** Unverified candidates (`PENDING` / `NEEDS_REVIEW`) stay in SQLite staging until human approval promotes them to `APPROVED` and synchronizes them to `KnowledgeGraphManager`.
- **Local-First Storage & Safe Archiving:** Live `chainreaction.db` stays outside synchronized folders; verified snapshots are backed up locally and optionally staged into Google Drive for Desktop.

