# Student 1 — Final Demonstration Guide

**Server:** `http://127.0.0.1:8000` (start with `.\scripts\start_local.ps1`; stop only app with `.\scripts\stop_local.ps1`).

## CLI / API Demonstrations (100% Deterministic, No LLM)
1. **Demo 1–5 (Forward `100 W -> 150 W`, `+50%`, `20 mm -> 0.02 m`, Sensitivity `10`, Elasticity `1`, Backward `k >= 15`, Infeasible `k <= 12`, Exports):**
   ```powershell
   python scripts/run_reasoning_eval.py --direction forward --scenario tests/fixtures/synthetic_forward_conduction.json --fixture
   python scripts/run_reasoning_eval.py --direction backward --scenario tests/fixtures/synthetic_backward_conduction.json --fixture
   python -m pytest -v tests/test_reasoning_acceptance_t01_t32.py
   ```
2. **Demo 9 (Impact & Constraints UI):**
   Open `http://127.0.0.1:8000`, click **Impact & Constraints**, verify the **Production Data Readiness Notice**, select **Synthetic Software Test Fixture (demo.conduction.v1)**, click **Run Quantitative Forward** (`100 W -> 150 W`), **Solve Backward Target** (`>= 15 W/(m*K)`), and **Export JSON**.
3. **Demo 12 (Real Historical Case):** Currently `BLOCKED` pending Student 2's reviewed dataset.

