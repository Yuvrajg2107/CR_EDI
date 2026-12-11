"""Named access for private ChainReaction deployments."""

from base64 import b64decode
from functools import lru_cache
from hmac import compare_digest
import json
import re

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.config import is_loopback_ollama_url, settings


DEVELOPMENT_ENVIRONMENTS = {"development", "dev", "local", "test"}
MEMBER_ROUTES = {
    "GET": {"/access", "/overview", "/graph/subgraph", "/graph/coverage", "/reasoning/models"},
    "POST": {"/innovation/analyze", "/discovery/search", "/reasoning/v2/forward", "/reasoning/v2/backward"},
}


def is_development() -> bool:
    return settings.APP_ENV.strip().lower() in DEVELOPMENT_ENVIRONMENTS


@lru_cache(maxsize=1)
def _parse_accounts(value: str) -> dict:
    try:
        accounts = json.loads(value)
        if not isinstance(accounts, dict) or not accounts:
            raise ValueError
        for username, entry in accounts.items():
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", username) or not isinstance(entry, dict):
                raise ValueError
            if entry.get("role") not in {"member", "operator"}:
                raise ValueError
            password = entry.get("password")
            if not isinstance(password, str) or not 24 <= len(password) <= 256 or password.isspace():
                raise ValueError
        if not any(entry["role"] == "operator" for entry in accounts.values()):
            raise ValueError
        return accounts
    except (TypeError, ValueError):
        raise RuntimeError("CHAINREACTION_ACCOUNTS must contain a named operator and passwords of at least 24 characters.") from None


def _accounts() -> dict:
    secret = settings.CHAINREACTION_ACCOUNTS
    return _parse_accounts(secret.get_secret_value() if secret else "")


def validate_deployment() -> None:
    if is_development():
        if not settings.is_vercel and settings.HOST not in {"127.0.0.1", "localhost", "::1"}:
            raise RuntimeError("Development mode requires a loopback bind address.")
    elif settings.is_vercel:
        # Cloud serverless deployment uses remote Groq (no local loopback Ollama)
        if settings.ALLOW_UNVERIFIED_GRAPH_WRITES or settings.ALLOW_HEURISTIC_AS_VERIFIED_KNOWLEDGE:
            raise RuntimeError("Production requires evidence validation before knowledge enters the approved graph.")
    else:
        _accounts()
        if not settings.is_postgresql or settings.DATABASE_ALLOW_SILENT_SQLITE_FALLBACK:
            raise RuntimeError("Production requires PostgreSQL with SQLite fallback disabled.")
        if settings.ALLOW_UNVERIFIED_GRAPH_WRITES or settings.ALLOW_HEURISTIC_AS_VERIFIED_KNOWLEDGE:
            raise RuntimeError("Production requires evidence validation before knowledge enters the approved graph.")
        if not (settings.SUPABASE_TEMP_STORAGE_ENABLED and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY):
            raise RuntimeError("Production requires private Supabase temporary source storage.")
        providers = {settings.CONVERSATIONAL_AGENT_PROVIDER.strip().lower(), settings.BACKGROUND_AGENT_PROVIDER.strip().lower()}
        if (providers != {"ollama"} or settings.OLLAMA_ALLOW_COMMERCIAL_API_FALLBACK or settings.ALLOW_PAID_FALLBACK
            or settings.OLLAMA_ALLOW_CLOUD_MODELS or not is_loopback_ollama_url(settings.OLLAMA_BASE_URL)):
            raise RuntimeError("Production requires local Ollama for both workloads with paid fallbacks disabled.")


def _member_allowed(method: str, path: str) -> bool:
    if path in MEMBER_ROUTES.get(method, set()):
        return True
    if method == "GET":
        return bool(re.fullmatch(r"/(?:jobs|reasoning/models)/[^/]+", path))
    return method == "POST" and bool(re.fullmatch(r"/reasoning/models/[^/]+/evaluate", path))


def _same_origin(request: Request) -> bool:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return True
    origin = request.headers.get("origin")
    if request.headers.get("sec-fetch-site") == "cross-site":
        return False
    return not origin or origin == f"{request.url.scheme}://{request.url.netloc}"


async def enforce_access(request: Request, call_next):
    if not _same_origin(request):
        return JSONResponse({"detail": "Cross-origin requests cannot change this workspace."}, status_code=403)
    if request.url.path == "/healthz" and request.method in {"GET", "HEAD"}:
        return await call_next(request)
    if is_development():
        request.state.role = "operator"
        request.state.reviewer = "local_operator"
        return await call_next(request)

    if request.url.scheme != "https" and request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        return JSONResponse({"detail": "HTTPS is required."}, status_code=403)
    authorization = request.headers.get("authorization", "")
    scheme, _, encoded = authorization.partition(" ")
    username, password = "", ""
    if scheme.lower() == "basic" and len(encoded) <= 2048:
        try:
            username, _, password = b64decode(encoded, validate=True).decode("utf-8").partition(":")
        except (ValueError, UnicodeError):
            pass

    try:
        account = _accounts().get(username)
    except RuntimeError:
        return JSONResponse({"detail": "Workspace access is unavailable."}, status_code=503)
    expected = account["password"] if account else "invalid-account-password-placeholder"
    if not compare_digest(password.encode(), expected.encode()) or not account:
        return JSONResponse({"detail": "Sign-in required."}, status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="ChainReaction", charset="UTF-8"', "Cache-Control": "no-store"})

    role = account["role"]
    path = request.url.path
    if role == "member" and path != "/":
        relative_path = path.removeprefix(settings.API_V1_STR)
        if relative_path == path or not _member_allowed(request.method, relative_path):
            return JSONResponse({"detail": "Operator access is required."}, status_code=403)
    request.state.role = role
    request.state.reviewer = username
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response
