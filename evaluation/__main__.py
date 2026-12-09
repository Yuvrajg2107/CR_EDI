"""CLI entrypoint for ChainReaction Student 2 evaluation harness."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from evaluation.manifest import load_and_validate_manifest
from evaluation.reporting import generate_report
from evaluation.runner import SUPPORTED_METHODS, run_evaluation
from evaluation.scoring import score_run


def _parse_methods(raw_methods: List[str]) -> List[str]:
    methods: List[str] = []
    for item in raw_methods:
        for part in item.split(","):
            part = part.strip()
            if part and part not in methods:
                methods.append(part)
    return methods


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evaluation",
        description="ChainReaction of Innovation — Evaluation & Baseline Harness",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # validate
    p_val = sub.add_parser("validate", help="Validate evaluation manifest, snapshot, and scenarios")
    p_val.add_argument("--manifest", required=True, help="Path to evaluation manifest.json")

    # run
    p_run = sub.add_parser("run", help="Run evaluation methods without loading reference judgments")
    p_run.add_argument("--manifest", required=False, help="Path to evaluation manifest.json")
    p_run.add_argument(
        "--methods",
        nargs="+",
        required=True,
        help=f"Methods to run ({', '.join(SUPPORTED_METHODS)})",
    )
    p_run.add_argument("--out", required=True, help="Output directory for run artifacts")
    p_run.add_argument("--fixture", action="store_true", help="Run on synthetic conduction fixture")
    p_run.add_argument("--overwrite", action="store_true", help="Overwrite locked existing run directory")
    p_run.add_argument("--ranking-unit", choices=["entity", "parameter", "path"], default=None)
    p_run.add_argument("--corpus", default=None, help="Optional patent corpus JSONL path")
    p_run.add_argument("--mapping", default=None, help="Optional candidate mapping JSONL path")

    # score
    p_score = sub.add_parser("score", help="Score normalized predictions against locked judgments")
    p_score.add_argument("--run", required=True, help="Run directory containing predictions_normalized.jsonl")
    p_score.add_argument("--judgments", nargs="+", required=True, help="Path(s) to locked judgments JSONL/JSON")
    p_score.add_argument("--k", nargs="+", type=int, default=None, help="Optional K values override")

    # report
    p_rep = sub.add_parser("report", help="Generate Markdown evaluation report")
    p_rep.add_argument("--run", required=True, help="Run directory containing scored artifacts")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        bundle = load_and_validate_manifest(args.manifest)
        print(
            json.dumps(
                {
                    "status": "valid",
                    "snapshot_id": bundle.snapshot_id,
                    "scenario_count": len(bundle.scenarios),
                    "k_values": bundle.k_values,
                },
                indent=2,
            )
        )
        return 0

    if args.command == "run":
        methods = _parse_methods(args.methods)
        if not args.fixture and not args.manifest:
            parser.error("--manifest is required unless --fixture is set.")
        run_manifest = run_evaluation(
            manifest_path=args.manifest,
            methods=methods,
            out_dir=args.out,
            fixture=args.fixture,
            overwrite=args.overwrite,
            ranking_unit=args.ranking_unit,
            corpus_path=args.corpus,
            mapping_path=args.mapping,
        )
        print(json.dumps(run_manifest, indent=2))
        return 0

    if args.command == "score":
        summary = score_run(
            run_dir=args.run,
            judgments_path=args.judgments,
            k_values=args.k,
        )
        print(json.dumps(summary, indent=2))
        return 0

    if args.command == "report":
        report_path = generate_report(args.run)
        print(json.dumps({"report_path": str(report_path)}, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
