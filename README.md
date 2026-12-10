# ChainReaction of Innovation

ChainReaction helps engineering teams investigate how a proposed change propagates through a system or trace a requirement back to its upstream constraints. The six-layer graph covers products, subsystems, components, materials, physical or chemical principles, and mathematical models. Domain coverage grows as source-backed claims are collected and reviewed.

## Use the workspace

1. Describe an engineering change or requirement in **Analyze**, then select **Forward impact** or **Backward constraints**. Select the intended entity if multiple matches appear.
2. Inspect the returned dependencies, supporting passages, and unresolved questions. When the graph has a gap, launch targeted research, follow the job, and rerun analysis after review.
3. Reviewers can check a candidate against its source and approve its evidence. **Calculations** lists the approved models and reports whether each has sufficient evidence for evaluation.
4. During development, open **Development status** to check the database, local Ollama models, temporary Storage, review coverage, and blocked research jobs.

## Run locally

Use Python 3.11 or later and local Ollama with `qwen3:4b` and `qwen2.5:1.5b`. Copy `.env.example` to `.env` and supply the authorized server-side Supabase PostgreSQL connection and Storage key. Keep `.env` out of source control. See the [team setup guide](docs/SUPABASE_TEAM_SETUP.md) for how to connect a second laptop.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\scripts\start_local.ps1
```

Open [the local dashboard](http://127.0.0.1:8000). A local SQLite database can be used for automated tests and isolated development. Shared deployments use Supabase PostgreSQL and private Supabase Storage. Ollama runs beside the app or worker on the same machine.

## Deploy to a private team environment

Use `.env.cloud.example` as the starting point and supply the authorized Supabase connection, private Storage and operator credentials. Set `APP_ENV=production`. Put an HTTPS reverse proxy in front of the loopback-only application. The Linux Compose configuration uses host networking so the API can reach the host's loopback Ollama daemon. Existing Linux service units are under `deploy/systemd/`.

Set `CHAINREACTION_ACCOUNTS` in the server's secret configuration to a JSON object keyed by each person's username. Each entry has `role` and `password` fields. Roles are `operator` or `member`. Include at least one operator and generate a unique password of at least 24 characters per person. Operators can review evidence, release source documents, and manage shared operations. Members can analyze innovations, run evidence-backed calculations, and monitor their own research jobs. Configure the reverse proxy to preserve the request host and forward the HTTPS scheme. Use `/healthz` for readiness checks.

The application image includes the application and its runtime dependencies. Historical research exports, source caches, database backups, local credentials and evaluation datasets are excluded from the build context.

Check the [release readiness report](docs/RELEASE_READINESS.md) before distributing the application or claiming scientific validation.
