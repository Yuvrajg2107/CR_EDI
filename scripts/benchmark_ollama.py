"""Phase 4.3: Representative Engineering Benchmark for Self-Hosted Ollama Models (Qwen3:4b vs Qwen2.5:1.5b)."""

import argparse
import json
import time
from typing import Any, Dict, List

from app.ai.schemas import AIRequest, AITaskType
from app.providers.ollama_client import OllamaProviderAdapter


BENCHMARK_TASKS: List[Dict[str, Any]] = [
    {"name": "entity_extraction", "structured": True, "prompt": "Extract Product, Component, Material JSON from: Gallium Nitride HEMT power switch in a solar microinverter."},
    {"name": "relationship_extraction", "structured": True, "prompt": "Extract directed relationship JSON: Power MOSFET Switch is made_of Gallium Nitride."},
    {"name": "material_property", "structured": True, "prompt": "Extract property JSON: Gallium Nitride thermal conductivity 130 W/(m*K) at 300 K."},
    {"name": "equation_preservation", "structured": True, "prompt": "Extract equation JSON: Fourier heat conduction q = -k * dT/dx with units."},
    {"name": "query_generation", "structured": True, "prompt": "Generate 3 engineering search queries for solid-state Li-ion electrolyte thermal stability."},
    {"name": "evidence_matching", "structured": False, "prompt": "Verify whether passage 'GaN bandgap is 3.4 eV' supports claim 'GaN bandgap = 3.4 eV'. Reply YES or NO."},
    {"name": "engineering_classification", "structured": False, "prompt": "Classify 'Extruded Aluminium Heat Sink' into one of the 6 layers (Product/Subsystem/Component/Material/Principle/Model)."},
    {"name": "outcome_evaluation", "structured": False, "prompt": "Evaluate research outcome: 3 documents collected, 0 approved entities yet. Recommend next step."},
]


def run_benchmark(models: List[str], mock: bool = False) -> Dict[str, Any]:
    adapter = OllamaProviderAdapter()
    results: Dict[str, Any] = {"mock": mock, "models": {}}
    for model in models:
        task_results = []
        json_ok = 0
        total_ms = 0
        for t in BENCHMARK_TASKS:
            if mock:
                dur_ms = 5
                ok = True
                raw = '{"entities": ["GaN"]}' if t["structured"] else "OK"
                parsed = {"entities": ["GaN"]} if t["structured"] else None
            else:
                req = AIRequest(
                    provider="ollama",
                    workload="FORGER",
                    model=model,
                    agent_role="benchmark",
                    task_type=AITaskType.EXTRACTION,
                    prompt=t["prompt"],
                    max_output_tokens=512,
                )
                t0 = time.perf_counter()
                resp = adapter.invoke(req, structured=t["structured"])
                dur_ms = int((time.perf_counter() - t0) * 1000)
                ok = resp.status == "OK"
                raw = resp.text or ""
                parsed = resp.parsed_json
            if t["structured"] and ok and parsed is not None:
                json_ok += 1
            total_ms += dur_ms
            task_results.append({"task": t["name"], "ok": ok, "duration_ms": dur_ms, "preview": raw[:80]})
        structured_total = sum(1 for t in BENCHMARK_TASKS if t["structured"])
        results["models"][model] = {
            "tasks_total": len(BENCHMARK_TASKS),
            "structured_json_success_rate": round(json_ok / max(structured_total, 1), 2),
            "avg_latency_ms": round(total_ms / len(BENCHMARK_TASKS), 1),
            "tasks": task_results,
        }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark Ollama models for ChainReaction Forger")
    parser.add_argument("--models", nargs="+", default=["qwen3:4b", "qwen2.5:1.5b"])
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run_benchmark(args.models, mock=args.mock), indent=2))

