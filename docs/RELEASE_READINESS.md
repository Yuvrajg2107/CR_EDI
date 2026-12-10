# ChainReaction release readiness

Assessment date: 2026-12-09. The baseline was the clean `feat/supabase-migration` branch at `f9d4adf` in `Documents/CR_EDI`. Release work uses the restored `Documents/ChainReaction_Innovation_Platform` workspace. The original `ChainReaction_of_Innovation (1).pdf` and `edi ff180(2).pdf` were unavailable in the checkout, Downloads, Documents, Desktop, and available secondary drive. This assessment uses the seven FF180 objectives stated in the supplied project directive.

## FF180 traceability

| Objective | Implementation and verification | Remaining evidence |
| --- | --- | --- |
| O1. Multi-layer representation | `app/models/database.py` and `docs/ENGINEERING_KNOWLEDGE_SCHEMA.md` define the six engineering layers, their relationship and evidence records, and mathematical models. The benchmark snapshot includes entities across all six layers. | Expert review of the representation against the original project documents. |
| O2. Within- and cross-layer graph | `app/graph/manager.py`, `app/reasoning/repository_adapter.py`, and `app/innovation/analysis.py` support retrieval and traversal. The evaluation snapshot has 24 entities and 27 directed relationships. | Evidence coverage varies by domain. A domain-neutral input can produce a knowledge gap when the approved graph lacks a matching entity. |
| O3. Forward impact | `app/reasoning/forward_impact.py` and the innovation analysis endpoint traverse downstream dependencies. `tests/test_reasoning_acceptance_t01_t32.py` exercises propagation and guardrails. The benchmark measured seven forward scenarios. | The historical case covers one assessable reference path. Broader supported chains require additional reviewed evidence. |
| O4. Backward bottlenecks | `app/reasoning/backward_constraint.py` and the innovation analysis endpoint traverse upstream dependencies. The reasoning suite covers constraint solving, infeasibility, and abstention. | Backward retrieval comparisons have no usable relevant-entity reference lists for the five benchmark scenarios. |
| O5. Quantitative dependencies | `app/reasoning/applicability.py`, `solver.py`, `sensitivity.py`, and `units.py` implement applicability checks, deterministic calculations, sensitivity, and unit validation. The benchmark checked three values within tolerance. | Live coverage depends on approved model bindings, supporting evidence, operating bounds, and user inputs. |
| O6. Evidence and validation | `app/validation/evidence_validator.py`, the SQL models, and review routes store states, confidence, provenance, and decisions. Storage lifecycle tests cover evidence and source-release gates. | A reviewer must adjudicate candidate evidence and verify the scientific content of existing approval records. |
| O7. Scenario and historical evaluation | `datasets/evaluation/manifest.json` fixes the graph, scenarios, and split. The benchmark compared four methods across Blue LED, conduction, and resistive-loss scenarios. | External expert review and user evaluation are outstanding. The benchmark alone provides no basis for a superiority claim. |

## Reproduced evaluation

Run `run-20261209T073338Z-3b5ecef2` validated snapshot `snap-db12d4609af5b8b6` and generated 48 predictions from 12 scenarios. Prediction generation used the frozen graph and scenario inputs. The scoring step joined the locked dev and test judgments. The evidence pack records student verification pending expert review in `datasets/evaluation/reviews.jsonl`.

| Forward retrieval, seven scenarios | Precision@1 | Recall@1 | Precision@3 | Recall@3 | Precision@5 | Recall@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ChainReaction | 0.142857 | 0.028571 | 0.095238 | 0.057143 | 0.114286 | 0.114286 |
| Technical-document/patent-abstract similarity | 0 | 0 | 0.095238 | 0.057143 | 0.085714 | 0.085714 |
| Network search | 0 | 0 | 0.047619 | 0.028571 | 0.085714 | 0.085714 |
| Link prediction | 0.142857 | 0.028571 | 0.095238 | 0.057143 | 0.085714 | 0.085714 |

