# Database Architecture & Schema Reference

## ChainReaction of Innovation Platform

---

## 1. Relational Database Architecture

The platform supports both **SQLite** (local-first zero-configuration default) and **PostgreSQL** (production deployment).

### Connection Configuration
- **SQLite:** `DATABASE_URL=sqlite:///./chainreaction.db`
- **PostgreSQL:** `DATABASE_URL=postgresql://user:password@localhost:5432/chainreaction_db`

---

## 2. Relational Entity Schemas

### `source_registry`
Tracks public source adapters, health status, and rate limits.
- `id` (UUID Primary Key)
- `name` (String, Unique)
- `category` (String: `category1_papers`, `category2_patents`, etc.)
- `base_url` (String)
- `rate_limit_rps` (Float)
- `status` (String: `ACTIVE`, `DEGRADED`, `OFFLINE`)

### `documents`
Stores downloaded documents, metadata, and extracted previews.
- `id` (UUID Primary Key)
- `title` (String)
- `authors` (Text)
- `doi` (String, Indexed)
- `source_category` (String)
- `source_name` (String)
- `file_path` (String)
- `checksum` (SHA-256 String for duplicate prevention)
- `open_access_status` (String)
- `download_status` (String: `DOWNLOADED`, `METADATA_ONLY`, `FAILED`)
- `extraction_status` (String: `EXTRACTED`, `PENDING`, `FAILED`)

### `extracted_entities`
Nodes categorized into the Six Engineering Layers.
- `id` (UUID Primary Key)
- `document_id` (Foreign Key -> `documents.id`)
- `layer` (String: `Layer 1: Product`, `Layer 2: Subsystem`, etc.)
- `name` (String, Indexed)
- `normalized_name` (String, Indexed)
- `category` (String)
- `description` (Text)
- `confidence` (Float)
- `review_status` (String: `PENDING`, `APPROVED`, `REJECTED`)

### `extracted_properties`
Engineering specifications and physical properties.
- `id` (UUID Primary Key)
- `entity_id` (Foreign Key -> `extracted_entities.id`)
- `property_name` (String)
- `value` (String)
- `unit` (String)
- `min_value` / `max_value` (Float)

### `extracted_relationships`
Controlled engineering connections across layers.
- `id` (UUID Primary Key)
- `source_entity_id` (Foreign Key -> `extracted_entities.id`)
- `target_entity_id` (Foreign Key -> `extracted_entities.id`)
- `predicate` (String: `contains`, `made_of`, `governed_by`, etc.)
- `explanation` (Text)
- `review_status` (String)

### `mathematical_models`
Governing equations and boundary condition records.
- `id` (UUID Primary Key)
- `model_name` (String)
- `equation` (Text, LaTeX / SymPy formatted)
- `variables_json` (JSON Text)
- `units_json` (JSON Text)
- `assumptions` (Text)
- `model_type` (String: `THEORETICAL`, `EMPIRICAL`, etc.)

### `evidence_records`
Ground-truth evidence citations linking claims to source documents.
- `id` (UUID Primary Key)
- `document_id` (Foreign Key -> `documents.id`)
- `source_title` (String)
- `supporting_passage` (Text)
- `evidence_category` (String: `experimental_measurement`, `patent_claim`, etc.)
- `validation_status` (String: `VERIFIED`, `NEEDS_REVIEW`, etc.)

---

## 3. Knowledge Graph Engine

- **Default Engine:** NetworkX Directed Multigraph stored in-memory with automatic SQLite sync.
- **Neo4j Integration:** When `NEO4J_ENABLED=true`, Cypher statements are dispatched to maintain identical nodes and relationships inside Neo4j Community Edition.

