"""Typed Request/Response, Capability, Tool, Workload, and Error Schemas for Dual-Gemini AI Gateway."""

from enum import Enum
from typing import Any, Dict, List, Optional, Type
import uuid
from pydantic import BaseModel, Field


class AIProviderName(str, Enum):
    GEMINI = "gemini"
    GEMINI_CHAT = "gemini_chat"
    GEMINI_FORGER = "gemini_forger"
    OLLAMA = "ollama"
    GROQ = "groq"
    MOCK = "mock"


class AIWorkload(str, Enum):
    CHAT = "CHAT"
    FORGER = "FORGER"


class AITaskType(str, Enum):
    EXTRACTION = "EXTRACTION"
    CONVERSATION = "CONVERSATION"
    RESEARCH_PLANNING = "RESEARCH_PLANNING"
    RELEVANCE_SCORING = "RELEVANCE_SCORING"
    VALIDATION_REVIEW = "VALIDATION_REVIEW"
    OUTCOME_EVALUATION = "OUTCOME_EVALUATION"
    REPORT_SYNTHESIS = "REPORT_SYNTHESIS"
    SMOKE_TEST = "SMOKE_TEST"


class AIErrorCategory(str, Enum):
    NONE = "NONE"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    LIVE_DISABLED = "LIVE_DISABLED"
    PROVIDER_DISABLED = "PROVIDER_DISABLED"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    REQUEST_TOO_LARGE = "REQUEST_TOO_LARGE"
    RATE_LIMITED = "RATE_LIMITED"
    AUTH_ERROR = "AUTH_ERROR"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    NETWORK_ERROR = "NETWORK_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    SCHEMA_VALIDATION_ERROR = "SCHEMA_VALIDATION_ERROR"
    CANCELLED = "CANCELLED"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"
    UNKNOWN = "UNKNOWN"


class AIToolDefinition(BaseModel):
    name: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=lambda: {"type": "object", "properties": {}})


class AIToolCall(BaseModel):
    id: str = Field(default_factory=lambda: f"call_{uuid.uuid4().hex[:10]}")
    name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class AIMessage(BaseModel):
    role: str
    content: str = ""
    tool_calls: List[AIToolCall] = Field(default_factory=list)
    tool_call_id: Optional[str] = None
    name: Optional[str] = None


class ModelCapability(BaseModel):
    provider: str
    model: str
    supports_text: bool = True
    supports_json_schema: bool = True
    supports_tool_calling: bool = True
    supports_simultaneous_tools_and_schema: bool = False
    max_context_tokens: int = 128000
    max_output_tokens: int = 8192


class AIRequest(BaseModel):
    provider: str = "gemini"
    workload: str = "FORGER"  # CHAT or FORGER
    quota_scope: Optional[str] = None
    model: Optional[str] = None
    agent_role: str = "system"
    job_id: Optional[str] = None
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_type: AITaskType = AITaskType.EXTRACTION
    request_purpose: Optional[str] = None
    system_prompt: Optional[str] = None
    prompt: Optional[str] = None
    messages: List[AIMessage] = Field(default_factory=list)
    response_schema: Optional[Type[BaseModel]] = None
    tools: List[AIToolDefinition] = Field(default_factory=list)
    temperature: float = 0.1
    max_output_tokens: int = 2048
    timeout_seconds: Optional[int] = None
    allow_fallback: bool = False

    model_config = {"arbitrary_types_allowed": True}


class AIResponse(BaseModel):
    provider: str
    workload: str = "FORGER"
    quota_scope: str = "gemini:FORGER"
    model: str
    agent_role: str
    job_id: Optional[str] = None
    request_id: str
    task_type: AITaskType
    request_purpose: Optional[str] = None
    text: Optional[str] = None
    parsed_json: Optional[Dict[str, Any]] = None
    tool_calls: List[AIToolCall] = Field(default_factory=list)
    input_token_estimate: int = 0
    actual_input_tokens: Optional[int] = None
    actual_output_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    execution_duration_ms: int = 0
    status: str = "OK"  # OK, DEFERRED_QUOTA, BLOCKED_CONFIG, ERROR, CANCELLED
    error_category: AIErrorCategory = AIErrorCategory.NONE
    error_message: Optional[str] = None
    retry_count: int = 0
    retry_after_seconds: Optional[float] = None
    rate_limit_headers: Dict[str, Any] = Field(default_factory=dict)
