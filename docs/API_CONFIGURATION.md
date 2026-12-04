# API Configuration & Dual Gemini Setup

The platform uses **two independent Google Gemini API clients** via `google-genai`:

1. **Conversational AI (`CHAT`):**
   - `GEMINI_CHAT_API_KEY`
   - `GEMINI_CHAT_MODEL=gemini-4-hydrogen`
   - `GEMINI_CHAT_FREE_TIER_CONFIRMED`
   - Limits: `5 RPM`, `20 RPD`, `250,000 TPM`, `500,000 TPD` (20% safety reserve applied internally).

2. **Forger Autonomous Background Agents (`FORGER`):**
   - `GEMINI_FORGER_API_KEY`
   - `GEMINI_FORGER_MODEL=gemini-4-hydrogen`
   - `GEMINI_FORGER_FREE_TIER_CONFIRMED`
   - Limits: `5 RPM`, `20 RPD`, `250,000 TPM`, `1,000,000 TPD` (20% safety reserve applied internally).

3. **Groq:**
   - `GROQ_ENABLED=false` (disabled as active provider; adapter and historical logs preserved read-only).
   - No automatic fallback between `CHAT`, `FORGER`, or `GROQ`, and `ALLOW_PAID_FALLBACK=false`.

See `.env.example` for the full list of environment variables. Keep secrets only in `.env` (never committed or logged).