- Historical path assessment covered `LED-F01`. ChainReaction and network search each matched the exact node path and recorded a valid-path rate of 1.0 and an edge F1 of 0.0. There were two scored method/scenario pairs and 46 marked inapplicable.
- ChainReaction produced ranked outputs for 11 of 12 scenarios. Two outputs were classified unresolved, and network search hit its traversal budget on three scenarios. Three numeric cases were assessed and all were within tolerance.
- The patent baseline uses abstract summaries. Backward retrieval P@K and R@K display zero because the backward reference scenarios principally evaluate constraints and abstention and lack suitable relevant-entity lists. The dataset's size and three case families bound interpretation.
- Mean ChainReaction inference time in this evaluation was 8.066 ms forward and 34.862 ms backward. These are local frozen-snapshot measurements. They exclude live discovery, local model inference, browser latency, and network or database time in deployment.

```powershell
python -m evaluation validate --manifest datasets/evaluation/manifest.json
python -m evaluation run --manifest datasets/evaluation/manifest.json --methods chainreaction patent_similarity network_search link_prediction --out runs/release-check
python -m evaluation score --run runs/release-check --judgments datasets/evaluation/references_dev.jsonl datasets/evaluation/references_test.jsonl
python -m evaluation report --run runs/release-check
```

## Regression checks

- The restored workspace passed all 116 offline baseline tests with `python -m pytest -q -p no:cacheprovider --ignore=tests/test_live_sources_integration.py`. The original checkout was read-only in this session, which blocked five storage tests there. The writable copy eliminated those five failures.
- The updated application passed all 120 offline tests, including evidence-backed analysis, private-team access, and source release.
- All five live source checks passed after the manufacturer datasheet adapter switched to verifying official PDF responses for exact part numbers. The focused LM317 check passed again with the final adapter.

## Release changes

- The default workflow accepts an engineering description, shows relevant approved entities and evidence-backed paths, and identifies knowledge gaps. Targeted research is a deliberate user action. Reviewers approve claims against verified passages, and users can rerun and export their analysis.
- Development diagnostics checks the database, Ollama and its configured models, private source storage, graph evidence coverage, and stalled research jobs. Headless Edge verified the main workflows and mobile navigation with controlled responses. The production API hides development diagnostics and requires named access. Members can see their own research jobs. Operator decisions record the signed-in account.
- Temporary object cleanup requires persisted passages for each claim, an explicit source review release, and verified remote removal. Offline processing leaves no remote upload or deletion record. Source and backup data are excluded from application container builds.

## Supabase and local runtime checks

- The existing healthy Supabase project `dlifauqfnpyxowjvtlry` had 161 documents, 494 entities (24 approved), 257 relationships (27 labeled approved), 137 properties (zero approved), 78 models (five labeled approved), and 447 evidence records (seven human approved). The reviewed evidence had no linked source passages on the approved relationships or models. The live model check found zero evaluable models.
- Reconciliation found zero missing IDs or changed review states across 21 populated source tables. `SUPABASE_MIGRATION_VERIFICATION_REPORT.md` records historical cutover counts. The temporary source bucket was private and empty after inspection. Database access-control warnings addressed during release verification were checked through Supabase.
- Read-only HTTP checks confirmed database, storage, Ollama, and knowledge-gap/model status. Both local Ollama models generated responses. The dashboard also started successfully from the updated original Git checkout using its local configuration. Its diagnostics flagged evidence coverage and stalled jobs. The job inventory contained 25 jobs waiting for configuration, two failed and ten completed. This inventory includes migrated jobs.

## Outstanding acceptance

- Scientific and academic sign-off requires independent expert evaluation and the original FF180 source documents. `docs/expert_review_summary.md` contains a blinded scoring rubric. User acceptance also requires participants and recorded walkthrough results.
- Shared-operation acceptance on a second authorized laptop requires a real dual-worker session against the same Supabase project. That session should verify duplicate claim behavior, lease recovery, research progression, and source lifecycle under the actual deployment configuration.
- Obtain a successful live run of targeted collection, Ollama extraction, durable PostgreSQL candidate persistence, operator review, and verified temporary object cleanup on the intended deployment. Offline lifecycle tests establish the expected transitions and safety gates.
- The source branch tracks 79 files under `storage/documents/`, 52 under `storage/cache/`, and nine under `backups/`, including five SQLite snapshots. Publishing the source tree or its history requires rights and privacy clearance for those materials, or an independently verified clean source export. Container build exclusions alone apply to the deployment image.
- Public hosting and HTTPS cutover remain unverified. The application was prepared for a named private team, with approval privileges reserved for operators.
