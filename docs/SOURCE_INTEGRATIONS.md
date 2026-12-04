# Universal Engineering Source Integrations & Capability Registry

**Registry:** `app/sources/registry.py` (`SourceRegistry`), Endpoint: `GET /api/v1/sources/capabilities`

## Five Universal Source Categories (15 Registered Adapters)

| Category | Adapter | Access Mode | Notes |
|---|---|---|---|
| **1. Research Papers** | `OpenAlex` | Public REST API | Open-access works & PDF links |
| | `Crossref` | Public REST API | DOI metadata & abstracts |
| | `arXiv` | Public Atom API | Preprint metadata & PDF links |
| | `Semantic Scholar` | Public Graph API | Paper search & OA PDF links (optional `SEMANTIC_SCHOLAR_API_KEY`) |
| | `Europe PMC` | Public REST API | Open-access full-text PMC PDFs |
| **2. Patents** | `USPTO PatentsView` | Public REST API | US patent metadata & abstracts |
| | `Google Patents Public` | Public XHR Query | Patent search & PDF links (claims treated as `patent_claim`, never proven fact) |
| | `WIPO PATENTSCOPE` | Metadata-Only Portal | Interactive JSF portal; automated scraping disabled (returns 0 results honestly) |
| **3. Datasheets** | `Manufacturer Datasheet Portal` | Metadata Index | AllDataSheet public catalog index; never fabricates unverified OEM PDF links |
| **4. Technical Reports** | `NASA NTRS` | Public REST API | NASA technical reports & PDFs |
| | `DOE OSTI Technical Reports` | Public REST API | DOE OSTI records & PURL full text |
| | `NIST Technical Publications` | Public Search | NIST publication links (no synthetic fallbacks on HTTP errors) |
| **5. Scientific & Material Data** | `PubChem` | Public PUG-REST API | Chemical formulas, weights, IUPAC, SMILES |
| | `NIST Fundamental Physical Constants` | Reference Cache | Authoritative CODATA constants |
| | `Materials Project Open Data` | Reference Cache + Optional API | Verified reference properties + live API when `MATERIALS_PROJECT_API_KEY` is set |

## Security & Compliance Policies
- All outbound download URLs pass `validate_public_http_url()` (blocking localhost/private/link-local IPs against SSRF).
- Per-adapter rate limits enforced via `_respect_rate_limit()`.
- No paywall circumvention, CAPTCHA solving, or credential spoofing.

