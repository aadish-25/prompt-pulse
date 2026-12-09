from datetime import datetime
from pydantic import BaseModel, Field, EmailStr, computed_field


class ProjectCreate(BaseModel):
    brand_name: str
    domain: list[str] = []
    aliases: list[str] = []
    competitors: list[str] = []


class ProjectOut(ProjectCreate):
    id: int
    draft_candidates: list[dict] = []
    model_config = {"from_attributes": True}


class ProjectCandidatesUpdate(BaseModel):
    candidates: list[dict]


class PromptCreate(BaseModel):
    text: str


class PromptBulkCreate(BaseModel):
    texts: list[str]


class PromptUpdate(BaseModel):
    active: bool


class PromptOut(BaseModel):
    id: int
    project_id: int
    text: str
    active: bool
    intent: str | None = None
    intent_display: str | None = None
    model_config = {"from_attributes": True}


class PromptVariantOut(BaseModel):
    text: str
    intent_category: str
    rationale: str


class VariantGenerateRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=10)
    seed_topic: str | None = None
    model: str | None = None


class VariantGenerateResponse(BaseModel):
    brand_name: str
    variants: list[PromptVariantOut]
    seed_topic: str | None = None
    model: str | None = None


class SearchQueryOut(BaseModel):
    query: str
    model_config = {"from_attributes": True}


class BrandMentionOut(BaseModel):
    sentence: str
    matched_as: str
    model_config = {"from_attributes": True}


class ExecutionAnalysisOut(BaseModel):
    other_brands: list[str]
    target_sentiment: str
    target_remark: str
    model_config = {"from_attributes": True}


class WebSearchResultOut(BaseModel):
    url: str
    domain: str
    title: str | None
    cited: bool
    snippet: str | None
    raw_response: dict | None = None
    model_config = {"from_attributes": True}


class PromptExecutionOut(BaseModel):
    id: int
    prompt_id: int
    project_id: int | None = None
    batch_id: int | None = None
    created_at: datetime | None = None
    prompt_text: str | None = None
    round: int
    status: str
    raw_answer: str | None
    error: str | None
    model: str | None
    answered_by: str | None = None
    duration_ms: int | None
    search_queries: list[SearchQueryOut] = []
    web_search_results: list[WebSearchResultOut] = []
    brand_mentions: list[BrandMentionOut] = []
    analysis: ExecutionAnalysisOut | None = None
    model_config = {"from_attributes": True}


class TrackingBatchCreate(BaseModel):
    rounds: int = Field(default=1, ge=1, le=3)
    model: str | None = None


class TrackingBatchOut(BaseModel):
    id: int
    status: str
    total_runs: int
    completed_runs: int
    failed_runs: int
    cycle_id: int | None = None
    model: str | None = None
    model_config = {"from_attributes": True}


class SummaryOut(BaseModel):
    total_runs: int
    mentioned_count: int
    visibility_percentage: float
    own_domain_retrieved_count: int
    own_domain_cited_count: int
    own_domain_citation_percentage: float
    sentiment_breakdown: dict[str, int]
    top_competitors: list[dict]


class DomainStatsOut(BaseModel):
    domain: str
    retrieved: int
    cited: int


class RunRowOut(BaseModel):
    """One answer in a run list: no sources or answer text (fetch /executions/{id} for those)."""
    id: int
    prompt_id: int
    prompt_text: str | None = None
    batch_id: int | None = None
    cycle_id: int | None = None
    created_at: datetime | None = None
    round: int
    status: str
    error: str | None = None
    model: str | None = None
    answered_by: str | None = None
    duration_ms: int | None = None
    mentioned: bool = False


class RunPageOut(BaseModel):
    items: list[RunRowOut]
    next_cursor: str | None = None


class RunStatsOut(BaseModel):
    total: int
    by_status: dict[str, int]
    by_model: dict[str, int]


class PromptRunStatsOut(BaseModel):
    prompt_id: int
    text: str
    runs: int
    done: int
    mentioned: int
    last_run_at: datetime | None = None


class TrendPointOut(BaseModel):
    date: str  # YYYY-MM-DD
    total: int
    mentioned: int


class SourcePageOut(BaseModel):
    url: str
    title: str | None = None
    domain: str
    retrieved: int
    cited: int
    last_seen: datetime | None = None


class SupportedModelsOut(BaseModel):
    default_model: str
    supported_models: list[str]


# ------------------------------------------------------------------------------
# Multi-LLM Comparison Schemas
# ------------------------------------------------------------------------------
class MultiLLMCompareRequest(BaseModel):
    prompt_id: int | None = None
    prompt_text: str | None = None


