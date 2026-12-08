from app.db import Base
from sqlalchemy import String, Text, Boolean, Integer, JSON, ForeignKey, DateTime, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Legacy counter of single answers from the old free tier; no longer read.
    free_runs_used: Mapped[int] = mapped_column(Integer, default=0)
    # Free-trial allowance: tracking runs and prompt-suggestion requests paid for by the
    # trial keys (see app/trial.py).
    trial_runs_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    trial_suggestions_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    # Bumped when the password changes; sessions carrying an older value are rejected.
    password_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())

    notifications: Mapped[list["Notification"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    notification_preference: Mapped["NotificationPreference | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")



class ProjectSettings(Base):
    __tablename__ = "project_settings"

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    brand_context: Mapped[dict] = mapped_column(JSON, default=dict)
    models: Mapped[list] = mapped_column(JSON, default=list)
    schedule: Mapped[dict] = mapped_column(JSON, default=dict)
    # Kept apart from `schedule`, which the settings form replaces wholesale.
    last_scheduled_run_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    schedule_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    brand_name: Mapped[str] = mapped_column(String(100))
    domain: Mapped[list] = mapped_column(JSON, default=list)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    competitors: Mapped[list] = mapped_column(JSON, default=list)
    draft_candidates: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())

    prompts: Mapped[list["Prompt"]] = relationship(back_populates="project")


class Prompt(Base):
    __tablename__ = "prompts"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    text: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())

    project: Mapped["Project"] = relationship(back_populates="prompts")


class PromptExecution(Base):
    __tablename__ = "prompt_executions"

    id: Mapped[int] = mapped_column(primary_key=True)
    prompt_id: Mapped[int] = mapped_column(ForeignKey("prompts.id"))
    round: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    raw_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())
    # When work on this answer began. Answers are queued ahead of time, so this,
    # not created_at, shows whether a cycle is still making progress.
    started_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    # Set when the engine was rate-limited and a free fallback model wrote the answer.
    answered_by: Mapped[str | None] = mapped_column(String(100), nullable=True)

    search_queries: Mapped[list["SearchQuery"]] = relationship(back_populates="execution", order_by="SearchQuery.id.asc()")
    web_search_results: Mapped[list["WebSearchResult"]] = relationship(back_populates="execution", order_by="WebSearchResult.id.asc()")
    brand_mentions: Mapped[list["BrandMention"]] = relationship(back_populates="execution")
    analysis: Mapped["ExecutionAnalysis | None"] = relationship(
        back_populates="execution", uselist=False
    )
    prompt: Mapped["Prompt"] = relationship()
    batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracking_batches.id"), nullable=True
    )

    @property
    def prompt_text(self) -> str | None:
        return self.prompt.text if self.prompt else None


class SearchQuery(Base):
    __tablename__ = "search_queries"

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("prompt_executions.id"))
    query: Mapped[str] = mapped_column(Text)

    execution: Mapped["PromptExecution"] = relationship(back_populates="search_queries")


class WebSearchResult(Base):
    __tablename__ = "web_search_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("prompt_executions.id"))
    url: Mapped[str] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(255))
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    cited: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_response: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    execution: Mapped["PromptExecution"] = relationship(back_populates="web_search_results")


class BrandMention(Base):
    __tablename__ = "brand_mentions"

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("prompt_executions.id"))
    sentence: Mapped[str] = mapped_column(Text)
    matched_as: Mapped[str] = mapped_column(String(100))

    execution: Mapped["PromptExecution"] = relationship(back_populates="brand_mentions")


class ExecutionAnalysis(Base):
    __tablename__ = "execution_analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("prompt_executions.id"), unique=True)
    other_brands: Mapped[list] = mapped_column(JSON, default=list)
    target_sentiment: Mapped[str] = mapped_column(String(20))
    target_remark: Mapped[str] = mapped_column(Text)

    execution: Mapped["PromptExecution"] = relationship(back_populates="analysis")


class TrackingBatch(Base):
    __tablename__ = "tracking_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    cycle_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracking_cycles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    rounds: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        String(20), default="queued"
    )  # queued -> running -> done
    total_runs: Mapped[int] = mapped_column(Integer, default=0)
    completed_runs: Mapped[int] = mapped_column(Integer, default=0)
    failed_runs: Mapped[int] = mapped_column(Integer, default=0)
    # Set when a stand-alone batch used one of the owner's free-trial runs.
    trial_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())

    cycle: Mapped["TrackingCycle | None"] = relationship(back_populates="batches")


class TrackingCycle(Base):
    __tablename__ = "tracking_cycles"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued -> running -> completed / failed
    total_runs: Mapped[int] = mapped_column(Integer, default=0)
    completed_runs: Mapped[int] = mapped_column(Integer, default=0)
    failed_runs: Mapped[int] = mapped_column(Integer, default=0)
    engines: Mapped[list] = mapped_column(JSON, default=list)
    options: Mapped[dict] = mapped_column(JSON, default=dict)
    # Set when this cycle used one of the owner's free-trial runs, so it can be refunded.
    trial_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())

    batches: Mapped[list["TrackingBatch"]] = relationship(back_populates="cycle", cascade="all, delete-orphan")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    message: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50), default="system")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())
    link: Mapped[str | None] = mapped_column(String(500), nullable=True)

    user: Mapped["User | None"] = relationship(back_populates="notifications")


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=False)  # opt-in
    web_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    frequency: Mapped[str] = mapped_column(String(50), default="immediate")
    batch_complete: Mapped[bool] = mapped_column(Boolean, default=True)
    batch_failed: Mapped[bool] = mapped_column(Boolean, default=True)
    visibility_change: Mapped[bool] = mapped_column(Boolean, default=True)

    user: Mapped["User"] = relationship(back_populates="notification_preference")


class UserApiKey(Base):
    """A user's own provider key, encrypted with ENCRYPTION_SECRET (see core/secrets_box)."""
    __tablename__ = "user_api_keys"
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_user_api_keys_user_provider"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(30))
    ciphertext: Mapped[str] = mapped_column(Text)
    last4: Mapped[str] = mapped_column(String(8))
    updated_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class PasswordResetToken(Base):
    """Single-use reset link. Only a SHA-256 of the token is stored."""
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[DateTime] = mapped_column(DateTime)
    used_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())


class SystemState(Base):
    """Small key/value facts about the deployment, e.g. when the cron last ran."""
    __tablename__ = "system_state"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
