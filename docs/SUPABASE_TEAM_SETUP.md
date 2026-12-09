# ChainReaction of Innovation — Second-Laptop Team Setup Guide

## Overview

Both team laptops connect to the same centralized **Supabase PostgreSQL** knowledge base (`chainreaction` schema) and **Supabase Storage** temporary document bucket (`chainreaction-temp-documents`), while running **Ollama** locally (`qwen3:4b` and `qwen2.5:1.5b`) on each laptop.

No Google Drive Desktop, no `G:` drive, no Google Drive OAuth, no shared `chainreaction.db` file, and no commercial AI API keys are required.

## Prerequisites on Second Laptop

1. **Git**: Clone the repository (`git clone <repo-url>`).
2. **Python 3.11+**: Create virtual environment and install dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. **Local Ollama**: Install Ollama and ensure models are available locally:
   - `qwen3:4b`
   - `qwen2.5:1.5b`

## Configuration (`.env`)

1. Copy `.env.example` to `.env` (never commit `.env` to GitHub).
2. Set the authorized Supabase connection parameters provided by the project owner:
   - `DATABASE_BACKEND=postgresql`
   - `DATABASE_URL=postgresql+psycopg://postgres.dlifauqfnpyxowjvtlry:<PASSWORD>@aws-0-ap-northeast-1.pooler.supabase.com:5432/postgres?sslmode=require`
   - `SUPABASE_URL=https://dlifauqfnpyxowjvtlry.supabase.co`
   - `SUPABASE_SERVICE_ROLE_KEY=<AUTHORIZED_KEY>`
   - `SUPABASE_TEMP_STORAGE_BUCKET=chainreaction-temp-documents`
3. Set a unique `WORKER_ID` (e.g., `WORKER_ID=laptop-2-worker`), or leave blank to auto-generate a persistent ID in `storage/.worker_id`.
4. Set local temporary paths (portable across any drive letter):
   - `TEMP_STORAGE_PATH=./storage/temp`
   - `DOCUMENT_STORAGE_PATH=./storage/temp/documents`
   - `CACHE_STORAGE_PATH=./storage/cache`
   - `DATABASE_BACKUP_PATH=./backups/postgresql`

## Startup & Operations

- Start Ollama + Web Server:
  ```powershell
  .\scripts\start_local.ps1
  ```
- Check status:
  ```powershell
  .\scripts\status_local.ps1
  ```
- Stop server:
  ```powershell
  .\scripts\stop_local.ps1
  ```
- Open dashboard: `http://127.0.0.1:8000`