class ModelEvaluationResultOut(BaseModel):
    model_id: str
    display_name: str
    provider: str
    mentioned: bool
    rank: int | None = None
    sentiment: str
    summary: str
    full_response: str
    citations: list[str] = []
    latency_ms: float
    error: str | None = None


class MultiLLMComparisonReportOut(BaseModel):
    prompt_id: int | None = None
    prompt_text: str
    brand_name: str
    models_evaluated: int
    models_mentioning_brand: int
    visibility_score_pct: float
    evaluations: list[ModelEvaluationResultOut]


# ------------------------------------------------------------------------------
# Gap Analysis ("Fix My Ranking") Schemas
# ------------------------------------------------------------------------------
class ActionableRecommendationOut(BaseModel):
    category: str
    priority: str
    title: str
    rationale: str
    implementation_steps: list[str]


class CompetitorDisplacementOut(BaseModel):
    prompt_id: int
    prompt_text: str
    brand_mentioned: bool
    competitors_present: list[str]
    citations_observed: list[str]
    lost_to_competitor: str


class GapAnalysisReportOut(BaseModel):
    project_id: int
    brand_name: str
    total_audited_runs: int
    win_rate_pct: float
    displacement_count: int
    top_displacing_competitors: list[dict]
    missing_high_authority_domains: list[str]
    displacements: list[CompetitorDisplacementOut]
    recommendations: list[ActionableRecommendationOut]


# ------------------------------------------------------------------------------
# Intent Classification Schemas
# ------------------------------------------------------------------------------
class IntentClassificationRequest(BaseModel):
    text: str


class IntentClassificationOut(BaseModel):
    intent: str
    display_name: str
    confidence: float
    description: str
    signals_detected: list[str]



class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)


class ApiKeySave(BaseModel):
    key: str = Field(min_length=1, max_length=400)


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class ProfileUpdate(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str = Field(min_length=5, max_length=255)
    avatar_url: str | None = Field(default=None, max_length=2_100_000)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ProjectUpdate(BaseModel):
    brand_name: str | None = Field(default=None, max_length=100)
    domain: list[str] | None = None
    aliases: list[str] | None = None
    competitors: list[str] | None = None


class ProjectSettingsUpdate(BaseModel):
    brand_context: dict = Field(default_factory=dict)
    models: list[str] = Field(default_factory=list)
    schedule: dict = Field(default_factory=dict)


class PromptContentUpdate(BaseModel):
    text: str = Field(min_length=1, max_length=10000)


class LoginRequest(BaseModel):
    username: str
    password: str


class NotificationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    message: str = Field(min_length=1)
    category: str = Field(default="system", max_length=50)
    link: str | None = Field(default=None, max_length=500)
    user_id: int | None = None


class NotificationUpdate(BaseModel):
    is_read: bool = True


class NotificationBulkReadRequest(BaseModel):
    notification_ids: list[int] | None = None


class NotificationOut(BaseModel):
    id: int
    user_id: int | None = None
    title: str
    message: str
    category: str = "system"
    is_read: bool = False
    created_at: datetime | None = None
    link: str | None = None
    model_config = {"from_attributes": True}

    @computed_field
    @property
    def read(self) -> bool:
        return self.is_read

    @computed_field
    @property
    def type(self) -> str:
        return self.category


class NotificationPreferenceOut(BaseModel):
    id: int | None = None
    user_id: int | None = None
    email_enabled: bool = False
    web_enabled: bool = True
    frequency: str = "immediate"
    batch_complete: bool = True
    batch_failed: bool = True
    visibility_change: bool = True
    model_config = {"from_attributes": True}


class NotificationPreferenceUpdate(BaseModel):
    email_enabled: bool | None = None
    web_enabled: bool | None = None
    frequency: str | None = Field(default=None, max_length=50)
    batch_complete: bool | None = None
    batch_failed: bool | None = None
    visibility_change: bool | None = None


class MultiModelRunRequest(BaseModel):
    prompt_ids: list[int] | None = None
    engines: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    rounds: int = Field(default=1, ge=1, le=10)
    options: dict = Field(default_factory=dict)
    execution_mode: str = "parallel"
    prompt_scope: str = "active"


class RetryFailedRequest(BaseModel):
    # Leave empty to retry every failed run that hasn't since succeeded.
    execution_ids: list[int] | None = None


class MultiModelCycleOut(BaseModel):
    id: int
    cycle_id: int
    project_id: int
    status: str
    total_runs: int = 0
    completed_runs: int = 0
    failed_runs: int = 0
    batch_ids: list[int] = Field(default_factory=list)
    batches: list[TrackingBatchOut] = Field(default_factory=list)
    results: list[dict] = Field(default_factory=list)
    message: str | None = None
    created_at: datetime | None = None
    model_config = {"from_attributes": True}

