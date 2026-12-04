# User Guide: Operating ChainReaction of Innovation

## Complete Platform Walkthrough & Feature Reference

---

## 1. Getting Started

### Launching the Application
Execute in PowerShell:
```powershell
python run.py
```
Open your browser to:
[http://127.0.0.1:8000](http://127.0.0.1:8000)

The web dashboard is organized into 9 primary functional modules:

---

## 2. Dashboard Modules Walkthrough

### Module 1: Overview
Displays high-level operational metrics:
- Total active source adapters (14) across 5 free categories.
- Count of archived documents, extracted entities, and knowledge graph nodes.
- Baseline 6-layer architecture summary.
- Real-time Gemini API quota status badge.

### Module 2: Universal Discovery
Allows you to run natural-language engineering queries:
1. Enter your technical topic (e.g., *"Gallium Nitride power MOSFET thermal conductivity in LED television"*).
2. Configure result depth (1&ndash;25 results per source).
3. Select target categories (Research Papers, Patents, Datasheets, Technical Reports, Scientific Data).
4. Click **Start Autonomous Discovery**.
5. The persistent background worker queries adapters, downloads documents, sanitizes text, extracts 6-layer knowledge, and validates evidence.

### Module 3: 5 Universal Sources
Inspect the 14 registered source adapters:
- View base endpoints, rate limit delays, and free licensing tiers.
- Click **Check Health** on any source card to run a live reachability test against the remote public service.

### Module 4: Documents Repository
Browse all ingested research papers, patents, and technical datasheets:
- View titles, source names, publication dates, and open access badges.
- Access direct links to official public repositories and full-text PDFs.

### Module 5: 6-Layer Knowledge Graph Explorer
Interactive visual exploration of the engineering graph:
- Color-coded node pills for all 6 layers (Blue: Product, Cyan: Subsystem, Green: Component, Amber: Material, Purple: Principle, Pink: Mathematical Model).
- Zoom, pan, and drag nodes.
- Search to center on any specific engineering entity.

### Module 6: Impact & Constraints Reasoning
1. **Forward Impact Analysis:**
   - Input a low-level starting entity (e.g. *Gallium Nitride*) and proposed intervention (e.g. *Replace Silicon with GaN*).
   - Click **Analyze Impact Propagation** to trace upward paths, affected subsystems, and product performance metrics supported by governing equations.
2. **Backward Constraint Analysis:**
   - Input a product name (e.g. *LED Television*) and observed bottleneck (e.g. *Thermal dissipation bottleneck*).
   - Click **Trace Constraint Root Causes** to trace root causes downward through components, materials, and physical laws.

### Module 7: Innovation Opportunities
Generates structured candidate innovation dossiers:
- Identifies engineering problems, affected subsystems, and candidate interventions.
- Compares advantages against risks and manufacturing trade-offs.
- Lists supporting governing equations and confidence percentages.

### Module 8: Human Expert Review Queue
Ensures human-in-the-loop data quality:
- Review candidate entities and relationships extracted by AI.
- Inspect confidence scores and technical descriptions.
- Click **Approve** to commit the record into the permanent Knowledge Graph, or **Reject** to discard it.

### Module 9: Jobs & Monitoring
- Track active and historical background discovery jobs with live progress bars.
- Monitor item completion rates and error logs.
- Cancel running jobs with a single click.

