# Autonomous Forger Agent Architecture

- **Master Orchestrator (`app/agents/master_orchestrator.py`):** Coordinates 4 research modes:
  - **Mode A (`NEW_TECHNOLOGY_DISCOVERY`):** `app/agents/technology_discovery.py` scouts emerging technologies in underrepresented domains and records `DiscoveredTechnologyModel` hypotheses.
  - **Mode B (`KNOWLEDGE_GAP_RESEARCH`):** `app/agents/gap_discovery.py` selects highest-priority eligible `KnowledgeGapModel` rows (respecting `cooldown_until`).
  - **Mode C (`CROSS_DOMAIN_RESEARCH`):** Couples two complementary engineering domains.
  - **Mode D (`USER_DIRECTED_RESEARCH`):** Executes user-queued objectives from `POST /api/v1/agents/objective`.
- **14 Universal Engineering Domains (`app/agents/domain_manager.py`):** Seeded into `engineering_domains` and updated each cycle from approved entities and documents.
- **Standalone Worker (`worker.py`):** Optional background process (`scripts/start_worker.ps1` / `scripts/stop_worker.ps1`) coordinated with the web server via `active_scheduler_lease` in `system_control_state`.
- **Human-in-the-Loop Gate:** `REQUIRE_HUMAN_APPROVAL=true` and `ALLOW_UNVERIFIED_GRAPH_WRITES=false` remain enforced; unapproved candidates never enter the approved knowledge graph.
