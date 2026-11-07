# ChainReaction of Innovation

## Universal AI-Powered Engineering Knowledge Discovery, Knowledge Graph and Innovation Intelligence Platform

> **Multi-Layer Engineering Knowledge Representation and Reasoning for Technology Impact Propagation**

---

## 1. Executive Overview

**ChainReaction of Innovation** is an enterprise-grade engineering intelligence platform that discovers, extracts, models, and reasons over engineering knowledge from the widest practical range of free, publicly accessible, and legally usable internet resources.

Unlike standard document search or static literature indexes, ChainReaction converts unstructured engineering documentation (research publications, patent disclosures, manufacturer datasheets, government technical reports, and scientific datasets) into an interconnected, evidence-grounded **Six-Layer Engineering Knowledge Graph**.

It empowers engineering teams, researchers, and technical architects to answer critical questions:
- *How is a technical product constructed from subsystem to material levels?*
- *What physical and chemical principles govern its operation?*
- *What mathematical equations and boundary models describe its behavior?*
- *How does substituting a component or material property propagate to subsystem and product performance (Forward Impact Analysis)?*
- *What lower-layer constraints and material limits cause product-level bottlenecks (Backward Constraint Analysis)?*
- *Where do knowledge gaps exist, and what evidence-backed innovation opportunities can be discovered?*

---

## 2. The Six Engineering Knowledge Layers

Every entity, property, equation, and relationship is strictly categorized across six hierarchical layers:

1. **Layer 1: Product** &mdash; Integrated systems (e.g., LED Television, Electric Vehicle, Solar Photovoltaic System).
2. **Layer 2: Subsystem** &mdash; Functional sub-assemblies (e.g., Power Management Subsystem, Display Subsystem, Thermal Management).
3. **Layer 3: Component** &mdash; Discrete parts (e.g., Power MOSFET, InGaN LED Chip, Microcontroller, Heat Sink).
4. **Layer 4: Material** &mdash; Chemical/atomic compositions (e.g., Gallium Nitride, Silicon, Aluminium 6063, LiFePO4).
5. **Layer 5: Physical/Chemical Principle** &mdash; Governing natural laws (e.g., Electroluminescence, Joule Heating, Fourier Heat Conduction).
6. **Layer 6: Mathematical Model** &mdash; Equations, validity ranges, parameters, and boundary conditions (e.g., Shockley Equation, Fourier Law).

---

## 3. Five Universal Source Categories & Adapters

The platform enforces a **Strict Free-Only Source Policy** without paid API subscriptions:

| Category | Primary Sources Integrated | Access Method |
| :--- | :--- | :--- |
| **Category 1: Research Papers** | OpenAlex, Crossref, arXiv, Semantic Scholar, Europe PMC | Free Public REST APIs & XML Feeds |
| **Category 2: Patents & IP** | Google Patents Public, USPTO PatentsView, WIPO PATENTSCOPE | Public JSON XHR & Open Data Endpoints |
| **Category 3: Product Datasheets** | Manufacturer Datasheet Portal (TI, ST, Infineon, NXP, Microchip, AllDataSheet) | Manufacturer OEM Document Endpoints & Catalogs |
| **Category 4: Technical Reports** | NASA NTRS, US DOE OSTI, NIST Technical Publications | Official Federal JSON REST APIs & Public Repositories |
| **Category 5: Scientific Resources** | PubChem, NIST Fundamental Physical Constants, Materials Project | Public REST Endpoints & Open Material Databases |

---

## 4. Key Architectural Capabilities

- **Universal Query Planner & Discovery Coordinator:** Translates engineering questions into multi-angle search queries across all 6 layers.
- **Document Processing Pipeline:** Ingests PDF, HTML, XML, JSON, CSV, and TXT with SHA-256 deduplication and text sanitization.
- **Gemini Knowledge Extraction Agent:** Utilizes Google Gemini (`gemini-2.5-flash` or configurable model) with structured JSON schemas, anti-hallucination instructions, prompt injection defenses, quota tracking, and an automatic offline heuristic fallback.
- **Evidence Validation Engine:** Checks verbatim ground-truth passages, validates engineering units, catches reversed relationships, and identifies conflicting data across sources.
- **Dual-Engine Knowledge Graph:** Embedded NetworkX engine out-of-the-box, with seamless native Neo4j Community Edition integration.
- **Engineering Reasoning Engine:**
  - *Forward Impact Analysis:* Low-level material/parameter change &rarr; propagation &rarr; product performance.
  - *Backward Constraint Analysis:* Product limitation &rarr; subsystem bottleneck &rarr; component constraint &rarr; material limit &rarr; governing law.
  - *Knowledge Gap Detection Loop:* Flags missing layers and triggers targeted search queries.
- **Innovation Opportunity Engine:** Identifies high-value engineering interventions, trade-offs, advantages, and mathematical models.
- **Persistent Background Task Queue:** SQLite/PostgreSQL-backed asynchronous worker thread pool with cancellation and live progress tracking.
- **Interactive Web Dashboard:** Modern, responsive dark-mode UI with Vis.js 6-layer knowledge graph canvas.

---

## 5. Quick Installation & Startup (Windows 11)

### Prerequisites
- Python 3.10+ (tested on Python 3.14.5)
- Git

### 1. Clone or Open Project
```powershell
cd D:\ChainReaction_Innovation_Platform
```

### 2. Configure Environment
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
*(Optional: Add your `GEMINI_API_KEY` in `.env`. If omitted, the platform runs in full heuristic offline extraction mode!)*

### 3. Install Dependencies
```powershell
python -m pip install -r requirements.txt
```

### 4. Run Automated Setup & Launch
```powershell
.\setup_windows.ps1
```
Or start manually:
```powershell
python run.py
```

### 5. Access Dashboard
Open your browser to:
[http://127.0.0.1:8000](http://127.0.0.1:8000)

API Documentation is interactively available at:
[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

## 6. Running Tests

Execute the automated test suite:
```powershell
python -m pytest tests -v
```
All 36 unit, integration, and live network tests will execute and verify the platform.
