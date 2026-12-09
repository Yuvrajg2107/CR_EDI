"""Markdown evaluation report generator."""

from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Union


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def generate_report(run_dir: Union[str, Path]) -> Path:
    """Generate report.md inside run_dir from scored evaluation artifacts."""
    r_dir = Path(run_dir)
    manifest_file = r_dir / "run_manifest.json"
    agg_file = r_dir / "aggregate_metrics.csv"
    norm_file = r_dir / "predictions_normalized.jsonl"
    path_file = r_dir / "path_assessments.jsonl"
    num_file = r_dir / "numeric_assessments.jsonl"
    fail_file = r_dir / "failure_cases.jsonl"

    run_manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}

    agg_rows: List[Dict[str, str]] = []
    if agg_file.exists():
        with agg_file.open("r", encoding="utf-8", newline="") as f:
            agg_rows = list(csv.DictReader(f))

    norm_rows = _read_jsonl(norm_file)
    path_rows = _read_jsonl(path_file)
    num_rows = _read_jsonl(num_file)
    fail_rows = _read_jsonl(fail_file)

    lines: List[str] = []
    lines.append("# ChainReaction Evaluation Report")
    lines.append("")
    lines.append("## Run Metadata")
    lines.append("")
    lines.append(f"- **Run ID**: `{run_manifest.get('run_id', 'unknown')}`")
    lines.append(f"- **Snapshot ID**: `{run_manifest.get('snapshot_id', 'unknown')}`")
    lines.append(f"- **Timestamp (UTC)**: `{run_manifest.get('timestamp_utc', 'unknown')}`")
    lines.append(f"- **Fixture Mode**: `{run_manifest.get('fixture_only', False)}`")
    lines.append(f"- **Methods**: `{', '.join(run_manifest.get('methods', []))}`")
    lines.append(f"- **Scenarios**: `{run_manifest.get('scenario_count', 0)}`")
    lines.append(f"- **Label-Leakage Isolated**: `{run_manifest.get('label_leakage_isolated', True)}`")
    lines.append("")

    lines.append("## Stratified Retrieval Results (Method x Direction x K)")
    lines.append("")
    if agg_rows:
        lines.append(
            "| Method | Direction | K | N | P@K | R@K | F1@K | Hit@K | MRR | nDCG@K | MAP@K | Error Rate | Mean ms |"
        )
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in agg_rows:
            lines.append(
                f"| {r['method_id']} | {r['direction']} | {r['k']} | {r['scenario_count']} "
                f"| {r['mean_precision_at_k']} | {r['mean_recall_at_k']} | {r['mean_f1_at_k']} "
                f"| {r['mean_hit_at_k']} | {r['mean_mrr']} | {r['mean_ndcg_at_k']} "
                f"| {r['mean_map_at_k']} | {r['error_rate']} | {r['mean_runtime_ms']} |"
            )
    else:
        lines.append("_No aggregate metrics found. Run `python -m evaluation score` first._")
    lines.append("")

    lines.append("## Coverage & Applicability Summary")
    lines.append("")
    if norm_rows:
        by_method: Dict[str, List[Dict[str, Any]]] = {}
        for row in norm_rows:
            by_method.setdefault(str(row.get("method_id")), []).append(row)

        lines.append("| Method | Predictions | Non-Empty Ranked | Mean Candidates | Path Metrics Applicable |")
        lines.append("|---|---:|---:|---:|---|")
        for mid, rows in sorted(by_method.items()):
            non_empty = sum(1 for r in rows if r.get("ranked_candidates"))
            mean_cands = round(
                sum(len(r.get("ranked_candidates") or []) for r in rows) / float(len(rows)), 2
            )
            path_app = all(bool(r.get("path_metrics_applicable", True)) for r in rows)
            lines.append(f"| {mid} | {len(rows)} | {non_empty} | {mean_cands} | {path_app} |")
    else:
        lines.append("_No normalized predictions found._")
    lines.append("")

    if path_rows:
        assessed_paths = [p for p in path_rows if p.get("status") == "assessed"]
        na_paths = [p for p in path_rows if p.get("status") == "not_applicable"]
        lines.append(
            f"- **Path Assessments**: {len(assessed_paths)} assessed, {len(na_paths)} not_applicable."
        )
    if num_rows:
        assessed_num = [n for n in num_rows if n.get("status") == "assessed"]
        tol_ok = sum(1 for n in assessed_num if n.get("within_tolerance"))
        lines.append(
            f"- **Quantitative Assessments**: {len(assessed_num)} assessed ({tol_ok} within tolerance)."
        )
    lines.append("")

    lines.append("## Failure Taxonomy Summary")
    lines.append("")
    if fail_rows:
        cat_counts: Counter[Tuple[str, str]] = Counter()
        for frow in fail_rows:
            mid = str(frow.get("method_id"))
            for cat in frow.get("failure_categories") or []:
                cat_counts[(mid, str(cat))] += 1
        lines.append("| Method | Failure Category | Count |")
        lines.append("|---|---|---:|")
        for (mid, cat), cnt in sorted(cat_counts.items()):
            lines.append(f"| {mid} | {cat} | {cnt} |")
    else:
        lines.append("No failure cases recorded.")
    lines.append("")

    lines.append("## Reproduction Commands")
    lines.append("")
    m_path = run_manifest.get("manifest_path") or "datasets/evaluation/manifest.json"
    methods_str = " ".join(run_manifest.get("methods") or ["chainreaction"])
    fixture_flag = " --fixture" if run_manifest.get("fixture_only") else ""
    lines.append("```bash")
    if not run_manifest.get("fixture_only"):
        lines.append(f"python -m evaluation validate --manifest {m_path}")
    lines.append(
        f"python -m evaluation run --manifest {m_path} --methods {methods_str} --out {r_dir}{fixture_flag}"
    )
    lines.append(f"python -m evaluation score --run {r_dir} --judgments <judgments.jsonl>")
    lines.append(f"python -m evaluation report --run {r_dir}")
    lines.append("```")
    lines.append("")

    report_path = r_dir / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
