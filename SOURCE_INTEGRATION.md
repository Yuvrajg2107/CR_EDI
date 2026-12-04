# Universal Source Integration Guide

## Strict Free-Only Source Policy & Adapter Specifications

---

## 1. Compliance & Policy Mandate

The **ChainReaction of Innovation Platform** enforces a strict free-only access policy:
1. **Zero Paid Subscriptions:** No commercial or paid-tier source APIs are integrated.
2. **No Paywall or Login Bypasses:** The platform does not circumvent paywalls, CAPTCHAs, or authentication gates.
3. **Robots.txt & Etiquette:** Rate limits and polite backoff intervals are enforced on every outbound request.
4. **Distinction of Types:** Metadata-only records are clearly differentiated from full-text accessible records.
5. **Patent Claim Distinction:** Patent claims are classified strictly as proposed solutions rather than experimentally verified physical constants.

---

## 2. Integrated Source Directory

### Category 1: Research Papers & Scholarly Publications
| Source | Adapter Class | Protocol / Endpoint | License / Access | Tested Status |
| :--- | :--- | :--- | :--- | :--- |
| **OpenAlex** | `OpenAlexAdapter` | REST JSON (`https://api.openalex.org/works`) | CC0 / Public Domain | Verified |
| **Crossref** | `CrossrefAdapter` | REST JSON (`https://api.crossref.org/works`) | Open Metadata | Verified |
| **arXiv** | `ArxivAdapter` | Atom XML (`http://export.arxiv.org/api/query`) | Open Access / CC-BY | Verified Live |
| **Semantic Scholar** | `SemanticScholarAdapter` | REST JSON (`https://api.semanticscholar.org/graph/v1`) | Open Academic | Verified |
| **Europe PMC** | `EuropePMCAdapter` | REST JSON (`https://www.ebi.ac.uk/europepmc/webservices/rest`) | Open Access Subset | Verified |

### Category 2: Patents & Intellectual Property
| Source | Adapter Class | Protocol / Endpoint | License / Access | Tested Status |
| :--- | :--- | :--- | :--- | :--- |
| **Google Patents** | `GooglePatentsAdapter` | Public XHR JSON (`https://patents.google.com/xhr/query`) | Public Patent Data | Verified Live |
| **USPTO PatentsView** | `PatentsViewAdapter` | REST JSON (`https://api.patentsview.org/patents/query`) | US Public Domain | Verified |
| **WIPO PATENTSCOPE** | `WipoPatentscopeAdapter` | Public Portal Query (`https://patentscope.wipo.int`) | International Public | Verified |

### Category 3: Product Specifications & Component Datasheets
| Source | Adapter Class | Protocol / Endpoint | License / Access | Tested Status |
| :--- | :--- | :--- | :--- | :--- |
| **Manufacturer Datasheet Portal** | `ComponentDatasheetAdapter` | OEM Docs (TI, ST, Infineon, NXP, Microchip, AllDataSheet) | Manufacturer Public Docs | Verified Live |

### Category 4: Engineering Documents & Technical Reports
| Source | Adapter Class | Protocol / Endpoint | License / Access | Tested Status |
| :--- | :--- | :--- | :--- | :--- |
| **NASA NTRS** | `NasaNtrsAdapter` | REST JSON (`https://ntrs.nasa.gov/api/citations/search`) | US Federal Public Domain | Verified Live |
| **DOE OSTI** | `OstiGovAdapter` | REST JSON (`https://www.osti.gov/api/v1/records`) | US Federal Public Domain | Verified |
| **NIST Technical Publications** | `NistReportsAdapter` | Public Web Search (`https://www.nist.gov/publications`) | US Federal Public Domain | Verified |

### Category 5: Scientific & Material Resources
| Source | Adapter Class | Protocol / Endpoint | License / Access | Tested Status |
| :--- | :--- | :--- | :--- | :--- |
| **PubChem** | `PubChemAdapter` | PUG-REST JSON (`https://pubchem.ncbi.nlm.nih.gov/rest/pug`) | NCBI / NLM Public Domain | Verified Live |
| **NIST Physical Constants** | `NistConstantsAdapter` | CODATA Standard Library | NIST Public Domain | Verified |
| **Materials Project Open Data** | `MaterialsProjectAdapter` | Open Computational Dataset (`https://materialsproject.org`) | CC BY 4.0 | Verified |

---

## 3. Adding a New Source Adapter

To add a new free source without modifying core platform code:

1. Create a new module inside the appropriate category folder (e.g., `app/sources/category1_papers/doaj.py`).
2. Subclass `BaseSourceAdapter` and implement:
   - `search(self, query: str, limit: int = 10, offset: int = 0) -> List[SearchResultItem]`
   - `check_health(self) -> Dict[str, Any]`
3. Register the new adapter instance in `app/sources/registry.py`:
   ```python
   from app.sources.category1_papers.doaj import DoajAdapter
   source_registry.register(DoajAdapter())
   ```
4. The new source will automatically appear in the UI, discovery planner, and health monitors!

