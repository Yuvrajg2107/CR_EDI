# Windows User Guide — ChainReaction of Innovation Platform

## 1. Prerequisites
- Windows 11
- Python 3.10+ (verified with Python 3.12.10)

## 2. Quick Start (PowerShell)

```powershell
cd E:\ChainReaction_Innovation_Platform
.\scripts\setup.ps1
.\scripts\check_configuration.ps1
.\scripts\start.ps1
```
Open your browser at `http://127.0.0.1:8000`.

To stop the server:
```powershell
.\scripts\stop.ps1
```

## 3. Daily Workflow

1. **Explore Existing Approved Knowledge:** Open **Overview** and **6-Layer Graph** (works completely offline without API keys).
2. **Run Deterministic Reasoning & Math:** Use **Impact & Constraints** (`Forward Impact` / `Backward Constraints`) and **Reports** to generate and download HTML engineering reports.
3. **Configure AI Keys (Optional for Live AI):** Follow `docs/API_CONFIGURATION.md` to add `GEMINI_API_KEY` and `GROQ_API_KEY`, set `LIVE_AI_ENABLED=true` and `FREE_TIER_CONFIRMED=true`, and verify with `.\scripts\smoke_test_live.ps1`.
4. **Conversational AI:** Use **Conversational AI** to query the knowledge graph using Gemini + backend tools.
5. **Autonomous Background Research:** Use **Agent Control** to run a single research cycle (`Run 1 Cycle`) or start/pause/stop scheduled research.
6. **Human Review Queue:** Inspect newly extracted entities, relationships, and equations with original evidence passages in **Review Queue**, then click **Approve** or **Reject**. Approved items immediately appear in **6-Layer Graph**.

## 4. Optional 24-Hour Windows Operation Notes
- Do not modify Windows sleep settings automatically; if running multi-hour autonomous cycles on a laptop, keep AC power connected and adjust Windows Power & Sleep settings manually if desired.
- If the laptop restarts or sleeps mid-job, `PersistentJobQueue.recover_stale_jobs()` automatically resumes interrupted `RUNNING` jobs from their last `checkpoint_json` on next startup.

