"""Standalone AI-independent CLI for Student 2 Evaluation & Reproducible Exports (WP7 / §17)."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database.session import SessionLocal
from app.reasoning.contracts import ReasoningBackwardRequest, ReasoningForwardRequest
from app.reasoning.fixtures import build_synthetic_conduction_snapshot
from app.reasoning.service import reasoning_service


def main() -> int:
    parser = argparse.ArgumentParser(description="ChainReaction Deterministic Reasoning Evaluation CLI (No LLM required)")
    parser.add_argument("--direction", choices=["forward", "backward"], required=True)
    parser.add_argument("--scenario", type=str, required=True, help="Path to scenario JSON file")
    parser.add_argument("--fixture", action="store_true", help="Run against isolated synthetic conduction fixture")
    parser.add_argument("--out", type=str, default="", help="Optional path to write JSON export")
    args = parser.parse_args()

    payload = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    snap = build_synthetic_conduction_snapshot() if args.fixture else None

    if args.direction == "forward":
        req = ReasoningForwardRequest(**payload)
        if snap is not None:
            res = reasoning_service.run_forward(req, snapshot=snap)
        else:
            with SessionLocal() as db:
                res = reasoning_service.run_forward(req, db=db)
    else:
        req = ReasoningBackwardRequest(**payload)
        if snap is not None:
            res = reasoning_service.run_backward(req, snapshot=snap)
        else:
            with SessionLocal() as db:
                res = reasoning_service.run_backward(req, db=db)

    exported = reasoning_service.to_evaluation_export(res)
    text = json.dumps(exported, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

